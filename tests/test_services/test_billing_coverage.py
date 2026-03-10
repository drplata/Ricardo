"""Tests for src/services/billing_service – additional coverage for uncovered methods."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import pytest


class TestCreateTier:
    """Tests for create_tier method."""

    @pytest.fixture
    def service(self):
        from src.services.billing_service import BillingService

        db = MagicMock()
        return BillingService(db), db

    def test_create_tier_basic(self, service):
        svc, db = service
        svc.create_tier(name="Pro", price_monthly=29.99, description="Pro plan")
        db.add.assert_called_once()
        db.commit.assert_called_once()

    def test_create_tier_yearly_default(self, service):
        """Yearly price defaults to 10x monthly (2 months free)."""
        svc, db = service
        svc.create_tier(name="Basic", price_monthly=10.0)
        # The tier object passed to db.add should have price_yearly = 100.0
        added_tier = db.add.call_args[0][0]
        assert added_tier.price_yearly == 100.0

    def test_create_tier_custom_yearly(self, service):
        svc, db = service
        svc.create_tier(name="Basic", price_monthly=10.0, price_yearly=80.0)
        added_tier = db.add.call_args[0][0]
        assert added_tier.price_yearly == 80.0


class TestUpdateTier:
    def test_update_existing_tier(self):
        from src.services.billing_service import BillingService

        db = MagicMock()
        svc = BillingService(db)

        mock_tier = MagicMock()
        mock_tier.name = "Old"
        db.get.return_value = mock_tier

        result = svc.update_tier(1, name="New")
        assert result is mock_tier
        assert mock_tier.name == "New"
        db.commit.assert_called()

    def test_update_nonexistent_tier(self):
        from src.services.billing_service import BillingService

        db = MagicMock()
        db.get.return_value = None
        svc = BillingService(db)

        result = svc.update_tier(999, name="X")
        assert result is None


class TestGetOrCreateSubscription:
    def test_existing_subscription(self):
        from src.services.billing_service import BillingService

        db = MagicMock()
        db.query.return_value.options.return_value = db.query.return_value
        existing = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = existing
        svc = BillingService(db)

        result = svc.get_or_create_subscription(user_id=1)
        assert result is existing

    def test_creates_free_subscription(self):
        from src.services.billing_service import BillingService

        db = MagicMock()
        db.query.return_value.options.return_value = db.query.return_value
        # First call: no existing subscription
        # Second call: get free tier
        call_count = [0]
        mock_tier = MagicMock()
        mock_tier.tier_id = 1

        def side_effect_filter(*args, **kwargs):
            m = MagicMock()
            call_count[0] += 1
            if call_count[0] == 1:
                m.first.return_value = None  # No existing subscription
            else:
                m.first.return_value = mock_tier  # Free tier exists
            return m

        db.query.return_value.filter.side_effect = side_effect_filter
        svc = BillingService(db)

        svc.get_or_create_subscription(user_id=1)
        db.add.assert_called()
        db.commit.assert_called()


class TestCancelSubscription:
    def _setup(self, has_sub=True, has_stripe=False):
        from src.services.billing_service import BillingService

        db = MagicMock()
        db.query.return_value.options.return_value = db.query.return_value
        svc = BillingService(db)

        if has_sub:
            sub = MagicMock()
            sub.stripe_subscription_id = "sub_123" if has_stripe else None
            sub.status = "active"
            db.query.return_value.filter.return_value.first.return_value = sub
        else:
            db.query.return_value.filter.return_value.first.return_value = None

        return svc, db

    def test_no_subscription(self):
        svc, db = self._setup(has_sub=False)
        ok, err = svc.cancel_subscription(user_id=1)
        assert ok is False
        assert "No subscription" in err

    def test_cancel_at_period_end(self):
        svc, db = self._setup(has_sub=True, has_stripe=False)
        ok, err = svc.cancel_subscription(user_id=1, immediately=False, reason="test")
        assert ok is True
        assert err is None
        db.commit.assert_called()

    def test_cancel_immediately(self):
        svc, db = self._setup(has_sub=True, has_stripe=False)
        ok, err = svc.cancel_subscription(user_id=1, immediately=True)
        assert ok is True


class TestReactivateSubscription:
    def test_no_sub(self):
        from src.services.billing_service import BillingService

        db = MagicMock()
        db.query.return_value.options.return_value = db.query.return_value
        db.query.return_value.filter.return_value.first.return_value = None
        svc = BillingService(db)
        ok, err = svc.reactivate_subscription(user_id=1)
        assert ok is False

    def test_not_scheduled_for_cancel(self):
        from src.services.billing_service import BillingService

        db = MagicMock()
        db.query.return_value.options.return_value = db.query.return_value
        sub = MagicMock()
        sub.cancel_at_period_end = False
        db.query.return_value.filter.return_value.first.return_value = sub
        svc = BillingService(db)
        ok, err = svc.reactivate_subscription(user_id=1)
        assert ok is False
        assert "not scheduled" in err


class TestGetCredits:
    def test_get_credits(self):
        from src.services.billing_service import BillingService

        db = MagicMock()
        credits = MagicMock()
        credits.balance = 50.0
        db.query.return_value.filter.return_value.first.return_value = credits
        svc = BillingService(db)
        result = svc.get_credits(user_id=1)
        assert result.balance == 50.0

    def test_get_credits_none(self):
        from src.services.billing_service import BillingService

        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None
        svc = BillingService(db)
        result = svc.get_credits(user_id=1)
        assert result is None


class TestGetOrCreateCredits:
    def test_existing_credits(self):
        from src.services.billing_service import BillingService

        db = MagicMock()
        credits = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = credits
        svc = BillingService(db)
        result = svc.get_or_create_credits(user_id=1)
        assert result is credits

    def test_creates_new_credits(self):
        from src.services.billing_service import BillingService

        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None
        svc = BillingService(db)
        svc.get_or_create_credits(user_id=1)
        db.add.assert_called()
        db.commit.assert_called()


class TestCompleteCreditPurchase:
    def test_purchase_not_found(self):
        from src.services.billing_service import BillingService

        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None
        svc = BillingService(db)
        ok, err = svc.complete_credit_purchase("pi_missing")
        assert ok is False
        assert "not found" in err

    def test_already_completed(self):
        from src.services.billing_service import BillingService

        db = MagicMock()
        purchase = MagicMock()
        purchase.status = "completed"
        db.query.return_value.filter.return_value.first.return_value = purchase
        svc = BillingService(db)
        ok, err = svc.complete_credit_purchase("pi_123")
        assert ok is True
        assert err is None


class TestValidatePromoCode:
    def test_valid_code(self):
        from src.services.billing_service import BillingService

        db = MagicMock()
        discount = MagicMock()
        discount.is_valid.return_value = True
        discount.tier_id = None
        db.query.return_value.filter.return_value.first.return_value = discount
        svc = BillingService(db)
        result = svc.validate_promo_code("PROMO50")
        assert result is discount

    def test_invalid_code(self):
        from src.services.billing_service import BillingService

        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None
        svc = BillingService(db)
        result = svc.validate_promo_code("BOGUS")
        assert result is None

    def test_expired_code(self):
        from src.services.billing_service import BillingService

        db = MagicMock()
        discount = MagicMock()
        discount.is_valid.return_value = False
        db.query.return_value.filter.return_value.first.return_value = discount
        svc = BillingService(db)
        result = svc.validate_promo_code("EXPIRED")
        assert result is None

    def test_tier_mismatch(self):
        from src.services.billing_service import BillingService

        db = MagicMock()
        discount = MagicMock()
        discount.is_valid.return_value = True
        discount.tier_id = 2  # For tier 2 only
        db.query.return_value.filter.return_value.first.return_value = discount
        svc = BillingService(db)
        result = svc.validate_promo_code("PROMO", tier_id=1)  # Requesting for tier 1
        assert result is None


class TestDeactivatePromotion:
    def test_success(self):
        from src.services.billing_service import BillingService

        db = MagicMock()
        discount = MagicMock()
        discount.stripe_coupon_id = "coupon_1"
        db.get.return_value = discount
        svc = BillingService(db)
        result = svc.deactivate_promotion(1)
        assert result is True
        assert discount.is_active is False
        db.commit.assert_called()

    def test_not_found(self):
        from src.services.billing_service import BillingService

        db = MagicMock()
        db.get.return_value = None
        svc = BillingService(db)
        result = svc.deactivate_promotion(999)
        assert result is False


class TestCheckCanAnalyze:
    def _make_info(self, is_active=True, analyses_remaining=5):
        info = MagicMock()
        info.is_active = is_active
        info.analyses_remaining = analyses_remaining
        return info

    def test_can_analyze(self):
        from src.services.billing_service import BillingService

        db = MagicMock()
        svc = BillingService(db)
        svc.get_billing_info = MagicMock(return_value=self._make_info())
        ok, err = svc.check_can_analyze(user_id=1)
        assert ok is True

    def test_inactive(self):
        from src.services.billing_service import BillingService

        db = MagicMock()
        svc = BillingService(db)
        svc.get_billing_info = MagicMock(return_value=self._make_info(is_active=False))
        ok, err = svc.check_can_analyze(user_id=1)
        assert ok is False

    def test_limit_reached(self):
        from src.services.billing_service import BillingService

        db = MagicMock()
        svc = BillingService(db)
        svc.get_billing_info = MagicMock(return_value=self._make_info(analyses_remaining=0))
        ok, err = svc.check_can_analyze(user_id=1)
        assert ok is False


class TestCheckCanTrade:
    def _make_info(self, is_active=True, paper=True, live=True):
        info = MagicMock()
        info.is_active = is_active
        info.tier = MagicMock()
        info.tier.paper_trading_enabled = paper
        info.tier.live_trading_enabled = live
        return info

    def test_can_paper_trade(self):
        from src.services.billing_service import BillingService

        db = MagicMock()
        svc = BillingService(db)
        svc.get_billing_info = MagicMock(return_value=self._make_info())
        ok, err = svc.check_can_trade(user_id=1, live=False)
        assert ok is True

    def test_live_trading_disabled(self):
        from src.services.billing_service import BillingService

        db = MagicMock()
        svc = BillingService(db)
        svc.get_billing_info = MagicMock(return_value=self._make_info(live=False))
        ok, err = svc.check_can_trade(user_id=1, live=True)
        assert ok is False

    def test_paper_trading_disabled(self):
        from src.services.billing_service import BillingService

        db = MagicMock()
        svc = BillingService(db)
        svc.get_billing_info = MagicMock(return_value=self._make_info(paper=False))
        ok, err = svc.check_can_trade(user_id=1, live=False)
        assert ok is False


class TestRecordAnalysisUsage:
    def test_no_subscription(self):
        from src.services.billing_service import BillingService

        db = MagicMock()
        db.query.return_value.options.return_value = db.query.return_value
        db.query.return_value.filter.return_value.first.return_value = None
        svc = BillingService(db)
        result = svc.record_analysis_usage(user_id=1)
        assert result is False

    def test_increments_counter(self):
        from src.services.billing_service import BillingService

        db = MagicMock()
        db.query.return_value.options.return_value = db.query.return_value
        sub = MagicMock()
        sub.analyses_used_this_week = 3
        sub.week_reset_at = datetime.now(UTC)
        db.query.return_value.filter.return_value.first.return_value = sub
        svc = BillingService(db)
        result = svc.record_analysis_usage(user_id=1)
        assert result is True
        assert sub.analyses_used_this_week == 4

    def test_resets_counter_after_week(self):
        from src.services.billing_service import BillingService

        db = MagicMock()
        db.query.return_value.options.return_value = db.query.return_value
        sub = MagicMock()
        sub.analyses_used_this_week = 10
        sub.week_reset_at = datetime.now(UTC) - timedelta(days=8)
        db.query.return_value.filter.return_value.first.return_value = sub
        svc = BillingService(db)
        result = svc.record_analysis_usage(user_id=1)
        assert result is True
        # Counter should have been reset to 0 then incremented to 1
        assert sub.analyses_used_this_week == 1


class TestGetPaymentHistory:
    def test_returns_list(self):
        from src.services.billing_service import BillingService

        db = MagicMock()
        payments = [MagicMock(), MagicMock()]
        db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = payments
        svc = BillingService(db)
        result = svc.get_payment_history(user_id=1, limit=10)
        assert len(result) == 2


class TestGetCreditTransactions:
    def test_basic(self):
        from src.services.billing_service import BillingService

        db = MagicMock()
        txns = [MagicMock()]
        db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = txns
        svc = BillingService(db)
        result = svc.get_credit_transactions(user_id=1)
        assert len(result) == 1

    def test_with_type_filter(self):
        from src.services.billing_service import BillingService

        db = MagicMock()
        txns = []
        db.query.return_value.filter.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = txns
        svc = BillingService(db)
        result = svc.get_credit_transactions(user_id=1, transaction_type="purchase")
        assert result == []


class TestGetBillingServiceFactory:
    def test_factory(self):
        from src.services.billing_service import get_billing_service

        db = MagicMock()
        svc = get_billing_service(db)
        assert svc.db is db


class TestBillingDataclasses:
    def test_credit_deduction_result(self):
        from src.services.billing_service import CreditDeductionResult

        r = CreditDeductionResult(
            success=True,
            credits_deducted=10.0,
            balance_before=100.0,
            balance_after=90.0,
        )
        assert r.success is True
        assert r.error is None

    def test_credit_deduction_failure(self):
        from src.services.billing_service import CreditDeductionResult

        r = CreditDeductionResult(
            success=False,
            credits_deducted=0.0,
            balance_before=5.0,
            balance_after=5.0,
            error="Insufficient balance",
        )
        assert r.success is False
        assert r.error == "Insufficient balance"

    def test_action_credit_result(self):
        from src.services.billing_service import ActionCreditResult

        r = ActionCreditResult(
            success=True,
            credits_deducted=5.0,
            balance_before=50.0,
            balance_after=45.0,
            action_name="fundamental_analysis",
        )
        assert r.success is True
        assert r.action_name == "fundamental_analysis"

    def test_billing_info(self):
        from src.services.billing_service import BillingInfo

        info = BillingInfo(
            user_id=1,
            subscription=None,
            tier=None,
            credits=None,
            is_active=True,
            is_trialing=False,
            days_until_renewal=30,
            can_trade=True,
            can_analyze=True,
            analyses_remaining=10,
            credit_warnings=[],
        )
        assert info.user_id == 1
        assert info.is_active is True
        assert info.analyses_remaining == 10
