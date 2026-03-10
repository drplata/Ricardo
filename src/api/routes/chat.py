"""
AI Portfolio Assistant Chat Routes (Phase N.1)

Provides endpoints for:
- Conversational AI chat with streaming responses
- Conversation history management (list, view, delete)
"""

import json
import logging
from collections.abc import AsyncGenerator

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from src.api.dependencies import get_current_user, get_db, require_credits
from src.api.rate_limit import limiter
from src.database.chat_models import Conversation, ConversationMessage
from src.database.models import User, UserPortfolio

logger = logging.getLogger(__name__)

router = APIRouter()

from src.api.schemas.chat_schemas import (
    ChatContext,
    ChatMessageResponse,
    ChatRequest,
    ConversationDetail,
    ConversationSummary,
)

# =============================================================================
# HELPERS
# =============================================================================


def _get_user_conversation(db: Session, conversation_id: int, user_id: int) -> Conversation:
    """Fetch a conversation and verify ownership."""
    conversation = (
        db.query(Conversation)
        .filter(
            Conversation.id == conversation_id,
            Conversation.is_active.is_(True),
        )
        .first()
    )
    if not conversation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )
    if conversation.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this conversation",
        )
    return conversation


def _build_system_prompt(
    db: Session,
    user: User,
    context: ChatContext | None,
) -> str:
    """Build the system prompt with user and page context."""
    parts = [
        "You are Strategy Investor's AI Portfolio Assistant. "
        "You help users understand their portfolios, investment strategies, "
        "market data, and financial concepts. Be concise, helpful, and "
        "actionable. When discussing specific numbers, cite the data source. "
        "Never provide specific buy/sell recommendations — instead, explain "
        "trade-offs and help the user make their own informed decisions.",
    ]

    if context:
        if context.page:
            parts.append(f"\nThe user is currently viewing the '{context.page}' page.")

        if context.portfolio_id:
            portfolio = (
                db.query(UserPortfolio)
                .filter(
                    UserPortfolio.id == context.portfolio_id,
                    UserPortfolio.user_id == user.id,
                )
                .first()
            )
            if portfolio:
                portfolio_info = (
                    f"\nUser's active portfolio: '{portfolio.portfolio_name}'"
                    f" | Capital: ${float(portfolio.capital or 0):,.2f}"
                    f" | Current value: ${float(portfolio.current_value or 0):,.2f}"
                )
                if portfolio.positions:
                    tickers = list(portfolio.positions.keys())[:15]
                    portfolio_info += f" | Holdings: {', '.join(tickers)}"
                if portfolio.risk_tolerance:
                    portfolio_info += f" | Risk tolerance: {portfolio.risk_tolerance.value}"
                parts.append(portfolio_info)

        if context.strategy_id:
            parts.append(f"\nThe user is viewing strategy ID {context.strategy_id}.")

    return "\n".join(parts)


def _build_conversation_history(messages: list[ConversationMessage]) -> str:
    """Format recent messages into a conversation history string."""
    history_parts: list[str] = []
    for msg in messages:
        role_label = "User" if msg.role == "user" else "Assistant"
        history_parts.append(f"{role_label}: {msg.content}")
    return "\n\n".join(history_parts)


# =============================================================================
# ENDPOINTS
# =============================================================================


@router.post("")
@limiter.limit("10/minute")
async def chat(
    request: ChatRequest,
    http_request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    credit_check: dict = Depends(require_credits("ai_chat")),
) -> StreamingResponse:
    """
    Send a message to the AI Portfolio Assistant and stream the response.

    **Cost: 5 credits**

    Returns a stream of SSE events:
    - `event: delta` — partial content chunk
    - `event: complete` — final content with usage stats
    - `event: error` — error message
    """
    from src.services.unified_ai_service import UnifiedAIService

    ai_service = UnifiedAIService()

    # ------------------------------------------------------------------
    # 1. Resolve or create conversation
    # ------------------------------------------------------------------
    if request.conversation_id:
        conversation = _get_user_conversation(db, request.conversation_id, current_user.id)
    else:
        title = request.message[:50].strip()
        if len(request.message) > 50:
            title = title.rsplit(" ", 1)[0] + "…"
        conversation = Conversation(
            user_id=current_user.id,
            title=title,
        )
        db.add(conversation)
        db.flush()  # Get the id before adding messages

    # ------------------------------------------------------------------
    # 2. Save user message
    # ------------------------------------------------------------------
    user_msg = ConversationMessage(
        conversation_id=conversation.id,
        role="user",
        content=request.message,
        metadata_=request.context.model_dump() if request.context else None,
    )
    db.add(user_msg)
    db.commit()

    # ------------------------------------------------------------------
    # 3. Build prompt from conversation history (last 20 messages)
    # ------------------------------------------------------------------
    recent_messages = (
        db.query(ConversationMessage)
        .filter(ConversationMessage.conversation_id == conversation.id)
        .order_by(ConversationMessage.created_at.asc())
        .limit(20)
        .all()
    )

    system_prompt = _build_system_prompt(db, current_user, request.context)
    conversation_history = _build_conversation_history(recent_messages)

    prompt = conversation_history

    # ------------------------------------------------------------------
    # 4. Stream response
    # ------------------------------------------------------------------
    conversation_id = conversation.id  # capture for closure

    async def event_generator() -> AsyncGenerator[str]:
        """Generate SSE events from the AI streaming response."""
        full_response = ""
        try:
            async for chunk in ai_service.analyze_streaming(
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=2000,
                temperature=0.7,
                user_id=current_user.id,
            ):
                if await http_request.is_disconnected():
                    logger.info("Client disconnected during chat streaming")
                    break

                event_type = chunk.get("type", "delta")
                content = chunk.get("content", "")

                if event_type == "delta":
                    full_response += content

                elif event_type == "complete":
                    # For complete events the content is the full response
                    if content and not full_response:
                        full_response = content

                data = json.dumps(
                    {
                        "content": content,
                        "usage": chunk.get("usage"),
                        "conversation_id": conversation_id,
                    },
                    default=str,
                )
                yield f"event: {event_type}\ndata: {data}\n\n"

        except Exception as e:
            logger.exception("Chat streaming error")
            error_data = json.dumps({"content": str(e)})
            yield f"event: error\ndata: {error_data}\n\n"

        # Save assistant response to DB
        if full_response:
            try:
                assistant_msg = ConversationMessage(
                    conversation_id=conversation_id,
                    role="assistant",
                    content=full_response,
                )
                db.add(assistant_msg)
                # Update conversation timestamp
                db.query(Conversation).filter(Conversation.id == conversation_id).update(
                    {"updated_at": func.now()}
                )
                db.commit()
            except Exception:
                logger.exception("Failed to save assistant message")
                db.rollback()

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/conversations", response_model=list[ConversationSummary])
@limiter.limit("30/minute")
async def list_conversations(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ConversationSummary]:
    """
    List the current user's conversations.

    Returns up to 50 conversations ordered by most recently updated.
    """
    rows = (
        db.query(
            Conversation.id,
            Conversation.title,
            Conversation.created_at,
            Conversation.updated_at,
            func.count(ConversationMessage.id).label("message_count"),
        )
        .outerjoin(ConversationMessage, ConversationMessage.conversation_id == Conversation.id)
        .filter(
            Conversation.user_id == current_user.id,
            Conversation.is_active.is_(True),
        )
        .group_by(Conversation.id)
        .order_by(Conversation.updated_at.desc())
        .limit(50)
        .all()
    )

    return [
        ConversationSummary(
            id=row.id,
            title=row.title,
            created_at=row.created_at.isoformat() if row.created_at else "",
            updated_at=row.updated_at.isoformat() if row.updated_at else "",
            message_count=row.message_count,
        )
        for row in rows
    ]


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
@limiter.limit("30/minute")
async def get_conversation(
    request: Request,
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationDetail:
    """
    Get a full conversation with all its messages.

    Returns 403 if the user does not own the conversation.
    """
    conversation = _get_user_conversation(db, conversation_id, current_user.id)

    messages = (
        db.query(ConversationMessage)
        .filter(ConversationMessage.conversation_id == conversation.id)
        .order_by(ConversationMessage.created_at.asc())
        .all()
    )

    return ConversationDetail(
        id=conversation.id,
        title=conversation.title,
        created_at=conversation.created_at.isoformat() if conversation.created_at else "",
        updated_at=conversation.updated_at.isoformat() if conversation.updated_at else "",
        messages=[
            ChatMessageResponse(
                id=msg.id,
                role=msg.role,
                content=msg.content,
                created_at=msg.created_at.isoformat() if msg.created_at else "",
            )
            for msg in messages
        ],
    )


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit("20/minute")
async def delete_conversation(
    request: Request,
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """
    Delete (soft-delete) a conversation.

    Sets is_active=False so the conversation is hidden but data is retained.
    Returns 403 if the user does not own the conversation.
    """
    conversation = _get_user_conversation(db, conversation_id, current_user.id)
    conversation.is_active = False
    db.commit()
