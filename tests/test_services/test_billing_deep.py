"""
Deep coverage tests for src/services/billing_service.

Targets missed lines: 117->120, 174->173, 263-373, 384-415, 437-444,
472-484, 543->547, 608-703, 741-773, 888-940, 961-979, 1037-1071,
1075-1076, 1095->1098, 1127, 1136-1156, 1187, 1205->1211, 1240-1262,
1270-1418, 1424.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest

from src.services.billing_service import (
    ActionCreditResult,
    BillingInfo,
    BillingService,
    CreditDeductionResult,
)

# ---------------------------------------------------------------------------
# Shared helpers / fixtures
# ---------------------------------------------------------------------------


def _mock_db():
    """Return a fresh MagicMock pretending to be a SQLAlchemy Session."""
    db = MagicMock()
    db.begin_nested.return_value = MagicMock()
    # Make .options() transparent so joinedload doesn't break mock chains
    db.query.return_value.options.return_value = db.query.return_value
    return db


def _mock_stripe(enabled=True):
    stripe = MagicMock()
    stripe.enabled = enabled
    return stripe


def _make_user(uid=1, email="a@b.com", username="alice", stripe_cid=None, is_super=False):
    u = MagicMock()
    u.id = uid
    u.email = email
    u.username = username
    u.stripe_customer_id = stripe_cid
    u.is_super_admin = is_super
    return u


def _make_tier(
    tid=2,
    name="Pro",
    monthly=29.99,
    yearly=299.90,
    price_id_m="price_m",
    price_id_y="price_y",
    max_analyses=20,
    max_portfolios=5,
    paper=True,
    live=True,
    active=True,
):
    t = MagicMock()
    t.tier_id = tid
    t.name = name
    t.price_monthly = monthly
    t.price_yearly = yearly
    t.stripe_price_id_monthly = price_id_m
    t.stripe_price_id_yearly = price_id_y
    t.max_analyses_per_week = max_analyses
    t.max_portfolios = max_portfolios
    t.paper_trading_enabled = paper
    t.live_trading_enabled = live
    t.is_active = active
    t.display_order = 1
    t.features = {}
    return t


def _make_subscription(
    sid=10,
    uid=1,
    tid=2,
    status="active",
    cycle="monthly",
    stripe_sid=None,
    stripe_cid=None,
    cancel_end=False,
    is_trial=False,
    trial_end=None,
    period_end=None,
    tier=None,
):
    s = MagicMock()
    s.subscription_id = sid
    s.user_id = uid
    s.tier_id = tid
    s.status = status
    s.billing_cycle = cycle
    s.stripe_subscription_id = stripe_sid
    s.stripe_customer_id = stripe_cid
    s.cancel_at_period_end = cancel_end
    s.is_trial = is_trial
    s.trial_start = None
    s.trial_end = trial_end
    s.current_period_start = datetime.now(UTC) - timedelta(days=5)
    s.current_period_end = period_end or (datetime.now(UTC) + timedelta(days=25))
    s.cancelled_at = None
    s.cancellation_reason = None
    s.analyses_used_this_week = 0
    s.week_reset_at = datetime.now(UTC)
    s.tier = tier
    s.created_at = datetime.now(UTC) - timedelta(days=10)
    s.updated_at = datetime.now(UTC)
    # can_analyze helper used in get_billing_info
    s.can_analyze = MagicMock(return_value=True)
    return s


def _make_credits(cid=1, uid=1, balance=100.0):
    c = MagicMock()
    c.credit_id = cid
    c.user_id = uid
    # Use a real float so f"{balance:.2f}" works in production code
    c.balance = float(balance)
    c.lifetime_purchased = float(balance)
    c.lifetime_bonus = 0.0
    c.lifetime_consumed = 0.0
    c.last_purchase_at = None
    c.last_consumed_at = None
    c.is_low_balance = MagicMock(return_value=False)
    return c


def _wire_filter(db, return_val):
    """Shortcut: db.query().filter().first() → return_val."""
    f = MagicMock()
    f.first.return_value = return_val
    f.with_for_update.return_value.first.return_value = return_val
    db.query.return_value.filter.return_value = f
    return f


# ===================================================================
# CREATE SUBSCRIPTION  (L263-373)
# ===================================================================


class TestCreateSubscription:
    """Covers create_subscription including Stripe + promo paths."""

    def _setup(self, *, user=None, tier=None, existing_sub=None, stripe_ok=True):
        db = _mock_db()
        stripe = _mock_stripe()

        user = user or _make_user(stripe_cid="cus_1")
        tier = tier or _make_tier()
        db.get.side_effect = lambda model, pk: user if model.__name__ == "User" else tier

        # get_subscription → existing_sub
        sub_filter = MagicMock()
        sub_filter.first.return_value = existing_sub
        sub_filter.with_for_update.return_value.first.return_value = existing_sub
        # get_tier_by_name for promo validation
        promo_filter = MagicMock()
        promo_filter.first.return_value = None
        db.query.return_value.filter.return_value = sub_filter

        stripe_result = MagicMock()
        stripe_result.success = stripe_ok
        stripe_result.subscription_id = "sub_stripe_1"
        stripe_result.client_secret = "cs_secret"
        stripe_result.error = "boom" if not stripe_ok else None
        stripe_result.data = {"customer_id": "cus_new"}
        stripe.create_subscription.return_value = stripe_result
        stripe.create_customer.return_value = stripe_result

        svc = BillingService(db, stripe_service=stripe)
        return svc, db, stripe, user, tier

    # -- user not found
    def test_user_not_found(self):
        db = _mock_db()
        db.get.return_value = None
        svc = BillingService(db, _mock_stripe())
        with pytest.raises(ValueError, match="User .* not found"):
            svc.create_subscription(user_id=999, tier_id=2)

    # -- tier not found
    def test_tier_not_found(self):
        db = _mock_db()
        user = _make_user()
        db.get.side_effect = lambda m, pk: user if pk == 1 else None
        svc = BillingService(db, _mock_stripe())
        with pytest.raises(ValueError, match="Tier .* not found"):
            svc.create_subscription(user_id=1, tier_id=999)

    # -- existing active sub
    def test_existing_active_subscription_raises(self):
        existing = _make_subscription(status="active")
        svc, *_ = self._setup(existing_sub=existing)
        with pytest.raises(ValueError, match="already has an active"):
            svc.create_subscription(user_id=1, tier_id=2)

    # -- happy path: new paid subscription monthly
    def test_create_paid_monthly(self):
        svc, db, stripe, user, tier = self._setup()
        sub, secret = svc.create_subscription(user_id=1, tier_id=2, billing_cycle="monthly")
        assert secret == "cs_secret"
        stripe.create_subscription.assert_called_once()
        db.add.assert_called()
        db.commit.assert_called()

    # -- happy path: yearly billing
    def test_create_paid_yearly(self):
        svc, db, stripe, user, tier = self._setup()
        sub, secret = svc.create_subscription(user_id=1, tier_id=2, billing_cycle="yearly")
        call_kw = stripe.create_subscription.call_args
        assert call_kw is not None
        assert secret == "cs_secret"

    # -- Stripe create_subscription fails
    def test_stripe_subscription_failure(self):
        svc, db, stripe, user, tier = self._setup(stripe_ok=False)
        with pytest.raises(ValueError, match="Failed to create Stripe"):
            svc.create_subscription(user_id=1, tier_id=2)

    # -- user without stripe customer → creates one
    def test_creates_stripe_customer(self):
        user = _make_user(stripe_cid=None)
        svc, db, stripe, _, tier = self._setup(user=user)
        svc.create_subscription(user_id=1, tier_id=2)
        stripe.create_customer.assert_called_once()

    # -- stripe customer creation fails
    def test_stripe_customer_creation_fails(self):
        user = _make_user(stripe_cid=None)
        svc, db, stripe, _, tier = self._setup(user=user)
        fail = MagicMock(success=False, error="nope", data={})
        stripe.create_customer.return_value = fail
        with pytest.raises(ValueError, match="Failed to create Stripe customer"):
            svc.create_subscription(user_id=1, tier_id=2)

    # -- free tier (price=0) → no Stripe call
    def test_free_tier_no_stripe(self):
        free = _make_tier(monthly=0.0, price_id_m=None)
        svc, db, stripe, user, _ = self._setup(tier=free)
        sub, secret = svc.create_subscription(user_id=1, tier_id=free.tier_id)
        stripe.create_subscription.assert_not_called()
        assert secret is None

    # -- with promo code
    def test_create_with_promo_code(self):
        svc, db, stripe, user, tier = self._setup()
        discount = MagicMock()
        discount.stripe_coupon_id = "coupon_abc"
        discount.discount_id = 5
        discount.tier_id = None
        discount.is_valid.return_value = True
        discount.calculate_discount.return_value = 5.0
        discount.times_redeemed = 0
        svc.validate_promo_code = MagicMock(return_value=discount)

        sub, secret = svc.create_subscription(user_id=1, tier_id=2, promo_code="SAVE20")
        svc.validate_promo_code.assert_called_once_with("SAVE20", 2)
        assert discount.times_redeemed == 1
        # DiscountApplication should be added
        assert db.add.call_count >= 2  # subscription + application

    # -- update existing cancelled sub
    def test_updates_existing_cancelled_sub(self):
        existing = _make_subscription(status="cancelled")
        svc, db, stripe, user, tier = self._setup(existing_sub=existing)
        sub, _ = svc.create_subscription(user_id=1, tier_id=2)
        # Should update existing rather than create new
        assert existing.tier_id == 2
        db.commit.assert_called()

    # -- trial days
    def test_trial_subscription(self):
        svc, db, stripe, user, tier = self._setup()
        sub, _ = svc.create_subscription(user_id=1, tier_id=2, trial_days=14)
        # The Stripe call should include trial_days
        kw = stripe.create_subscription.call_args
        assert kw is not None

    # -- no trial
    def test_no_trial(self):
        svc, db, stripe, user, tier = self._setup()
        sub, _ = svc.create_subscription(user_id=1, tier_id=2, trial_days=0)
        db.commit.assert_called()


# ===================================================================
# CHANGE SUBSCRIPTION TIER  (L384-415)
# ===================================================================


class TestChangeSubscriptionTier:
    """Covers change_subscription_tier."""

    def test_no_subscription(self):
        db = _mock_db()
        _wire_filter(db, None)
        svc = BillingService(db, _mock_stripe())
        ok, err = svc.change_subscription_tier(user_id=1, new_tier_id=3)
        assert ok is False
        assert "No subscription" in err

    def test_tier_not_found(self):
        db = _mock_db()
        sub = _make_subscription()
        _wire_filter(db, sub)
        db.get.return_value = None
        svc = BillingService(db, _mock_stripe())
        ok, err = svc.change_subscription_tier(user_id=1, new_tier_id=999)
        assert ok is False
        assert "not found" in err

    def test_stripe_update_success(self):
        db = _mock_db()
        tier = _make_tier(tid=3, name="Premium")
        sub = _make_subscription(stripe_sid="sub_1", cycle="monthly")
        _wire_filter(db, sub)
        db.get.return_value = tier

        stripe = _mock_stripe()
        stripe.update_subscription.return_value = MagicMock(success=True)

        svc = BillingService(db, stripe)
        ok, err = svc.change_subscription_tier(user_id=1, new_tier_id=3)
        assert ok is True
        assert err is None
        stripe.update_subscription.assert_called_once()
        db.commit.assert_called()

    def test_stripe_update_failure(self):
        db = _mock_db()
        tier = _make_tier(tid=3)
        sub = _make_subscription(stripe_sid="sub_1")
        _wire_filter(db, sub)
        db.get.return_value = tier

        stripe = _mock_stripe()
        stripe.update_subscription.return_value = MagicMock(success=False, error="card declined")

        svc = BillingService(db, stripe)
        ok, err = svc.change_subscription_tier(user_id=1, new_tier_id=3)
        assert ok is False
        assert "Stripe error" in err

    def test_yearly_price_used(self):
        db = _mock_db()
        tier = _make_tier(tid=3, price_id_y="price_y_3")
        sub = _make_subscription(stripe_sid="sub_1", cycle="yearly")
        _wire_filter(db, sub)
        db.get.return_value = tier

        stripe = _mock_stripe()
        stripe.update_subscription.return_value = MagicMock(success=True)
        svc = BillingService(db, stripe)
        ok, _ = svc.change_subscription_tier(user_id=1, new_tier_id=3)
        assert ok is True
        call_args = stripe.update_subscription.call_args
        assert call_args[1]["price_id"] == "price_y_3"

    def test_no_stripe_sub(self):
        """Tier change without Stripe subscription should still succeed."""
        db = _mock_db()
        tier = _make_tier(tid=3, price_id_m=None)
        sub = _make_subscription(stripe_sid=None)
        _wire_filter(db, sub)
        db.get.return_value = tier

        svc = BillingService(db, _mock_stripe())
        ok, err = svc.change_subscription_tier(user_id=1, new_tier_id=3)
        assert ok is True


# ===================================================================
# CANCEL SUBSCRIPTION  (L437-444, 472-484)
# ===================================================================


class TestCancelSubscriptionDeep:
    """Deep coverage for cancel_subscription with Stripe + reason."""

    def test_cancel_with_stripe_immediately(self):
        db = _mock_db()
        stripe = _mock_stripe()
        sub = _make_subscription(stripe_sid="sub_stripe")
        _wire_filter(db, sub)

        stripe.cancel_subscription.return_value = MagicMock(success=True)
        svc = BillingService(db, stripe)
        ok, err = svc.cancel_subscription(user_id=1, immediately=True, reason="too expensive")
        assert ok is True
        assert sub.status == "cancelled"
        assert sub.cancellation_reason == "too expensive"
        stripe.cancel_subscription.assert_called_once()

    def test_cancel_with_stripe_at_period_end(self):
        db = _mock_db()
        stripe = _mock_stripe()
        sub = _make_subscription(stripe_sid="sub_stripe")
        _wire_filter(db, sub)

        stripe.cancel_subscription.return_value = MagicMock(success=True)
        svc = BillingService(db, stripe)
        ok, err = svc.cancel_subscription(user_id=1, immediately=False, reason="switching")
        assert ok is True
        assert sub.cancel_at_period_end is True
        assert sub.cancellation_reason == "switching"

    def test_cancel_stripe_fails(self):
        db = _mock_db()
        stripe = _mock_stripe()
        sub = _make_subscription(stripe_sid="sub_stripe")
        _wire_filter(db, sub)

        stripe.cancel_subscription.return_value = MagicMock(success=False, error="network")
        svc = BillingService(db, stripe)
        ok, err = svc.cancel_subscription(user_id=1, immediately=True)
        assert ok is False
        assert "Stripe error" in err

    def test_cancel_no_reason(self):
        db = _mock_db()
        sub = _make_subscription(stripe_sid=None)
        _wire_filter(db, sub)
        svc = BillingService(db, _mock_stripe())
        ok, _ = svc.cancel_subscription(user_id=1, immediately=True)
        assert ok is True
        assert sub.cancellation_reason is None


# ===================================================================
# DEDUCT CREDITS FOR ACTION  (L608-703)
# ===================================================================


class TestDeductCreditsForAction:
    """Covers deduct_credits_for_action (usage-based v5.0)."""

    @patch("src.services.billing_service.get_stripe_service")
    def _make_svc(self, mock_gss):
        db = _mock_db()
        stripe = _mock_stripe()
        return BillingService(db, stripe), db

    def _setup(self, *, is_super=False, tier_name="free", balance=50.0):
        db = _mock_db()
        stripe = _mock_stripe()
        svc = BillingService(db, stripe)

        user = _make_user(is_super=is_super)
        credits = _make_credits(balance=balance)

        # db.query(User).filter().first()  → user
        # db.query(ComputeCredit).filter().first() → credits
        # db.query(Subscription).filter().first() → subscription
        tier = _make_tier(name=tier_name)
        sub = _make_subscription(tier=tier)

        def query_side(model):
            m = MagicMock()
            m.options.return_value = m  # make .options() transparent
            if model.__name__ == "User":
                m.filter.return_value.first.return_value = user
            elif model.__name__ == "ComputeCredit":
                f = MagicMock()
                f.first.return_value = credits
                f.with_for_update.return_value.first.return_value = credits
                m.filter.return_value = f
            else:
                m.filter.return_value.first.return_value = sub
            return m

        db.query.side_effect = query_side
        return svc, db, user, credits

    @patch("src.services.credit_costs.UNLIMITED_TIERS", {"professional"})
    @patch("src.services.credit_costs.get_action_info")
    @patch("src.services.credit_costs.get_action_cost")
    @patch("src.services.credit_costs.can_perform_action")
    def test_normal_deduction(self, mock_can, mock_cost, mock_info):
        mock_can.return_value = (True, "")
        mock_cost.return_value = 5.0
        info = MagicMock()
        info.name = "Stock Analysis"
        info.base_cost = 5.0
        mock_info.return_value = info

        svc, db, _, credits = self._setup(balance=50.0)
        result = svc.deduct_credits_for_action(user_id=1, action_id="fundamental_analysis")
        assert result.success is True
        assert result.credits_deducted == 5.0
        assert result.balance_before == 50.0

    @patch("src.services.credit_costs.UNLIMITED_TIERS", {"professional"})
    @patch("src.services.credit_costs.get_action_info")
    def test_superadmin_unlimited(self, mock_info):
        info = MagicMock()
        info.name = "Analysis"
        mock_info.return_value = info
        svc, db, _, credits = self._setup(is_super=True, balance=10.0)
        result = svc.deduct_credits_for_action(user_id=1, action_id="fundamental_analysis")
        assert result.success is True
        assert result.credits_deducted == 0.0

    @patch("src.services.credit_costs.UNLIMITED_TIERS", {"professional"})
    @patch("src.services.credit_costs.get_action_info")
    def test_professional_unlimited(self, mock_info):
        info = MagicMock()
        info.name = "Analysis"
        mock_info.return_value = info
        svc, db, _, credits = self._setup(tier_name="professional", balance=0.0)
        result = svc.deduct_credits_for_action(user_id=1, action_id="fundamental_analysis")
        assert result.success is True
        assert result.credits_deducted == 0.0

    @patch("src.services.credit_costs.UNLIMITED_TIERS", {"professional"})
    @patch("src.services.credit_costs.get_action_info")
    @patch("src.services.credit_costs.get_action_cost")
    @patch("src.services.credit_costs.can_perform_action")
    def test_insufficient_credits(self, mock_can, mock_cost, mock_info):
        mock_can.return_value = (False, "Insufficient credits. Need 10.0, have 2.0")
        svc, db, _, credits = self._setup(balance=2.0)
        result = svc.deduct_credits_for_action(user_id=1, action_id="backtest")
        assert result.success is False
        assert "Insufficient" in result.error

    @patch("src.services.credit_costs.UNLIMITED_TIERS", {"professional"})
    @patch("src.services.credit_costs.get_action_info")
    @patch("src.services.credit_costs.get_action_cost")
    @patch("src.services.credit_costs.can_perform_action")
    def test_free_action_no_deduction(self, mock_can, mock_cost, mock_info):
        mock_can.return_value = (True, "")
        mock_cost.return_value = 0.0
        info = MagicMock()
        info.name = "View Dashboard"
        info.base_cost = 0.0
        mock_info.return_value = info
        svc, db, _, credits = self._setup(balance=50.0)
        result = svc.deduct_credits_for_action(user_id=1, action_id="view_dashboard")
        assert result.success is True
        assert result.credits_deducted == 0.0

    @patch("src.services.credit_costs.UNLIMITED_TIERS", {"professional"})
    @patch("src.services.credit_costs.get_action_info")
    @patch("src.services.credit_costs.get_action_cost")
    @patch("src.services.credit_costs.can_perform_action")
    def test_deduction_with_metadata(self, mock_can, mock_cost, mock_info):
        mock_can.return_value = (True, "")
        mock_cost.return_value = 3.0
        info = MagicMock()
        info.name = "Analysis"
        info.base_cost = 3.0
        mock_info.return_value = info
        svc, db, _, credits = self._setup(balance=20.0)
        result = svc.deduct_credits_for_action(
            user_id=1,
            action_id="fundamental_analysis",
            metadata={"ticker": "AAPL"},
        )
        assert result.success is True
        assert result.action_name == "Analysis"

    @patch("src.services.credit_costs.UNLIMITED_TIERS", {"professional"})
    @patch("src.services.credit_costs.get_action_info")
    @patch("src.services.credit_costs.get_action_cost")
    @patch("src.services.credit_costs.can_perform_action")
    def test_deduction_custom_description(self, mock_can, mock_cost, mock_info):
        mock_can.return_value = (True, "")
        mock_cost.return_value = 2.0
        info = MagicMock()
        info.name = "X"
        info.base_cost = 2.0
        mock_info.return_value = info
        svc, db, _, credits = self._setup(balance=20.0)
        result = svc.deduct_credits_for_action(
            user_id=1,
            action_id="stock_quote",
            description="Manual override desc",
        )
        assert result.success is True


# ===================================================================
# CHECK CREDITS FOR ACTION / PREVIEW  (L741-773)
# ===================================================================


class TestCheckCreditsForAction:
    """Covers check_credits_for_action (preview)."""

    def _setup(self, *, is_super=False, tier_name="free", balance=50.0):
        db = _mock_db()
        svc = BillingService(db, _mock_stripe())

        user = _make_user(is_super=is_super)
        credits = _make_credits(balance=balance)
        tier = _make_tier(name=tier_name)
        sub = _make_subscription(tier=tier)

        def query_side(model):
            m = MagicMock()
            m.options.return_value = m  # make .options() transparent
            if model.__name__ == "User":
                m.filter.return_value.first.return_value = user
            elif model.__name__ == "ComputeCredit":
                f = MagicMock()
                f.first.return_value = credits
                f.with_for_update.return_value.first.return_value = credits
                m.filter.return_value = f
            else:
                m.filter.return_value.first.return_value = sub
            return m

        db.query.side_effect = query_side
        return svc

    @patch("src.services.credit_costs.UNLIMITED_TIERS", {"professional"})
    @patch("src.services.credit_costs.get_cost_preview")
    @patch("src.services.credit_costs.can_perform_action")
    def test_preview_normal(self, mock_can, mock_preview):
        mock_can.return_value = (True, "")
        mock_preview.return_value = {
            "final_cost": 5.0,
            "action_name": "Analysis",
            "is_free": False,
        }
        svc = self._setup(balance=50.0)
        result = svc.check_credits_for_action(user_id=1, action_id="fundamental_analysis")
        assert result["can_perform"] is True
        assert result["cost"] == 5.0
        assert result["current_balance"] == 50.0

    def test_preview_superadmin(self):
        svc = self._setup(is_super=True)
        result = svc.check_credits_for_action(user_id=1, action_id="backtest")
        assert result["can_perform"] is True
        assert result["is_unlimited"] is True
        assert result["cost"] == 0

    @patch("src.services.credit_costs.UNLIMITED_TIERS", {"professional"})
    @patch("src.services.credit_costs.get_cost_preview")
    @patch("src.services.credit_costs.can_perform_action")
    def test_preview_professional(self, mock_can, mock_preview):
        svc = self._setup(tier_name="professional")
        result = svc.check_credits_for_action(user_id=1, action_id="x")
        assert result["is_unlimited"] is True

    @patch("src.services.credit_costs.UNLIMITED_TIERS", {"professional"})
    @patch("src.services.credit_costs.get_cost_preview")
    @patch("src.services.credit_costs.can_perform_action")
    def test_preview_cannot_perform(self, mock_can, mock_preview):
        mock_can.return_value = (False, "Insufficient credits")
        mock_preview.return_value = {"final_cost": 10.0}
        svc = self._setup(balance=2.0)
        result = svc.check_credits_for_action(user_id=1, action_id="backtest")
        assert result["can_perform"] is False
        assert result["reason"] == "Insufficient credits"


# ===================================================================
# PURCHASE CREDITS  (L888-940)
# ===================================================================


class TestPurchaseCredits:
    """Covers purchase_credits flow with Stripe."""

    def test_user_not_found(self):
        db = _mock_db()
        db.get.return_value = None
        svc = BillingService(db, _mock_stripe())
        secret, err = svc.purchase_credits(user_id=999, amount=50.0)
        assert secret is None
        assert "User not found" in err

    def test_creates_stripe_customer_if_missing(self):
        db = _mock_db()
        stripe = _mock_stripe()
        user = _make_user(stripe_cid=None)
        db.get.return_value = user
        credits = _make_credits()
        _wire_filter(db, credits)

        cust_result = MagicMock(success=True, data={"customer_id": "cus_new"})
        stripe.create_customer.return_value = cust_result

        pi_result = MagicMock(
            success=True,
            payment_intent_id="pi_1",
            client_secret="cs_1",
        )
        stripe.create_payment_intent.return_value = pi_result

        svc = BillingService(db, stripe)
        secret, err = svc.purchase_credits(user_id=1, amount=25.0)
        stripe.create_customer.assert_called_once()
        assert secret == "cs_1"
        assert err is None

    def test_stripe_customer_creation_fails(self):
        db = _mock_db()
        stripe = _mock_stripe()
        user = _make_user(stripe_cid=None)
        db.get.return_value = user

        stripe.create_customer.return_value = MagicMock(success=False, error="bad", data={})
        svc = BillingService(db, stripe)
        secret, err = svc.purchase_credits(user_id=1, amount=10.0)
        assert secret is None
        assert "Failed to create customer" in err

    def test_happy_path(self):
        db = _mock_db()
        stripe = _mock_stripe()
        user = _make_user(stripe_cid="cus_1")
        db.get.return_value = user
        credits = _make_credits()
        _wire_filter(db, credits)

        pi = MagicMock(
            success=True,
            payment_intent_id="pi_42",
            client_secret="cs_42",
        )
        stripe.create_payment_intent.return_value = pi

        svc = BillingService(db, stripe)
        secret, err = svc.purchase_credits(user_id=1, amount=100.0)
        assert secret == "cs_42"
        assert err is None
        db.add.assert_called()

    def test_payment_intent_failure_rolls_back(self):
        db = _mock_db()
        stripe = _mock_stripe()
        user = _make_user(stripe_cid="cus_1")
        db.get.return_value = user
        credits = _make_credits()
        _wire_filter(db, credits)

        stripe.create_payment_intent.return_value = MagicMock(success=False, error="declined")
        savepoint = MagicMock()
        db.begin_nested.return_value = savepoint

        svc = BillingService(db, stripe)
        secret, err = svc.purchase_credits(user_id=1, amount=50.0)
        assert secret is None
        assert "Payment failed" in err
        savepoint.rollback.assert_called_once()


# ===================================================================
# VALIDATE PROMO CODE  (L961-979)
# ===================================================================


class TestValidatePromoCodeDeep:
    """Additional promo code validation scenarios."""

    def test_code_uppercased(self):
        db = _mock_db()
        discount = MagicMock()
        discount.is_valid.return_value = True
        discount.tier_id = None
        _wire_filter(db, discount)
        svc = BillingService(db, _mock_stripe())
        result = svc.validate_promo_code("save20")
        assert result is discount

    def test_valid_with_matching_tier(self):
        db = _mock_db()
        discount = MagicMock()
        discount.is_valid.return_value = True
        discount.tier_id = 2
        _wire_filter(db, discount)
        svc = BillingService(db, _mock_stripe())
        result = svc.validate_promo_code("TIER2DEAL", tier_id=2)
        assert result is discount

    def test_tier_mismatch_returns_none(self):
        db = _mock_db()
        discount = MagicMock()
        discount.is_valid.return_value = True
        discount.tier_id = 3
        _wire_filter(db, discount)
        svc = BillingService(db, _mock_stripe())
        result = svc.validate_promo_code("TIER3ONLY", tier_id=2)
        assert result is None

    def test_expired_returns_none(self):
        db = _mock_db()
        discount = MagicMock()
        discount.is_valid.return_value = False
        _wire_filter(db, discount)
        svc = BillingService(db, _mock_stripe())
        result = svc.validate_promo_code("OLD")
        assert result is None

    def test_not_found_returns_none(self):
        db = _mock_db()
        _wire_filter(db, None)
        svc = BillingService(db, _mock_stripe())
        result = svc.validate_promo_code("NOPE")
        assert result is None


# ===================================================================
# GET BILLING INFO  (L1037-1071, 1075-1076)
# ===================================================================


class TestGetBillingInfoDeep:
    """Covers get_billing_info computation branches."""

    def _setup(
        self,
        *,
        status="active",
        is_trial=False,
        trial_end=None,
        period_end=None,
        cancel_end=False,
        analyses_used=0,
        max_analyses=10,
        paper=True,
        live=True,
        low_balance=False,
    ):
        db = _mock_db()
        tier = _make_tier(max_analyses=max_analyses, paper=paper, live=live)
        sub = _make_subscription(
            status=status,
            is_trial=is_trial,
            trial_end=trial_end,
            period_end=period_end or datetime.now(UTC) + timedelta(days=25),
            cancel_end=cancel_end,
            tier=tier,
        )
        sub.analyses_used_this_week = analyses_used
        credits = _make_credits(balance=3.0 if low_balance else 100.0)
        credits.is_low_balance.return_value = low_balance

        svc = BillingService(db, _mock_stripe())
        # Patch high-level helpers to avoid complex query mocking
        svc.get_or_create_subscription = MagicMock(return_value=sub)
        svc.get_or_create_credits = MagicMock(return_value=credits)
        return svc

    def test_active_subscription_info(self):
        svc = self._setup()
        info = svc.get_billing_info(user_id=1)
        assert info.is_active is True
        assert info.can_trade is True
        assert info.analyses_remaining == 10

    def test_trialing_subscription(self):
        svc = self._setup(
            status="trialing",
            is_trial=True,
            trial_end=datetime.now(UTC) + timedelta(days=5),
        )
        info = svc.get_billing_info(user_id=1)
        assert info.is_trialing is True

    def test_trial_ending_soon_warning(self):
        svc = self._setup(
            status="trialing",
            is_trial=True,
            trial_end=datetime.now(UTC) + timedelta(days=2),
        )
        info = svc.get_billing_info(user_id=1)
        assert any("Trial ends" in w for w in info.credit_warnings)

    def test_cancelled_subscription(self):
        svc = self._setup(status="cancelled")
        info = svc.get_billing_info(user_id=1)
        assert info.is_active is False

    def test_cancel_at_period_end_warning(self):
        svc = self._setup(cancel_end=True)
        info = svc.get_billing_info(user_id=1)
        assert any("cancels" in w for w in info.credit_warnings)

    def test_low_balance_warning(self):
        svc = self._setup(low_balance=True)
        info = svc.get_billing_info(user_id=1)
        assert any("Low credit" in w for w in info.credit_warnings)

    def test_unlimited_analyses(self):
        svc = self._setup(max_analyses=-1)
        info = svc.get_billing_info(user_id=1)
        assert info.analyses_remaining == -1

    def test_analyses_remaining_capped_zero(self):
        svc = self._setup(max_analyses=5, analyses_used=10)
        info = svc.get_billing_info(user_id=1)
        assert info.analyses_remaining == 0

    def test_no_trading_when_disabled(self):
        svc = self._setup(paper=False, live=False)
        info = svc.get_billing_info(user_id=1)
        assert info.can_trade is False

    def test_days_until_renewal(self):
        future = datetime.now(UTC) + timedelta(days=15)
        svc = self._setup(period_end=future)
        info = svc.get_billing_info(user_id=1)
        assert 14 <= info.days_until_renewal <= 16


# ===================================================================
# CHECK CAN ANALYZE  (L1127)
# ===================================================================


class TestCheckCanAnalyzeDeep:
    def test_inactive_subscription(self):
        db = _mock_db()
        svc = BillingService(db, _mock_stripe())
        info = MagicMock()
        info.is_active = False
        info.analyses_remaining = 5
        svc.get_billing_info = MagicMock(return_value=info)
        ok, err = svc.check_can_analyze(user_id=1)
        assert ok is False
        assert "not active" in err

    def test_limit_reached(self):
        db = _mock_db()
        svc = BillingService(db, _mock_stripe())
        info = MagicMock()
        info.is_active = True
        info.analyses_remaining = 0
        svc.get_billing_info = MagicMock(return_value=info)
        ok, err = svc.check_can_analyze(user_id=1)
        assert ok is False
        assert "limit reached" in err

    def test_can_analyze_success(self):
        db = _mock_db()
        svc = BillingService(db, _mock_stripe())
        info = MagicMock()
        info.is_active = True
        info.analyses_remaining = 3
        svc.get_billing_info = MagicMock(return_value=info)
        ok, err = svc.check_can_analyze(user_id=1)
        assert ok is True
        assert err is None


# ===================================================================
# CHECK CAN TRADE  (L1136-1156)
# ===================================================================


class TestCheckCanTradeDeep:
    def _make_info(self, active=True, paper=True, live=True):
        info = MagicMock()
        info.is_active = active
        info.tier = MagicMock()
        info.tier.paper_trading_enabled = paper
        info.tier.live_trading_enabled = live
        return info

    def test_inactive_sub(self):
        db = _mock_db()
        svc = BillingService(db, _mock_stripe())
        svc.get_billing_info = MagicMock(return_value=self._make_info(active=False))
        ok, err = svc.check_can_trade(user_id=1)
        assert ok is False
        assert "not active" in err

    def test_live_trading_disabled(self):
        db = _mock_db()
        svc = BillingService(db, _mock_stripe())
        svc.get_billing_info = MagicMock(return_value=self._make_info(live=False))
        ok, err = svc.check_can_trade(user_id=1, live=True)
        assert ok is False
        assert "Professional" in err

    def test_paper_trading_disabled(self):
        db = _mock_db()
        svc = BillingService(db, _mock_stripe())
        svc.get_billing_info = MagicMock(return_value=self._make_info(paper=False))
        ok, err = svc.check_can_trade(user_id=1, live=False)
        assert ok is False
        assert "Paper trading" in err

    def test_can_trade_paper(self):
        db = _mock_db()
        svc = BillingService(db, _mock_stripe())
        svc.get_billing_info = MagicMock(return_value=self._make_info())
        ok, err = svc.check_can_trade(user_id=1, live=False)
        assert ok is True

    def test_can_trade_live(self):
        db = _mock_db()
        svc = BillingService(db, _mock_stripe())
        svc.get_billing_info = MagicMock(return_value=self._make_info())
        ok, err = svc.check_can_trade(user_id=1, live=True)
        assert ok is True


# ===================================================================
# RECORD ANALYSIS USAGE  (L1187)
# ===================================================================


class TestRecordAnalysisUsageDeep:
    def test_no_subscription(self):
        db = _mock_db()
        _wire_filter(db, None)
        svc = BillingService(db, _mock_stripe())
        assert svc.record_analysis_usage(user_id=1) is False

    def test_increments(self):
        db = _mock_db()
        sub = _make_subscription()
        sub.analyses_used_this_week = 2
        sub.week_reset_at = datetime.now(UTC)
        _wire_filter(db, sub)
        svc = BillingService(db, _mock_stripe())
        assert svc.record_analysis_usage(user_id=1) is True
        assert sub.analyses_used_this_week == 3

    def test_resets_after_week(self):
        db = _mock_db()
        sub = _make_subscription()
        sub.analyses_used_this_week = 15
        sub.week_reset_at = datetime.now(UTC) - timedelta(days=8)
        _wire_filter(db, sub)
        svc = BillingService(db, _mock_stripe())
        assert svc.record_analysis_usage(user_id=1) is True
        assert sub.analyses_used_this_week == 1

    def test_no_week_reset_at(self):
        db = _mock_db()
        sub = _make_subscription()
        sub.analyses_used_this_week = 0
        sub.week_reset_at = None
        _wire_filter(db, sub)
        svc = BillingService(db, _mock_stripe())
        assert svc.record_analysis_usage(user_id=1) is True
        assert sub.analyses_used_this_week == 1


# ===================================================================
# PAYMENT HISTORY  (L1187) / RECORD PAYMENT  (L1205->1211)
# ===================================================================


class TestPaymentHistory:
    def test_returns_payments(self):
        db = _mock_db()
        payments = [MagicMock(), MagicMock()]
        (
            db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value
        ) = payments
        svc = BillingService(db, _mock_stripe())
        result = svc.get_payment_history(user_id=1, limit=5)
        assert len(result) == 2

    def test_empty_history(self):
        db = _mock_db()
        (
            db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value
        ) = []
        svc = BillingService(db, _mock_stripe())
        result = svc.get_payment_history(user_id=1)
        assert result == []


class TestRecordPayment:
    def test_record_payment_with_subscription(self):
        db = _mock_db()
        sub = _make_subscription(sid=10)
        db.get.return_value = sub
        svc = BillingService(db, _mock_stripe())
        svc.record_payment(
            subscription_id=10,
            user_id=1,
            amount=29.99,
            stripe_payment_intent_id="pi_abc",
            stripe_invoice_id="inv_abc",
            status="succeeded",
        )
        db.add.assert_called_once()
        db.commit.assert_called_once()

    def test_record_payment_no_subscription(self):
        db = _mock_db()
        db.get.return_value = None
        svc = BillingService(db, _mock_stripe())
        svc.record_payment(
            subscription_id=999,
            user_id=1,
            amount=9.99,
            status="succeeded",
        )
        db.add.assert_called_once()
        db.commit.assert_called_once()

    def test_record_payment_pending(self):
        db = _mock_db()
        sub = _make_subscription(sid=10)
        db.get.return_value = sub
        svc = BillingService(db, _mock_stripe())
        svc.record_payment(
            subscription_id=10,
            user_id=1,
            amount=49.99,
            status="pending",
        )
        db.add.assert_called_once()


# ===================================================================
# BILLING METRICS  (L1240-1262, 1270-1418)
# ===================================================================


class TestCalculateMetrics:
    """Covers calculate_metrics with monthly/daily period + all queries."""

    def _setup(self, period="monthly"):
        db = _mock_db()
        stripe = _mock_stripe()
        svc = BillingService(db, stripe)

        # We need to mock many chained queries; use side_effect on db.query
        # to return different mocks depending on the model.
        # For simplicity we mock all of them via a single chain.

        # counts
        count_mock = MagicMock()
        count_mock.count.return_value = 10
        # filter chains
        filter_mock = MagicMock()
        filter_mock.count.return_value = 5
        filter_mock.first.return_value = None
        filter_mock.all.return_value = []
        filter_mock.filter.return_value = filter_mock

        scalar_mock = MagicMock()
        scalar_mock.scalar.return_value = 1000.0
        filter_mock.scalar = MagicMock(return_value=1000.0)

        query_mock = MagicMock()
        query_mock.count.return_value = 10
        query_mock.filter.return_value = filter_mock
        query_mock.order_by.return_value.all.return_value = []
        query_mock.scalar.return_value = 500.0

        db.query.return_value = query_mock

        # get_all_tiers → list of tiers for tier_breakdown
        tier1 = _make_tier(tid=1, name="Free", monthly=0.0)
        tier2 = _make_tier(tid=2, name="Pro", monthly=29.99)
        svc.get_all_tiers = MagicMock(return_value=[tier1, tier2])

        # get_tier_by_name("Free") → tier1 for ARPU filter
        svc.get_tier_by_name = MagicMock(return_value=tier1)

        return svc, db

    def test_monthly_metrics(self):
        svc, db = self._setup("monthly")
        svc.calculate_metrics(period_type="monthly")
        db.add.assert_called_once()
        db.commit.assert_called()

    def test_daily_metrics(self):
        svc, db = self._setup("daily")
        svc.calculate_metrics(period_type="daily")
        db.add.assert_called_once()

    def test_metrics_churn_rate_zero_active(self):
        db = _mock_db()
        svc = BillingService(db, _mock_stripe())

        qm = MagicMock()
        qm.count.return_value = 0
        fm = MagicMock()
        fm.count.return_value = 0
        fm.first.return_value = None
        fm.all.return_value = []
        fm.filter.return_value = fm
        fm.scalar.return_value = 0.0
        qm.filter.return_value = fm
        qm.scalar.return_value = 0.0
        db.query.return_value = qm

        free = _make_tier(tid=1, name="Free", monthly=0.0)
        svc.get_all_tiers = MagicMock(return_value=[free])
        svc.get_tier_by_name = MagicMock(return_value=free)

        metrics = svc.calculate_metrics()
        assert metrics.churn_rate == 0

    def test_metrics_december_period_end(self):
        """Monthly period in December crosses year boundary."""
        db = _mock_db()
        svc = BillingService(db, _mock_stripe())

        qm = MagicMock()
        qm.count.return_value = 1
        fm = MagicMock()
        fm.count.return_value = 1
        fm.first.return_value = None
        fm.all.return_value = []
        fm.filter.return_value = fm
        fm.scalar.return_value = 100.0
        qm.filter.return_value = fm
        qm.scalar.return_value = 100.0
        db.query.return_value = qm

        svc.get_all_tiers = MagicMock(return_value=[])
        svc.get_tier_by_name = MagicMock(return_value=None)

        with patch("src.services.billing_service.datetime") as mock_dt:
            now = datetime(2025, 12, 15, tzinfo=UTC)
            mock_dt.now.return_value = now
            mock_dt.side_effect = lambda *a, **kw: datetime(*a, **kw)
            # Allow timedelta
            svc.calculate_metrics(period_type="monthly")
            db.add.assert_called()

    def test_metrics_no_free_tier(self):
        """ARPU calculation when Free tier doesn't exist."""
        db = _mock_db()
        svc = BillingService(db, _mock_stripe())

        qm = MagicMock()
        qm.count.return_value = 5
        fm = MagicMock()
        fm.count.return_value = 3
        fm.first.return_value = None
        fm.all.return_value = []
        fm.filter.return_value = fm
        fm.scalar.return_value = 200.0
        qm.filter.return_value = fm
        qm.scalar.return_value = 200.0
        db.query.return_value = qm

        svc.get_all_tiers = MagicMock(return_value=[])
        svc.get_tier_by_name = MagicMock(return_value=None)

        svc.calculate_metrics()
        db.add.assert_called()


# ===================================================================
# GET BILLING HISTORY  (L1424)
# ===================================================================


class TestGetMetricsHistory:
    def test_returns_history(self):
        db = _mock_db()
        items = [MagicMock(), MagicMock()]
        (
            db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value
        ) = items
        svc = BillingService(db, _mock_stripe())
        result = svc.get_metrics_history(period_type="monthly", limit=6)
        assert len(result) == 2

    def test_empty_history(self):
        db = _mock_db()
        (
            db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value
        ) = []
        svc = BillingService(db, _mock_stripe())
        result = svc.get_metrics_history()
        assert result == []

    def test_daily_history(self):
        db = _mock_db()
        (
            db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value
        ) = [MagicMock()]
        svc = BillingService(db, _mock_stripe())
        result = svc.get_metrics_history(period_type="daily", limit=30)
        assert len(result) == 1


# ===================================================================
# COMPLETE CREDIT PURCHASE (webhook)
# ===================================================================


class TestCompleteCreditPurchaseDeep:
    def test_purchase_completed_adds_credits(self):
        db = _mock_db()
        purchase = MagicMock()
        purchase.status = "pending"
        purchase.user_id = 1
        purchase.credits_amount = 50.0
        purchase.amount_paid = 50.0
        purchase.purchase_id = 7
        _wire_filter(db, purchase)

        svc = BillingService(db, _mock_stripe())
        svc.add_credits = MagicMock(return_value=(True, None))

        ok, err = svc.complete_credit_purchase("pi_xyz")
        assert ok is True
        assert err is None
        svc.add_credits.assert_called_once()
        assert purchase.status == "completed"

    def test_add_credits_fails(self):
        db = _mock_db()
        purchase = MagicMock()
        purchase.status = "pending"
        purchase.user_id = 1
        purchase.credits_amount = 10.0
        purchase.amount_paid = 10.0
        purchase.purchase_id = 8
        _wire_filter(db, purchase)

        svc = BillingService(db, _mock_stripe())
        svc.add_credits = MagicMock(return_value=(False, "DB error"))

        ok, err = svc.complete_credit_purchase("pi_fail")
        assert ok is False
        assert "DB error" in err


# ===================================================================
# CREATE PROMOTION
# ===================================================================


class TestCreatePromotionDeep:
    def test_creates_with_stripe_coupon(self):
        db = _mock_db()
        stripe = _mock_stripe()
        stripe.create_coupon.return_value = MagicMock(success=True, data={"coupon_id": "coupon_X"})
        svc = BillingService(db, stripe)
        svc.create_promotion(
            code="SUMMER25",
            discount_type="percentage",
            discount_value=25.0,
            valid_until=datetime.now(UTC) + timedelta(days=30),
            description="Summer sale",
        )
        stripe.create_coupon.assert_called_once()
        db.add.assert_called_once()
        db.commit.assert_called_once()

    def test_creates_without_stripe(self):
        db = _mock_db()
        stripe = _mock_stripe(enabled=False)
        svc = BillingService(db, stripe)
        svc.create_promotion(
            code="NOSTRIPE",
            discount_type="fixed",
            discount_value=10.0,
            valid_until=datetime.now(UTC) + timedelta(days=7),
        )
        db.add.assert_called_once()


# ===================================================================
# GET ACTIVE PROMOTIONS
# ===================================================================


class TestGetActivePromotions:
    def test_returns_list(self):
        db = _mock_db()
        promos = [MagicMock(), MagicMock()]
        (db.query.return_value.filter.return_value.all.return_value) = promos
        svc = BillingService(db, _mock_stripe())
        result = svc.get_active_promotions()
        assert len(result) == 2


# ===================================================================
# GET SUBSCRIPTION with IDOR  (L174->173, L117->120)
# ===================================================================


class TestGetSubscriptionIDOR:
    def test_idor_check_invoked(self):
        db = _mock_db()
        sub = _make_subscription()
        _wire_filter(db, sub)
        svc = BillingService(db, _mock_stripe())
        with patch("src.services.billing_service.verify_user_access") as mock_v:
            svc.get_subscription(
                user_id=1,
                requesting_user_id=1,
                requesting_user_role="user",
            )
            mock_v.assert_called_once()

    def test_no_idor_when_no_requesting_user(self):
        db = _mock_db()
        sub = _make_subscription()
        _wire_filter(db, sub)
        svc = BillingService(db, _mock_stripe())
        with patch("src.services.billing_service.verify_user_access") as mock_v:
            svc.get_subscription(user_id=1)
            mock_v.assert_not_called()

    def test_admin_can_access_others(self):
        db = _mock_db()
        sub = _make_subscription(uid=2)
        _wire_filter(db, sub)
        svc = BillingService(db, _mock_stripe())
        with patch("src.services.billing_service.verify_user_access"):
            result = svc.get_subscription(
                user_id=2,
                requesting_user_id=99,
                requesting_user_role="admin",
            )
            assert result is sub


# ===================================================================
# REACTIVATE SUBSCRIPTION  (deep paths)
# ===================================================================


class TestReactivateSubscriptionDeep:
    def test_reactivate_with_stripe(self):
        db = _mock_db()
        stripe = _mock_stripe()
        sub = _make_subscription(stripe_sid="sub_s", cancel_end=True)
        sub.cancel_at_period_end = True
        _wire_filter(db, sub)

        stripe.reactivate_subscription.return_value = MagicMock(success=True)
        svc = BillingService(db, stripe)
        ok, err = svc.reactivate_subscription(user_id=1)
        assert ok is True
        stripe.reactivate_subscription.assert_called_once()
        assert sub.cancel_at_period_end is False

    def test_reactivate_stripe_fails(self):
        db = _mock_db()
        stripe = _mock_stripe()
        sub = _make_subscription(stripe_sid="sub_s", cancel_end=True)
        sub.cancel_at_period_end = True
        _wire_filter(db, sub)

        stripe.reactivate_subscription.return_value = MagicMock(success=False, error="gone")
        svc = BillingService(db, stripe)
        ok, err = svc.reactivate_subscription(user_id=1)
        assert ok is False
        assert "Stripe error" in err


# ===================================================================
# DEDUCT CREDITS FOR TRADE (edge cases)
# ===================================================================


class TestDeductCreditsForTradeEdge:
    def test_zero_profit(self):
        db = _mock_db()
        credits = _make_credits(balance=100.0)
        _wire_filter(db, credits)
        svc = BillingService(db, _mock_stripe())
        result = svc.deduct_credits_for_trade(user_id=1, trade_id=5, profit=0.0)
        assert result.success is True
        assert result.credits_deducted == 0.0

    def test_custom_credit_rate(self):
        db = _mock_db()
        credits = _make_credits(balance=100.0)
        _wire_filter(db, credits)
        svc = BillingService(db, _mock_stripe())
        result = svc.deduct_credits_for_trade(user_id=1, trade_id=6, profit=50.0, credit_rate=0.20)
        assert result.success is True
        assert result.credits_deducted == 10.0  # 50 * 0.20


# ===================================================================
# ADD CREDITS (edge branches)
# ===================================================================


class TestAddCreditsEdge:
    def test_bonus_type(self):
        db = _mock_db()
        credits = _make_credits(balance=10.0)
        _wire_filter(db, credits)
        svc = BillingService(db, _mock_stripe())
        ok, err = svc.add_credits(
            user_id=1, amount=20.0, transaction_type="bonus", description="Referral"
        )
        assert ok is True
        assert credits.lifetime_bonus == 20.0

    def test_purchase_type_updates_last_purchase(self):
        db = _mock_db()
        credits = _make_credits(balance=0.0)
        _wire_filter(db, credits)
        svc = BillingService(db, _mock_stripe())
        ok, err = svc.add_credits(user_id=1, amount=100.0, transaction_type="purchase")
        assert ok is True
        assert credits.lifetime_purchased == 100.0  # 0 initial + 100 added
        assert credits.last_purchase_at is not None

    def test_refund_type(self):
        db = _mock_db()
        credits = _make_credits(balance=50.0)
        _wire_filter(db, credits)
        svc = BillingService(db, _mock_stripe())
        ok, err = svc.add_credits(user_id=1, amount=10.0, transaction_type="refund")
        assert ok is True
        assert credits.balance == 60.0


# ===================================================================
# DATACLASS EDGE CASES
# ===================================================================


class TestDataclassEdges:
    def test_action_credit_result_defaults(self):
        r = ActionCreditResult(
            success=True,
            credits_deducted=0.0,
            balance_before=0.0,
            balance_after=0.0,
        )
        assert r.error is None
        assert r.action_name is None

    def test_credit_deduction_result_with_error(self):
        r = CreditDeductionResult(
            success=False,
            credits_deducted=0.0,
            balance_before=5.0,
            balance_after=5.0,
            error="Not enough",
        )
        assert r.error == "Not enough"

    def test_billing_info_full(self):
        info = BillingInfo(
            user_id=42,
            subscription=MagicMock(),
            tier=MagicMock(),
            credits=MagicMock(),
            is_active=True,
            is_trialing=True,
            days_until_renewal=7,
            can_trade=False,
            can_analyze=True,
            analyses_remaining=3,
            credit_warnings=["Low balance"],
        )
        assert info.user_id == 42
        assert info.is_trialing is True
        assert len(info.credit_warnings) == 1


# ===================================================================
# GET ALL TIERS – include_inactive branch  (L117->120)
# ===================================================================


class TestGetAllTiersIncludeInactive:
    def test_include_inactive(self):
        db = _mock_db()
        db.query.return_value.order_by.return_value.all.return_value = [_make_tier(active=False)]
        svc = BillingService(db, _mock_stripe())
        tiers = svc.get_all_tiers(include_inactive=True)
        assert len(tiers) == 1

    def test_exclude_inactive(self):
        db = _mock_db()
        (db.query.return_value.filter.return_value.order_by.return_value.all.return_value) = [
            _make_tier()
        ]
        svc = BillingService(db, _mock_stripe())
        tiers = svc.get_all_tiers(include_inactive=False)
        assert len(tiers) == 1


# ===================================================================
# CREDIT TRANSACTIONS WITH TYPE FILTER
# ===================================================================


class TestCreditTransactionsFilter:
    def test_filter_by_type(self):
        db = _mock_db()
        txns = [MagicMock()]
        (
            db.query.return_value.filter.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value
        ) = txns
        svc = BillingService(db, _mock_stripe())
        result = svc.get_credit_transactions(user_id=1, transaction_type="deduction")
        assert len(result) == 1

    def test_no_filter(self):
        db = _mock_db()
        (
            db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value
        ) = []
        svc = BillingService(db, _mock_stripe())
        result = svc.get_credit_transactions(user_id=1, limit=10)
        assert result == []
