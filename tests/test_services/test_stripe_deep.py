"""
Deep coverage tests for src.services.stripe_service.

Covers missed lines: 121, 173-178, 187-200, 227-270, 278-288, 313-353,
371-397, 403-417, 444-476, 482-492, 496-503, 534-566, 573-579, 587-594,
600-615, 640-669, 686-698, 708-721, 744-763, 775-784, 800-818.
"""

from unittest.mock import MagicMock, patch

import pytest
import stripe as stripe_mod

from src.services.stripe_service import StripeService, get_stripe_service

# ── Helpers ──────────────────────────────────────────────────────────────


def _make_enabled_service() -> StripeService:
    """Return a StripeService with ``enabled=True`` and mocked internals."""
    with patch("src.services.stripe_service.get_settings") as m_settings:
        m_settings.return_value = MagicMock(
            stripe_api_key="sk_test_deep",
            stripe_webhook_secret="whsec_deep",
        )
        with patch("stripe.StripeClient"):
            svc = StripeService()
    return svc


def _make_disabled_service() -> StripeService:
    """Return a StripeService with ``enabled=False``."""
    with patch("src.services.stripe_service.get_settings") as m_settings:
        m_settings.return_value = MagicMock(
            stripe_api_key="",
            stripe_webhook_secret="",
        )
        svc = StripeService()
    return svc


def _stripe_error(
    msg: str = "boom",
    user_message: str | None = None,
    code: str | None = None,
) -> stripe_mod.error.StripeError:
    """Create a real StripeError that can be raised, with optional overrides."""

    class _Err(stripe_mod.error.StripeError):
        """StripeError subclass that allows overriding user_message."""

        @property  # type: ignore[override]
        def user_message(self):  # noqa: N805
            return user_message

    err = _Err(msg)
    err.code = code
    return err


# ── __init__ – explicit api_key / webhook_secret args (line 121) ─────────


class TestInitExplicitArgs:
    @patch("src.services.stripe_service.get_settings")
    def test_explicit_api_key_overrides_settings(self, m_settings):
        m_settings.return_value = MagicMock(
            stripe_api_key="sk_from_settings",
            stripe_webhook_secret="whsec_from_settings",
        )
        with patch("stripe.StripeClient"):
            svc = StripeService(api_key="sk_explicit", webhook_secret="whsec_explicit")
        assert svc.api_key == "sk_explicit"
        assert svc.webhook_secret == "whsec_explicit"
        assert svc.enabled is True


# ── client property ──────────────────────────────────────────────────────


class TestClientProperty:
    def test_returns_client_when_enabled(self):
        svc = _make_enabled_service()
        assert svc.client is svc._client

    def test_raises_when_disabled(self):
        svc = _make_disabled_service()
        with pytest.raises(RuntimeError, match="not configured"):
            _ = svc.client


# ── create_customer (lines 173-178) ──────────────────────────────────────


class TestCreateCustomerDeep:
    @patch("src.services.stripe_service.stripe")
    def test_success_without_name(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Customer.create.return_value = MagicMock(id="cus_noname")
        m_stripe.error = stripe_mod.error

        result = svc.create_customer(email="a@b.com")
        assert result.success is True
        assert result.data["customer_id"] == "cus_noname"
        call_kw = m_stripe.Customer.create.call_args.kwargs
        assert "name" not in call_kw

    @patch("src.services.stripe_service.stripe")
    def test_success_with_metadata(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Customer.create.return_value = MagicMock(id="cus_meta")
        m_stripe.error = stripe_mod.error

        result = svc.create_customer(
            email="m@b.com",
            user_id=42,
            metadata={"team": "alpha"},
        )
        assert result.success is True
        call_kw = m_stripe.Customer.create.call_args.kwargs
        assert call_kw["metadata"]["user_id"] == "42"
        assert call_kw["metadata"]["team"] == "alpha"

    @patch("src.services.stripe_service.stripe")
    def test_error_with_user_message(self, m_stripe):
        svc = _make_enabled_service()
        err = _stripe_error("raw", user_message="friendly msg", code="card_declined")
        m_stripe.Customer.create.side_effect = err
        m_stripe.error = stripe_mod.error

        result = svc.create_customer(email="e@e.com")
        assert result.success is False
        assert result.error == "friendly msg"
        assert result.error_code == "card_declined"


# ── get_customer (lines 187-200) ─────────────────────────────────────────


class TestGetCustomerDeep:
    @patch("src.services.stripe_service.stripe")
    def test_success(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Customer.retrieve.return_value = {"id": "cus_1", "email": "x@y.com"}
        m_stripe.error = stripe_mod.error

        result = svc.get_customer("cus_1")
        assert result.success is True
        assert result.data["id"] == "cus_1"

    @patch("src.services.stripe_service.stripe")
    def test_error(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Customer.retrieve.side_effect = _stripe_error("not found")
        m_stripe.error = stripe_mod.error

        result = svc.get_customer("cus_bad")
        assert result.success is False
        assert "not found" in result.error


# ── update_customer (lines 227-270) ──────────────────────────────────────


class TestUpdateCustomerDeep:
    @patch("src.services.stripe_service.stripe")
    def test_update_all_fields(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Customer.modify.return_value = {"id": "cus_1"}
        m_stripe.error = stripe_mod.error

        result = svc.update_customer(
            "cus_1",
            email="new@e.com",
            name="New Name",
            metadata={"k": "v"},
        )
        assert result.success is True
        kw = m_stripe.Customer.modify.call_args.kwargs
        assert kw["email"] == "new@e.com"
        assert kw["name"] == "New Name"
        assert kw["metadata"] == {"k": "v"}

    @patch("src.services.stripe_service.stripe")
    def test_update_email_only(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Customer.modify.return_value = {"id": "cus_1"}
        m_stripe.error = stripe_mod.error

        result = svc.update_customer("cus_1", email="e@e.com")
        assert result.success is True

    @patch("src.services.stripe_service.stripe")
    def test_update_error(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Customer.modify.side_effect = _stripe_error("update fail")
        m_stripe.error = stripe_mod.error

        result = svc.update_customer("cus_1", name="X")
        assert result.success is False
        assert "update fail" in result.error

    def test_update_disabled(self):
        svc = _make_disabled_service()
        result = svc.update_customer("cus_1")
        assert result.success is False


# ── create_subscription (lines 278-288, 313-353) ─────────────────────────


class TestCreateSubscriptionDeep:
    @patch("src.services.stripe_service.stripe")
    def test_success_basic(self, m_stripe):
        svc = _make_enabled_service()
        sub = MagicMock(
            id="sub_1",
            status="active",
            latest_invoice=MagicMock(payment_intent=MagicMock(client_secret="cs_secret")),
        )
        m_stripe.Subscription.create.return_value = sub
        m_stripe.error = stripe_mod.error

        result = svc.create_subscription("cus_1", "price_1")
        assert result.success is True
        assert result.subscription_id == "sub_1"
        assert result.client_secret == "cs_secret"
        assert result.status == "active"

    @patch("src.services.stripe_service.stripe")
    def test_with_trial_and_coupon(self, m_stripe):
        svc = _make_enabled_service()
        sub = MagicMock(
            id="sub_trial",
            status="trialing",
            latest_invoice=MagicMock(payment_intent=None),
        )
        m_stripe.Subscription.create.return_value = sub
        m_stripe.error = stripe_mod.error

        result = svc.create_subscription("cus_1", "price_1", trial_days=14, coupon_id="WELCOME")
        assert result.success is True
        assert result.client_secret is None
        call_kw = m_stripe.Subscription.create.call_args.kwargs
        assert call_kw["trial_period_days"] == 14
        assert call_kw["coupon"] == "WELCOME"

    @patch("src.services.stripe_service.stripe")
    def test_with_metadata(self, m_stripe):
        svc = _make_enabled_service()
        sub = MagicMock(
            id="sub_m",
            status="active",
            latest_invoice=None,
        )
        m_stripe.Subscription.create.return_value = sub
        m_stripe.error = stripe_mod.error

        result = svc.create_subscription("cus_1", "price_1", metadata={"tier": "pro"})
        assert result.success is True
        assert result.client_secret is None
        call_kw = m_stripe.Subscription.create.call_args.kwargs
        assert call_kw["metadata"] == {"tier": "pro"}

    @patch("src.services.stripe_service.stripe")
    def test_trial_zero_skipped(self, m_stripe):
        svc = _make_enabled_service()
        sub = MagicMock(
            id="sub_z",
            status="active",
            latest_invoice=None,
        )
        m_stripe.Subscription.create.return_value = sub
        m_stripe.error = stripe_mod.error

        svc.create_subscription("cus_1", "price_1", trial_days=0)
        call_kw = m_stripe.Subscription.create.call_args.kwargs
        assert "trial_period_days" not in call_kw

    @patch("src.services.stripe_service.stripe")
    def test_error_with_user_message(self, m_stripe):
        svc = _make_enabled_service()
        err = _stripe_error("raw", user_message="friendly", code="resource_missing")
        m_stripe.Subscription.create.side_effect = err
        m_stripe.error = stripe_mod.error

        result = svc.create_subscription("cus_1", "price_bad")
        assert result.success is False
        assert result.error == "friendly"
        assert result.error_code == "resource_missing"

    def test_disabled(self):
        svc = _make_disabled_service()
        result = svc.create_subscription("cus_1", "price_1")
        assert result.success is False


# ── get_subscription (lines 371-397) ─────────────────────────────────────


class TestGetSubscriptionDeep:
    @patch("src.services.stripe_service.stripe")
    def test_success(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Subscription.retrieve.return_value = {"id": "sub_1"}
        m_stripe.error = stripe_mod.error

        result = svc.get_subscription("sub_1")
        assert result.success is True
        m_stripe.Subscription.retrieve.assert_called_once_with(
            "sub_1", expand=["latest_invoice", "customer"]
        )

    @patch("src.services.stripe_service.stripe")
    def test_error(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Subscription.retrieve.side_effect = _stripe_error("nope")
        m_stripe.error = stripe_mod.error

        result = svc.get_subscription("sub_bad")
        assert result.success is False

    def test_disabled(self):
        svc = _make_disabled_service()
        result = svc.get_subscription("sub_1")
        assert result.success is False


# ── update_subscription (lines 403-417) ──────────────────────────────────


class TestUpdateSubscriptionDeep:
    @patch("src.services.stripe_service.stripe")
    def test_change_price(self, m_stripe):
        svc = _make_enabled_service()
        current_sub = MagicMock()
        current_sub.items.data = [MagicMock(id="si_old")]
        m_stripe.Subscription.retrieve.return_value = current_sub
        m_stripe.Subscription.modify.return_value = MagicMock(id="sub_1", status="active")
        m_stripe.error = stripe_mod.error

        result = svc.update_subscription("sub_1", price_id="price_new")
        assert result.success is True
        call_kw = m_stripe.Subscription.modify.call_args.kwargs
        assert call_kw["items"] == [{"id": "si_old", "price": "price_new"}]
        assert call_kw["proration_behavior"] == "create_prorations"

    @patch("src.services.stripe_service.stripe")
    def test_apply_coupon(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Subscription.modify.return_value = MagicMock(id="sub_1", status="active")
        m_stripe.error = stripe_mod.error

        result = svc.update_subscription("sub_1", coupon_id="SAVE20")
        assert result.success is True
        call_kw = m_stripe.Subscription.modify.call_args.kwargs
        assert call_kw["coupon"] == "SAVE20"

    @patch("src.services.stripe_service.stripe")
    def test_cancel_at_period_end(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Subscription.modify.return_value = MagicMock(id="sub_1", status="active")
        m_stripe.error = stripe_mod.error

        result = svc.update_subscription("sub_1", cancel_at_period_end=True)
        assert result.success is True
        call_kw = m_stripe.Subscription.modify.call_args.kwargs
        assert call_kw["cancel_at_period_end"] is True

    @patch("src.services.stripe_service.stripe")
    def test_update_metadata(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Subscription.modify.return_value = MagicMock(id="sub_1", status="active")
        m_stripe.error = stripe_mod.error

        result = svc.update_subscription("sub_1", metadata={"note": "upgraded"})
        assert result.success is True

    @patch("src.services.stripe_service.stripe")
    def test_error_with_user_message(self, m_stripe):
        svc = _make_enabled_service()
        err = _stripe_error("raw", user_message="user friendly")
        m_stripe.Subscription.modify.side_effect = err
        m_stripe.error = stripe_mod.error

        result = svc.update_subscription("sub_1", coupon_id="BAD")
        assert result.success is False
        assert result.error == "user friendly"

    @patch("src.services.stripe_service.stripe")
    def test_error_without_user_message(self, m_stripe):
        svc = _make_enabled_service()
        err = _stripe_error("plain error")
        m_stripe.Subscription.modify.side_effect = err
        m_stripe.error = stripe_mod.error

        result = svc.update_subscription("sub_1", coupon_id="X")
        assert result.success is False
        # user_message property returns None → str(None) == "None"
        assert result.error is not None

    def test_disabled(self):
        svc = _make_disabled_service()
        result = svc.update_subscription("sub_1")
        assert result.success is False


# ── cancel_subscription (lines 444-476) ──────────────────────────────────


class TestCancelSubscriptionDeep:
    @patch("src.services.stripe_service.stripe")
    def test_cancel_immediately(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Subscription.delete.return_value = MagicMock(id="sub_1", status="canceled")
        m_stripe.error = stripe_mod.error

        result = svc.cancel_subscription("sub_1", immediately=True)
        assert result.success is True
        assert result.status == "canceled"
        m_stripe.Subscription.delete.assert_called_once_with("sub_1")

    @patch("src.services.stripe_service.stripe")
    def test_cancel_at_period_end(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Subscription.modify.return_value = MagicMock(id="sub_1", status="active")
        m_stripe.error = stripe_mod.error

        result = svc.cancel_subscription("sub_1", immediately=False)
        assert result.success is True
        call_kw = m_stripe.Subscription.modify.call_args.kwargs
        assert call_kw["cancel_at_period_end"] is True

    @patch("src.services.stripe_service.stripe")
    def test_cancel_with_reason(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Subscription.modify.return_value = MagicMock(id="sub_1", status="active")
        m_stripe.error = stripe_mod.error

        result = svc.cancel_subscription("sub_1", cancellation_reason="too expensive")
        assert result.success is True
        call_kw = m_stripe.Subscription.modify.call_args.kwargs
        assert call_kw["metadata"]["cancellation_reason"] == "too expensive"

    @patch("src.services.stripe_service.stripe")
    def test_cancel_without_reason(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Subscription.modify.return_value = MagicMock(id="sub_1", status="active")
        m_stripe.error = stripe_mod.error

        result = svc.cancel_subscription("sub_1")
        assert result.success is True
        call_kw = m_stripe.Subscription.modify.call_args.kwargs
        # metadata should be None when no reason
        assert call_kw.get("metadata") is None

    @patch("src.services.stripe_service.stripe")
    def test_cancel_error(self, m_stripe):
        svc = _make_enabled_service()
        err = _stripe_error("cancel fail", user_message="cancel denied")
        m_stripe.Subscription.delete.side_effect = err
        m_stripe.error = stripe_mod.error

        result = svc.cancel_subscription("sub_1", immediately=True)
        assert result.success is False
        assert result.error == "cancel denied"

    def test_cancel_disabled(self):
        svc = _make_disabled_service()
        result = svc.cancel_subscription("sub_1")
        assert result.success is False


# ── reactivate_subscription (lines 482-492) ──────────────────────────────


class TestReactivateSubscriptionDeep:
    @patch("src.services.stripe_service.stripe")
    def test_success(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Subscription.modify.return_value = MagicMock(id="sub_1", status="active")
        m_stripe.error = stripe_mod.error

        result = svc.reactivate_subscription("sub_1")
        assert result.success is True
        assert result.subscription_id == "sub_1"
        assert result.status == "active"
        call_kw = m_stripe.Subscription.modify.call_args.kwargs
        assert call_kw["cancel_at_period_end"] is False

    @patch("src.services.stripe_service.stripe")
    def test_error(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Subscription.modify.side_effect = _stripe_error("cannot")
        m_stripe.error = stripe_mod.error

        result = svc.reactivate_subscription("sub_1")
        assert result.success is False
        assert "cannot" in result.error

    def test_disabled(self):
        svc = _make_disabled_service()
        result = svc.reactivate_subscription("sub_1")
        assert result.success is False


# ── create_payment_intent (lines 496-503, 534-566) ───────────────────────


class TestCreatePaymentIntentDeep:
    @patch("src.services.stripe_service.stripe")
    def test_success_basic(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.PaymentIntent.create.return_value = MagicMock(
            id="pi_1", client_secret="pi_cs_1", status="requires_payment_method"
        )
        m_stripe.error = stripe_mod.error

        result = svc.create_payment_intent("cus_1", 49.99)
        assert result.success is True
        assert result.payment_intent_id == "pi_1"
        assert result.client_secret == "pi_cs_1"
        call_kw = m_stripe.PaymentIntent.create.call_args.kwargs
        assert call_kw["amount"] == 4999
        assert call_kw["currency"] == "usd"

    @patch("src.services.stripe_service.stripe")
    def test_with_description_and_metadata(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.PaymentIntent.create.return_value = MagicMock(
            id="pi_2", client_secret="cs_2", status="requires_payment_method"
        )
        m_stripe.error = stripe_mod.error

        result = svc.create_payment_intent(
            "cus_1",
            100.0,
            currency="eur",
            description="100 credits",
            metadata={"credits": "100"},
        )
        assert result.success is True
        call_kw = m_stripe.PaymentIntent.create.call_args.kwargs
        assert call_kw["description"] == "100 credits"
        assert call_kw["metadata"] == {"credits": "100"}
        assert call_kw["currency"] == "eur"

    @patch("src.services.stripe_service.stripe")
    def test_error(self, m_stripe):
        svc = _make_enabled_service()
        err = _stripe_error("raw", user_message="card error")
        m_stripe.PaymentIntent.create.side_effect = err
        m_stripe.error = stripe_mod.error

        result = svc.create_payment_intent("cus_1", 10.0)
        assert result.success is False
        assert result.error == "card error"

    def test_disabled(self):
        svc = _make_disabled_service()
        result = svc.create_payment_intent("cus_1", 10.0)
        assert result.success is False


# ── confirm_payment_intent (lines 573-579) ───────────────────────────────


class TestConfirmPaymentIntentDeep:
    @patch("src.services.stripe_service.stripe")
    def test_success(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.PaymentIntent.confirm.return_value = MagicMock(id="pi_1", status="succeeded")
        m_stripe.error = stripe_mod.error

        result = svc.confirm_payment_intent("pi_1")
        assert result.success is True
        assert result.payment_intent_id == "pi_1"
        assert result.status == "succeeded"

    @patch("src.services.stripe_service.stripe")
    def test_error(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.PaymentIntent.confirm.side_effect = _stripe_error("auth fail")
        m_stripe.error = stripe_mod.error

        result = svc.confirm_payment_intent("pi_bad")
        assert result.success is False
        assert "auth fail" in result.error

    def test_disabled(self):
        svc = _make_disabled_service()
        result = svc.confirm_payment_intent("pi_1")
        assert result.success is False


# ── get_payment_intent (lines 587-594) ───────────────────────────────────


class TestGetPaymentIntentDeep:
    @patch("src.services.stripe_service.stripe")
    def test_success(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.PaymentIntent.retrieve.return_value = {"id": "pi_1"}
        m_stripe.error = stripe_mod.error

        result = svc.get_payment_intent("pi_1")
        assert result.success is True
        assert result.data["id"] == "pi_1"

    @patch("src.services.stripe_service.stripe")
    def test_error(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.PaymentIntent.retrieve.side_effect = _stripe_error("nope")
        m_stripe.error = stripe_mod.error

        result = svc.get_payment_intent("pi_bad")
        assert result.success is False

    def test_disabled(self):
        svc = _make_disabled_service()
        result = svc.get_payment_intent("pi_1")
        assert result.success is False


# ── create_coupon (lines 600-615) ────────────────────────────────────────


class TestCreateCouponDeep:
    @patch("src.services.stripe_service.stripe")
    def test_percentage_coupon(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Coupon.create.return_value = MagicMock(id="SAVE20")
        m_stripe.error = stripe_mod.error

        result = svc.create_coupon(
            coupon_id="SAVE20",
            discount_type="percentage",
            discount_value=20.0,
        )
        assert result.success is True
        assert result.data["coupon_id"] == "SAVE20"
        call_kw = m_stripe.Coupon.create.call_args.kwargs
        assert call_kw["percent_off"] == 20.0
        assert "amount_off" not in call_kw

    @patch("src.services.stripe_service.stripe")
    def test_fixed_coupon(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Coupon.create.return_value = MagicMock(id="FLAT5")
        m_stripe.error = stripe_mod.error

        result = svc.create_coupon(
            coupon_id="FLAT5",
            discount_type="fixed",
            discount_value=5.0,
        )
        assert result.success is True
        call_kw = m_stripe.Coupon.create.call_args.kwargs
        assert call_kw["amount_off"] == 500
        assert call_kw["currency"] == "usd"

    @patch("src.services.stripe_service.stripe")
    def test_repeating_coupon_with_metadata(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Coupon.create.return_value = MagicMock(id="REP3")
        m_stripe.error = stripe_mod.error

        result = svc.create_coupon(
            coupon_id="REP3",
            discount_type="percentage",
            discount_value=10.0,
            duration="repeating",
            duration_months=3,
            max_redemptions=100,
            metadata={"campaign": "spring"},
        )
        assert result.success is True
        call_kw = m_stripe.Coupon.create.call_args.kwargs
        assert call_kw["duration"] == "repeating"
        assert call_kw["duration_in_months"] == 3
        assert call_kw["max_redemptions"] == 100
        assert call_kw["metadata"] == {"campaign": "spring"}

    @patch("src.services.stripe_service.stripe")
    def test_error(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Coupon.create.side_effect = _stripe_error("dup")
        m_stripe.error = stripe_mod.error

        result = svc.create_coupon("DUP", "percentage", 10.0)
        assert result.success is False
        assert "dup" in result.error

    def test_disabled(self):
        svc = _make_disabled_service()
        result = svc.create_coupon("X", "percentage", 10.0)
        assert result.success is False


# ── delete_coupon (lines 640-669) ────────────────────────────────────────


class TestDeleteCouponDeep:
    @patch("src.services.stripe_service.stripe")
    def test_success(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Coupon.delete.return_value = None
        m_stripe.error = stripe_mod.error

        result = svc.delete_coupon("SAVE20")
        assert result.success is True
        m_stripe.Coupon.delete.assert_called_once_with("SAVE20")

    @patch("src.services.stripe_service.stripe")
    def test_error(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Coupon.delete.side_effect = _stripe_error("no such coupon")
        m_stripe.error = stripe_mod.error

        result = svc.delete_coupon("GONE")
        assert result.success is False
        assert "no such coupon" in result.error

    def test_disabled(self):
        svc = _make_disabled_service()
        result = svc.delete_coupon("X")
        assert result.success is False


# ── get_invoice (lines 686-698) ──────────────────────────────────────────


class TestGetInvoiceDeep:
    @patch("src.services.stripe_service.stripe")
    def test_success(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Invoice.retrieve.return_value = {"id": "in_1", "total": 2999}
        m_stripe.error = stripe_mod.error

        result = svc.get_invoice("in_1")
        assert result.success is True
        assert result.data["total"] == 2999

    @patch("src.services.stripe_service.stripe")
    def test_error(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Invoice.retrieve.side_effect = _stripe_error("not found")
        m_stripe.error = stripe_mod.error

        result = svc.get_invoice("in_bad")
        assert result.success is False

    def test_disabled(self):
        svc = _make_disabled_service()
        result = svc.get_invoice("in_1")
        assert result.success is False


# ── list_customer_invoices (lines 708-721) ───────────────────────────────


class TestListCustomerInvoicesDeep:
    @patch("src.services.stripe_service.stripe")
    def test_success_defaults(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Invoice.list.return_value = MagicMock(data=[{"id": "in_1"}, {"id": "in_2"}])
        m_stripe.error = stripe_mod.error

        result = svc.list_customer_invoices("cus_1")
        assert result.success is True
        assert len(result.data) == 2
        call_kw = m_stripe.Invoice.list.call_args.kwargs
        assert call_kw["customer"] == "cus_1"
        assert call_kw["limit"] == 10

    @patch("src.services.stripe_service.stripe")
    def test_with_status_filter(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Invoice.list.return_value = MagicMock(data=[])
        m_stripe.error = stripe_mod.error

        result = svc.list_customer_invoices("cus_1", limit=5, status="paid")
        assert result.success is True
        call_kw = m_stripe.Invoice.list.call_args.kwargs
        assert call_kw["status"] == "paid"
        assert call_kw["limit"] == 5

    @patch("src.services.stripe_service.stripe")
    def test_error(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Invoice.list.side_effect = _stripe_error("invoice err")
        m_stripe.error = stripe_mod.error

        result = svc.list_customer_invoices("cus_bad")
        assert result.success is False

    def test_disabled(self):
        svc = _make_disabled_service()
        result = svc.list_customer_invoices("cus_1")
        assert result.success is False


# ── create_refund (lines 744-763) ────────────────────────────────────────


class TestCreateRefundDeep:
    @patch("src.services.stripe_service.stripe")
    def test_refund_by_payment_intent(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Refund.create.return_value = MagicMock(id="re_1")
        m_stripe.error = stripe_mod.error

        result = svc.create_refund(payment_intent_id="pi_1")
        assert result.success is True
        call_kw = m_stripe.Refund.create.call_args.kwargs
        assert call_kw["payment_intent"] == "pi_1"

    @patch("src.services.stripe_service.stripe")
    def test_refund_by_charge(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Refund.create.return_value = MagicMock(id="re_2")
        m_stripe.error = stripe_mod.error

        result = svc.create_refund(charge_id="ch_1")
        assert result.success is True
        call_kw = m_stripe.Refund.create.call_args.kwargs
        assert call_kw["charge"] == "ch_1"

    @patch("src.services.stripe_service.stripe")
    def test_partial_refund_with_reason(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Refund.create.return_value = MagicMock(id="re_3")
        m_stripe.error = stripe_mod.error

        result = svc.create_refund(
            payment_intent_id="pi_1",
            amount=5.50,
            reason="requested_by_customer",
        )
        assert result.success is True
        call_kw = m_stripe.Refund.create.call_args.kwargs
        assert call_kw["amount"] == 550
        assert call_kw["reason"] == "requested_by_customer"

    def test_no_identifier(self):
        svc = _make_enabled_service()
        result = svc.create_refund()
        assert result.success is False
        assert "Must provide" in result.error

    @patch("src.services.stripe_service.stripe")
    def test_error(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Refund.create.side_effect = _stripe_error("refund fail")
        m_stripe.error = stripe_mod.error

        result = svc.create_refund(payment_intent_id="pi_bad")
        assert result.success is False
        assert "refund fail" in result.error

    def test_disabled(self):
        svc = _make_disabled_service()
        result = svc.create_refund(payment_intent_id="pi_1")
        assert result.success is False


# ── verify_webhook (lines 775-784) ───────────────────────────────────────


class TestVerifyWebhookDeep:
    @patch("src.services.stripe_service.stripe")
    def test_success(self, m_stripe):
        svc = _make_enabled_service()
        event_data = {"type": "invoice.paid", "data": {"object": {}}}
        m_stripe.Webhook.construct_event.return_value = event_data
        m_stripe.error = stripe_mod.error

        ok, event = svc.verify_webhook(b"payload", "sig_header")
        assert ok is True
        assert event == event_data
        m_stripe.Webhook.construct_event.assert_called_once_with(
            b"payload", "sig_header", "whsec_deep"
        )

    @patch("src.services.stripe_service.stripe")
    def test_invalid_payload(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Webhook.construct_event.side_effect = ValueError("bad json")
        m_stripe.error = stripe_mod.error

        ok, event = svc.verify_webhook(b"bad", "sig")
        assert ok is False
        assert event is None

    @patch("src.services.stripe_service.stripe")
    def test_invalid_signature(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Webhook.construct_event.side_effect = stripe_mod.error.SignatureVerificationError(
            "bad sig", "sig_header"
        )
        m_stripe.error = stripe_mod.error

        ok, event = svc.verify_webhook(b"payload", "bad_sig")
        assert ok is False
        assert event is None

    def test_no_webhook_secret(self):
        svc = _make_enabled_service()
        svc.webhook_secret = None

        ok, event = svc.verify_webhook(b"payload", "sig")
        assert ok is False
        assert event is None


# ── create_product (lines 800-818) ───────────────────────────────────────


class TestCreateProductDeep:
    @patch("src.services.stripe_service.stripe")
    def test_success_name_only(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Product.create.return_value = MagicMock(id="prod_1")
        m_stripe.error = stripe_mod.error

        result = svc.create_product("Pro Plan")
        assert result.success is True
        assert result.data["product_id"] == "prod_1"

    @patch("src.services.stripe_service.stripe")
    def test_success_with_description_and_metadata(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Product.create.return_value = MagicMock(id="prod_2")
        m_stripe.error = stripe_mod.error

        result = svc.create_product(
            "Professional", description="Full access", metadata={"tier": "pro"}
        )
        assert result.success is True
        call_kw = m_stripe.Product.create.call_args.kwargs
        assert call_kw["description"] == "Full access"
        assert call_kw["metadata"] == {"tier": "pro"}

    @patch("src.services.stripe_service.stripe")
    def test_error(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Product.create.side_effect = _stripe_error("product err")
        m_stripe.error = stripe_mod.error

        result = svc.create_product("Bad")
        assert result.success is False
        assert "product err" in result.error

    def test_disabled(self):
        svc = _make_disabled_service()
        result = svc.create_product("X")
        assert result.success is False


# ── create_price ─────────────────────────────────────────────────────────


class TestCreatePriceDeep:
    @patch("src.services.stripe_service.stripe")
    def test_one_time_price(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Price.create.return_value = MagicMock(id="price_1")
        m_stripe.error = stripe_mod.error

        result = svc.create_price("prod_1", 29.99)
        assert result.success is True
        assert result.data["price_id"] == "price_1"
        call_kw = m_stripe.Price.create.call_args.kwargs
        assert call_kw["unit_amount"] == 2999
        assert call_kw["currency"] == "usd"
        assert "recurring" not in call_kw

    @patch("src.services.stripe_service.stripe")
    def test_recurring_price_with_metadata(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Price.create.return_value = MagicMock(id="price_2")
        m_stripe.error = stripe_mod.error

        result = svc.create_price(
            "prod_1",
            9.99,
            currency="eur",
            recurring_interval="month",
            metadata={"plan": "basic"},
        )
        assert result.success is True
        call_kw = m_stripe.Price.create.call_args.kwargs
        assert call_kw["recurring"] == {"interval": "month"}
        assert call_kw["metadata"] == {"plan": "basic"}

    @patch("src.services.stripe_service.stripe")
    def test_error(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.Price.create.side_effect = _stripe_error("price err")
        m_stripe.error = stripe_mod.error

        result = svc.create_price("prod_bad", 1.0)
        assert result.success is False

    def test_disabled(self):
        svc = _make_disabled_service()
        result = svc.create_price("prod_1", 10.0)
        assert result.success is False


# ── create_billing_portal_session ────────────────────────────────────────


class TestCreateBillingPortalSessionDeep:
    @patch("src.services.stripe_service.stripe")
    def test_success(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.billing_portal.Session.create.return_value = MagicMock(
            url="https://billing.stripe.com/session/xyz"
        )
        m_stripe.error = stripe_mod.error

        result = svc.create_billing_portal_session("cus_1", "https://app.example.com/account")
        assert result.success is True
        assert "billing.stripe.com" in result.data["url"]

    @patch("src.services.stripe_service.stripe")
    def test_error(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.billing_portal.Session.create.side_effect = _stripe_error("portal err")
        m_stripe.error = stripe_mod.error

        result = svc.create_billing_portal_session("cus_bad", "https://x.com")
        assert result.success is False

    def test_disabled(self):
        svc = _make_disabled_service()
        result = svc.create_billing_portal_session("cus_1", "https://x.com")
        assert result.success is False


# ── create_checkout_session ──────────────────────────────────────────────


class TestCreateCheckoutSessionDeep:
    @patch("src.services.stripe_service.stripe")
    def test_subscription_checkout(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.checkout.Session.create.return_value = MagicMock(
            url="https://checkout.stripe.com/c/cs_1", id="cs_1"
        )
        m_stripe.error = stripe_mod.error

        result = svc.create_checkout_session(
            "cus_1",
            "price_1",
            "https://app.com/success",
            "https://app.com/cancel",
        )
        assert result.success is True
        assert result.data["session_id"] == "cs_1"
        assert "checkout.stripe.com" in result.data["url"]

    @patch("src.services.stripe_service.stripe")
    def test_subscription_with_trial(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.checkout.Session.create.return_value = MagicMock(
            url="https://checkout.stripe.com/c/cs_2", id="cs_2"
        )
        m_stripe.error = stripe_mod.error

        result = svc.create_checkout_session(
            "cus_1",
            "price_1",
            "https://app.com/ok",
            "https://app.com/no",
            trial_days=7,
        )
        assert result.success is True
        call_kw = m_stripe.checkout.Session.create.call_args.kwargs
        assert call_kw["subscription_data"] == {"trial_period_days": 7}

    @patch("src.services.stripe_service.stripe")
    def test_payment_mode_ignores_trial(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.checkout.Session.create.return_value = MagicMock(
            url="https://checkout.stripe.com/c/cs_3", id="cs_3"
        )
        m_stripe.error = stripe_mod.error

        result = svc.create_checkout_session(
            "cus_1",
            "price_1",
            "https://app.com/ok",
            "https://app.com/no",
            mode="payment",
            trial_days=7,
        )
        assert result.success is True
        call_kw = m_stripe.checkout.Session.create.call_args.kwargs
        assert "subscription_data" not in call_kw
        assert call_kw["mode"] == "payment"

    @patch("src.services.stripe_service.stripe")
    def test_error(self, m_stripe):
        svc = _make_enabled_service()
        m_stripe.checkout.Session.create.side_effect = _stripe_error("checkout err")
        m_stripe.error = stripe_mod.error

        result = svc.create_checkout_session(
            "cus_bad", "price_1", "https://x.com/ok", "https://x.com/no"
        )
        assert result.success is False

    def test_disabled(self):
        svc = _make_disabled_service()
        result = svc.create_checkout_session(
            "cus_1", "price_1", "https://x.com/ok", "https://x.com/no"
        )
        assert result.success is False


# ── get_stripe_service singleton ─────────────────────────────────────────


class TestGetStripeServiceSingleton:
    @patch("src.services.stripe_service._stripe_service", None)
    @patch("src.services.stripe_service.get_settings")
    def test_creates_singleton(self, m_settings):
        m_settings.return_value = MagicMock(stripe_api_key="", stripe_webhook_secret="")
        svc = get_stripe_service()
        assert svc is not None
        # Second call returns same instance
        svc2 = get_stripe_service()
        assert svc2 is svc
