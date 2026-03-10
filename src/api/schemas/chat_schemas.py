"""Chat & AI assistant schemas — extracted from routes/chat.py."""

from pydantic import BaseModel, Field


class ChatContext(BaseModel):
    """Optional context about where the user is in the app."""

    page: str | None = None
    portfolio_id: int | None = None
    strategy_id: int | None = None


class ChatRequest(BaseModel):
    """Request body for a chat message."""

    message: str = Field(..., min_length=1, max_length=5000)
    conversation_id: int | None = None
    context: ChatContext | None = None


class ChatMessageResponse(BaseModel):
    """A single conversation message."""

    id: int
    role: str
    content: str
    created_at: str


class ConversationSummary(BaseModel):
    """Summary of a conversation for list view."""

    id: int
    title: str | None
    created_at: str
    updated_at: str
    message_count: int


class ConversationDetail(BaseModel):
    """Full conversation with messages."""

    id: int
    title: str | None
    created_at: str
    updated_at: str
    messages: list[ChatMessageResponse]
