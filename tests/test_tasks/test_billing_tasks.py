"""Tests for src/tasks/billing_tasks.py — monthly credit top-up.

Covers: MONTHLY_TIER_CREDITS, _process_top_up, _grant_credits_to_user.
"""

from unittest.mock import MagicMock, patch

from src.tasks.billing_tasks import (
    MONTHLY_TIER_CREDITS,
    _grant_credits_to_user,
    _process_top_up,
)

# ============================================================================
# Constants
# ============================================================================


class TestMonthlyTierCredits:
    def test_starter_credits(self):
        assert MONTHLY_TIER_CREDITS["starter"] == 500.0

    def test_professional_credits(self):
        assert MONTHLY_TIER_CREDITS["professional"] == 2000.0

    def test_free_not_in_credits(self):
        assert "free" not in MONTHLY_TIER_CREDITS

    def test_all_values_positive(self):
        for tier, credits in MONTHLY_TIER_CREDITS.items():
            assert credits > 0, f"{tier} should have positive credits"


# ============================================================================
# _grant_credits_to_user
# ============================================================================


class TestGrantCreditsToUser:
    def _make_mocks(self, existing_balance=100.0):
        db = MagicMock()
        user = MagicMock()
        user.id = 42
        ComputeCredit = MagicMock()
        CreditTransaction = MagicMock()

        credit_obj = MagicMock()
        credit_obj.balance = existing_balance
        credit_obj.lifetime_bonus = 50.0
        credit_obj.credit_id = 99

        db.query.return_value.filter.return_value.with_for_update.return_value.first.return_value = credit_obj

        return db, user, ComputeCredit, CreditTransaction, credit_obj

    def test_adds_grant_to_existing_balance(self):
        db, user, CC, CT, credit_obj = self._make_mocks(existing_balance=100.0)
        _grant_credits_to_user(
            db, user, grant=500.0, tier_name="starter", ComputeCredit=CC, CreditTransaction=CT
        )
        assert credit_obj.balance == 600.0

    def test_updates_lifetime_bonus(self):
        db, user, CC, CT, credit_obj = self._make_mocks(existing_balance=0.0)
        credit_obj.lifetime_bonus = 100.0
        _grant_credits_to_user(
            db, user, grant=500.0, tier_name="starter", ComputeCredit=CC, CreditTransaction=CT
        )
        assert credit_obj.lifetime_bonus == 600.0

    def test_creates_transaction(self):
        db, user, CC, CT, credit_obj = self._make_mocks(existing_balance=0.0)
        _grant_credits_to_user(
            db, user, grant=500.0, tier_name="starter", ComputeCredit=CC, CreditTransaction=CT
        )
        CT.assert_called_once()
        call_kwargs = CT.call_args[1]
        assert call_kwargs["transaction_type"] == "bonus"
        assert call_kwargs["amount"] == 500.0
        assert call_kwargs["balance_before"] == 0.0
        assert call_kwargs["balance_after"] == 500.0

    def test_commits_to_db(self):
        db, user, CC, CT, credit_obj = self._make_mocks()
        _grant_credits_to_user(
            db, user, grant=500.0, tier_name="starter", ComputeCredit=CC, CreditTransaction=CT
        )
        db.commit.assert_called_once()

    def test_creates_credit_if_none_exists(self):
        db = MagicMock()
        user = MagicMock()
        user.id = 42
        CC = MagicMock()
        CT = MagicMock()

        # No existing credit record
        db.query.return_value.filter.return_value.with_for_update.return_value.first.return_value = None

        # The function will create a new ComputeCredit
        new_credit = MagicMock()
        new_credit.balance = 0.0
        new_credit.lifetime_bonus = 0.0
        new_credit.credit_id = 1
        CC.return_value = new_credit

        _grant_credits_to_user(
            db, user, grant=500.0, tier_name="starter", ComputeCredit=CC, CreditTransaction=CT
        )
        db.add.assert_called()
        db.flush.assert_called()

    def test_handles_none_balance(self):
        db, user, CC, CT, credit_obj = self._make_mocks()
        credit_obj.balance = None
        _grant_credits_to_user(
            db, user, grant=500.0, tier_name="starter", ComputeCredit=CC, CreditTransaction=CT
        )
        assert credit_obj.balance == 500.0


# ============================================================================
# _process_top_up
# ============================================================================


class TestProcessTopUp:
    """Tests for _process_top_up which queries active subscriptions and grants credits.

    We patch ``sqlalchemy.orm.joinedload`` because the function uses a deferred
    ``from sqlalchemy.orm import joinedload`` and calling it with MagicMock
    relationship descriptors triggers an ``ArgumentError``.
    """

    def _make_sub(self, tier_name="starter", has_tier=True, has_user=True):
        sub = MagicMock()
        if has_tier:
            sub.tier.name = tier_name
        else:
            sub.tier = None
        if has_user:
            sub.user.id = 1
        else:
            sub.user = None
        return sub

    def _setup_db(self, db, subs):
        """Wire up the mock query chain for _process_top_up."""
        (db.query.return_value.options.return_value.filter.return_value.all.return_value) = subs

    @patch("sqlalchemy.orm.joinedload", return_value=MagicMock())
    @patch("src.tasks.billing_tasks._grant_credits_to_user")
    def test_processes_starter_subscription(self, mock_grant, _jl):
        db = MagicMock()
        self._setup_db(db, [self._make_sub("Starter")])

        users_ref, credits_ref, errors = [0], [0.0], []
        _process_top_up(
            db=db,
            User=MagicMock,
            Subscription=MagicMock(),
            SubscriptionTier=MagicMock(),
            ComputeCredit=MagicMock,
            CreditTransaction=MagicMock,
            users_topped_up_ref=users_ref,
            total_credits_ref=credits_ref,
            errors=errors,
        )
        assert users_ref[0] == 1
        assert credits_ref[0] == 500.0

    @patch("sqlalchemy.orm.joinedload", return_value=MagicMock())
    @patch("src.tasks.billing_tasks._grant_credits_to_user")
    def test_skips_sub_without_tier(self, mock_grant, _jl):
        db = MagicMock()
        self._setup_db(db, [self._make_sub(has_tier=False)])

        users_ref, credits_ref, errors = [0], [0.0], []
        _process_top_up(
            db=db,
            User=MagicMock,
            Subscription=MagicMock(),
            SubscriptionTier=MagicMock(),
            ComputeCredit=MagicMock,
            CreditTransaction=MagicMock,
            users_topped_up_ref=users_ref,
            total_credits_ref=credits_ref,
            errors=errors,
        )
        mock_grant.assert_not_called()

    @patch("sqlalchemy.orm.joinedload", return_value=MagicMock())
    @patch("src.tasks.billing_tasks._grant_credits_to_user")
    def test_skips_sub_without_user(self, mock_grant, _jl):
        db = MagicMock()
        self._setup_db(db, [self._make_sub(has_user=False)])

        users_ref, credits_ref, errors = [0], [0.0], []
        _process_top_up(
            db=db,
            User=MagicMock,
            Subscription=MagicMock(),
            SubscriptionTier=MagicMock(),
            ComputeCredit=MagicMock,
            CreditTransaction=MagicMock,
            users_topped_up_ref=users_ref,
            total_credits_ref=credits_ref,
            errors=errors,
        )
        mock_grant.assert_not_called()

    @patch("sqlalchemy.orm.joinedload", return_value=MagicMock())
    @patch("src.tasks.billing_tasks._grant_credits_to_user")
    def test_skips_free_tier(self, mock_grant, _jl):
        db = MagicMock()
        self._setup_db(db, [self._make_sub("free")])

        users_ref, credits_ref, errors = [0], [0.0], []
        _process_top_up(
            db=db,
            User=MagicMock,
            Subscription=MagicMock(),
            SubscriptionTier=MagicMock(),
            ComputeCredit=MagicMock,
            CreditTransaction=MagicMock,
            users_topped_up_ref=users_ref,
            total_credits_ref=credits_ref,
            errors=errors,
        )
        mock_grant.assert_not_called()

    @patch("sqlalchemy.orm.joinedload", return_value=MagicMock())
    @patch("src.tasks.billing_tasks._grant_credits_to_user", side_effect=RuntimeError("fail"))
    def test_records_error_on_grant_failure(self, mock_grant, _jl):
        db = MagicMock()
        self._setup_db(db, [self._make_sub("Starter")])

        users_ref, credits_ref, errors = [0], [0.0], []
        _process_top_up(
            db=db,
            User=MagicMock,
            Subscription=MagicMock(),
            SubscriptionTier=MagicMock(),
            ComputeCredit=MagicMock,
            CreditTransaction=MagicMock,
            users_topped_up_ref=users_ref,
            total_credits_ref=credits_ref,
            errors=errors,
        )
        assert len(errors) == 1
        assert "fail" in errors[0]
        db.rollback.assert_called_once()

    @patch("sqlalchemy.orm.joinedload", return_value=MagicMock())
    @patch("src.tasks.billing_tasks._grant_credits_to_user")
    def test_processes_professional_tier(self, mock_grant, _jl):
        db = MagicMock()
        self._setup_db(db, [self._make_sub("Professional")])

        users_ref, credits_ref, errors = [0], [0.0], []
        _process_top_up(
            db=db,
            User=MagicMock,
            Subscription=MagicMock(),
            SubscriptionTier=MagicMock(),
            ComputeCredit=MagicMock,
            CreditTransaction=MagicMock,
            users_topped_up_ref=users_ref,
            total_credits_ref=credits_ref,
            errors=errors,
        )
        assert credits_ref[0] == 2000.0

    @patch("sqlalchemy.orm.joinedload", return_value=MagicMock())
    @patch("src.tasks.billing_tasks._grant_credits_to_user")
    def test_processes_multiple_subs(self, mock_grant, _jl):
        db = MagicMock()
        self._setup_db(db, [self._make_sub("Starter"), self._make_sub("Professional")])

        users_ref, credits_ref, errors = [0], [0.0], []
        _process_top_up(
            db=db,
            User=MagicMock,
            Subscription=MagicMock(),
            SubscriptionTier=MagicMock(),
            ComputeCredit=MagicMock,
            CreditTransaction=MagicMock,
            users_topped_up_ref=users_ref,
            total_credits_ref=credits_ref,
            errors=errors,
        )
        assert users_ref[0] == 2
        assert credits_ref[0] == 2500.0
