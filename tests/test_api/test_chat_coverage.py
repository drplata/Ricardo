"""Coverage tests for src/api/routes/chat.py — schemas, helpers, endpoints."""

from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from src.api.routes.chat import (
    _build_conversation_history,
    _build_system_prompt,
    _get_user_conversation,
)
from src.api.schemas.chat_schemas import (
    ChatContext,
    ChatMessageResponse,
    ChatRequest,
    ConversationDetail,
    ConversationSummary,
)

# ============================================================================
# Schemas
# ============================================================================


class TestChatContext:
    def test_defaults(self):
        ctx = ChatContext()
        assert ctx.page is None
        assert ctx.portfolio_id is None
        assert ctx.strategy_id is None

    def test_with_values(self):
        ctx = ChatContext(page="dashboard", portfolio_id=5, strategy_id=10)
        assert ctx.page == "dashboard"
        assert ctx.portfolio_id == 5


class TestChatRequest:
    def test_valid(self):
        r = ChatRequest(message="hello")
        assert r.message == "hello"
        assert r.conversation_id is None
        assert r.context is None

    def test_with_context(self):
        r = ChatRequest(
            message="test",
            conversation_id=1,
            context=ChatContext(page="analysis"),
        )
        assert r.context.page == "analysis"

    def test_empty_message_fails(self):
        with pytest.raises(ValidationError):
            ChatRequest(message="")

    def test_too_long_message(self):
        with pytest.raises(ValidationError):
            ChatRequest(message="x" * 5001)


class TestChatMessageResponse:
    def test_valid(self):
        m = ChatMessageResponse(id=1, role="user", content="hi", created_at="2026-01-01T00:00:00")
        assert m.role == "user"


class TestConversationSummary:
    def test_valid(self):
        s = ConversationSummary(
            id=1, title="Test", created_at="2026-01-01", updated_at="2026-01-01", message_count=3
        )
        assert s.message_count == 3


class TestConversationDetail:
    def test_valid(self):
        d = ConversationDetail(
            id=1,
            title="Test",
            created_at="2026-01-01",
            updated_at="2026-01-01",
            messages=[
                ChatMessageResponse(id=1, role="user", content="hi", created_at="2026-01-01")
            ],
        )
        assert len(d.messages) == 1


# ============================================================================
# _get_user_conversation
# ============================================================================


class TestGetUserConversation:
    def test_not_found(self):
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None
        with pytest.raises(HTTPException) as exc_info:
            _get_user_conversation(db, 999, 1)
        assert exc_info.value.status_code == 404

    def test_forbidden(self):
        db = MagicMock()
        conv = MagicMock()
        conv.user_id = 2  # different user
        db.query.return_value.filter.return_value.first.return_value = conv
        with pytest.raises(HTTPException) as exc_info:
            _get_user_conversation(db, 1, 1)
        assert exc_info.value.status_code == 403

    def test_success(self):
        db = MagicMock()
        conv = MagicMock()
        conv.user_id = 1
        db.query.return_value.filter.return_value.first.return_value = conv
        result = _get_user_conversation(db, 1, 1)
        assert result == conv


# ============================================================================
# _build_system_prompt
# ============================================================================


class TestBuildSystemPrompt:
    def test_no_context(self):
        db = MagicMock()
        user = MagicMock()
        prompt = _build_system_prompt(db, user, None)
        assert "Strategy Investor" in prompt
        assert "Portfolio Assistant" in prompt

    def test_with_page_context(self):
        db = MagicMock()
        user = MagicMock()
        ctx = ChatContext(page="analysis")
        prompt = _build_system_prompt(db, user, ctx)
        assert "analysis" in prompt

    def test_with_portfolio_context(self):
        db = MagicMock()
        user = MagicMock()
        user.id = 1
        portfolio = MagicMock()
        portfolio.portfolio_name = "Growth"
        portfolio.capital = 10000
        portfolio.current_value = 12000
        portfolio.positions = {"AAPL": 10}
        portfolio.risk_tolerance = MagicMock()
        portfolio.risk_tolerance.value = "moderate"
        db.query.return_value.filter.return_value.first.return_value = portfolio

        ctx = ChatContext(portfolio_id=5)
        prompt = _build_system_prompt(db, user, ctx)
        assert "Growth" in prompt
        assert "AAPL" in prompt
        assert "moderate" in prompt

    def test_with_portfolio_no_positions(self):
        db = MagicMock()
        user = MagicMock()
        user.id = 1
        portfolio = MagicMock()
        portfolio.portfolio_name = "Empty"
        portfolio.capital = 5000
        portfolio.current_value = 5000
        portfolio.positions = None
        portfolio.risk_tolerance = None
        db.query.return_value.filter.return_value.first.return_value = portfolio

        ctx = ChatContext(portfolio_id=1)
        prompt = _build_system_prompt(db, user, ctx)
        assert "Empty" in prompt

    def test_with_portfolio_not_found(self):
        db = MagicMock()
        user = MagicMock()
        user.id = 1
        db.query.return_value.filter.return_value.first.return_value = None

        ctx = ChatContext(portfolio_id=999)
        prompt = _build_system_prompt(db, user, ctx)
        # Should not crash — just skips portfolio info
        assert "Strategy Investor" in prompt

    def test_with_strategy_context(self):
        db = MagicMock()
        user = MagicMock()
        ctx = ChatContext(strategy_id=42)
        prompt = _build_system_prompt(db, user, ctx)
        assert "42" in prompt


# ============================================================================
# _build_conversation_history
# ============================================================================


class TestBuildConversationHistory:
    def test_empty(self):
        assert _build_conversation_history([]) == ""

    def test_user_message(self):
        msg = MagicMock()
        msg.role = "user"
        msg.content = "Hello"
        result = _build_conversation_history([msg])
        assert "User: Hello" in result

    def test_assistant_message(self):
        msg = MagicMock()
        msg.role = "assistant"
        msg.content = "Hi there"
        result = _build_conversation_history([msg])
        assert "Assistant: Hi there" in result

    def test_multiple_messages(self):
        msgs = []
        for role, content in [("user", "Q1"), ("assistant", "A1"), ("user", "Q2")]:
            m = MagicMock()
            m.role = role
            m.content = content
            msgs.append(m)
        result = _build_conversation_history(msgs)
        assert "User: Q1" in result
        assert "Assistant: A1" in result
        assert "User: Q2" in result
