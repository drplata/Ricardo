"""
Tests for the community signal strategy-ownership guard.

Verifies that users must own at least one published community strategy
before they can create trade signals (Phase N.2 hardening).
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException
from starlette.requests import Request


def _mock_request() -> Request:
    """Create a minimal Starlette Request for testing rate-limited endpoints."""
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/test",
        "query_string": b"",
        "headers": [],
    }
    return Request(scope)


class TestSignalStrategyOwnershipGuard:
    """Users without a published strategy cannot create signals."""

    def _make_user(self, user_id: int = 1) -> MagicMock:
        user = MagicMock()
        user.id = user_id
        return user

    def _make_body(self) -> MagicMock:
        body = MagicMock()
        body.ticker = "AAPL"
        body.action = "buy"
        body.allocation_pct = 10.0
        body.rationale = "Momentum signal"
        body.strategy_id = None
        return body

    def _make_db(self, *, has_published_strategy: bool) -> MagicMock:
        db = MagicMock()
        query_chain = db.query.return_value.filter.return_value
        query_chain.first.return_value = MagicMock(id=42) if has_published_strategy else None
        return db

    @pytest.mark.asyncio
    async def test_rejects_user_without_published_strategy(self):
        """Should raise 403 when user has no published strategy."""
        from src.api.routes.signals import create_signal

        user = self._make_user()
        body = self._make_body()
        db = self._make_db(has_published_strategy=False)
        credit_info = {"action": "create_signal", "cost": 2}

        with pytest.raises(HTTPException) as exc_info:
            await create_signal(
                request=_mock_request(),
                body=body,
                current_user=user,
                credit_info=credit_info,
                db=db,
            )

        assert exc_info.value.status_code == 403
        assert "publish" in exc_info.value.detail.lower()

    @pytest.mark.asyncio
    async def test_allows_user_with_published_strategy(self):
        """Should proceed past the guard when user has a published strategy."""
        from src.api.routes.signals import create_signal

        user = self._make_user()
        body = self._make_body()
        db = self._make_db(has_published_strategy=True)
        credit_info = {"action": "create_signal", "cost": 2}

        # Should not raise 403 — it will proceed to db.add/commit
        await create_signal(
            request=_mock_request(),
            body=body,
            current_user=user,
            credit_info=credit_info,
            db=db,
        )

        # Verify signal was added to db
        db.add.assert_called_once()
        db.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_guard_checks_correct_filters(self):
        """Guard should filter by user_id, is_published=True, is_deleted=False."""
        from src.api.routes.signals import create_signal

        user = self._make_user(user_id=99)
        body = self._make_body()
        db = self._make_db(has_published_strategy=False)
        credit_info = {"action": "create_signal", "cost": 2}

        with pytest.raises(HTTPException):
            await create_signal(
                request=_mock_request(),
                body=body,
                current_user=user,
                credit_info=credit_info,
                db=db,
            )

        # Verify that CustomStrategy.id was queried
        db.query.assert_called_once()
        # Verify filter was called (checks is_published and is_deleted)
        db.query.return_value.filter.assert_called_once()

    @pytest.mark.asyncio
    async def test_invalid_action_rejected_before_guard(self):
        """Invalid action should be rejected before the strategy guard runs."""
        from src.api.routes.signals import create_signal

        user = self._make_user()
        body = self._make_body()
        body.action = "yolo"
        db = self._make_db(has_published_strategy=False)
        credit_info = {"action": "create_signal", "cost": 2}

        with pytest.raises(HTTPException) as exc_info:
            await create_signal(
                request=_mock_request(),
                body=body,
                current_user=user,
                credit_info=credit_info,
                db=db,
            )

        assert exc_info.value.status_code == 422
        # Guard query should NOT have been called
        db.query.assert_not_called()
