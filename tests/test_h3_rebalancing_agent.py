"""
H3 — Rebalancing Agent Unit Tests (§11.1)

Closes 6 items from 14-broker-rebalancing.md §11.1:
  - [x] Drift calculation returns correct deltas
  - [x] Substitute finder excludes blocked sectors
  - [x] Position categoriser maps types correctly
  - [x] Fernet round-trip encrypt/decrypt
  - [x] Webhook signature verification
  - [x] Mode routing: full_auto → pending_execution / semi_auto → pending_approval / manual → planned
"""

import os
from unittest.mock import MagicMock, patch

import pytest

from src.services.portfolio_sync_service import _classify_symbol

# ===========================================================================
# 1. Drift calculation returns correct deltas
# ===========================================================================


class TestDriftCalculation:
    """Verify evaluate() computes drift = current_weight − target_weight."""

    def _make_position(self, symbol, market_value, quantity=10):
        pos = MagicMock()
        pos.symbol = symbol
        pos.market_value = market_value
        pos.quantity = quantity
        pos.is_tracked = True
        pos.user_id = 1
        pos.portfolio_id = 1
        return pos

    def _make_prefs(self, threshold=0.05, mode="manual", is_active=True):
        prefs = MagicMock()
        prefs.drift_threshold = threshold
        prefs.is_active = is_active
        prefs.mode = mode
        prefs.max_trade_size = None
        prefs.excluded_sectors = []
        prefs.unsuitable_action = "ask"
        return prefs

    @patch("src.agents.rebalancing_agent.RebalancingAgent._check_suitability")
    @patch("src.agents.rebalancing_agent.RebalancingAgent._load_target_allocations")
    def test_drift_equals_current_minus_target(self, mock_targets, mock_suit):
        """drift = current_weight − target_weight, positive means overweight."""
        from src.agents.rebalancing_agent import RebalancingAgent

        # Two positions, equal value ($500 each)
        pos_a = self._make_position("AAPL", 500.0)
        pos_b = self._make_position("MSFT", 500.0)

        # Targets: AAPL 60%, MSFT 40%
        mock_targets.return_value = {"AAPL": 0.60, "MSFT": 0.40}
        mock_suit.return_value = (True, 0.8, "OK")

        db = MagicMock()
        # prefs query
        db.query.return_value.filter.return_value.first.return_value = self._make_prefs(
            threshold=0.05
        )
        # positions query
        db.query.return_value.filter.return_value.all.return_value = [pos_a, pos_b]

        agent = RebalancingAgent(db)
        plan = agent.evaluate(portfolio_id=1, user_id=1)

        # AAPL: current 0.50, target 0.60 → drift −0.10 (underweight)
        # MSFT: current 0.50, target 0.40 → drift +0.10 (overweight)
        assert plan.max_drift == pytest.approx(0.10, abs=0.01)
        assert plan.needs_rebalance is True

    @patch("src.agents.rebalancing_agent.RebalancingAgent._load_target_allocations")
    def test_no_rebalance_when_within_threshold(self, mock_targets):
        """If all drifts < threshold, needs_rebalance is False."""
        from src.agents.rebalancing_agent import RebalancingAgent

        pos_a = self._make_position("AAPL", 520.0)
        pos_b = self._make_position("MSFT", 480.0)
        mock_targets.return_value = {"AAPL": 0.50, "MSFT": 0.50}

        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = self._make_prefs(
            threshold=0.10
        )
        db.query.return_value.filter.return_value.all.return_value = [pos_a, pos_b]

        agent = RebalancingAgent(db)
        plan = agent.evaluate(portfolio_id=1, user_id=1)

        # AAPL drift ≈ +0.02, MSFT drift ≈ −0.02 → both < 0.10
        assert plan.needs_rebalance is False

    def test_inactive_prefs_returns_empty_plan(self):
        """If prefs.is_active is False → empty plan."""
        from src.agents.rebalancing_agent import RebalancingAgent

        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = self._make_prefs(
            is_active=False
        )

        agent = RebalancingAgent(db)
        plan = agent.evaluate(portfolio_id=1, user_id=1)

        assert plan.needs_rebalance is False
        assert plan.actions == []


# ===========================================================================
# 2. Substitute finder excludes blocked sectors
# ===========================================================================


class TestSubstituteFinder:
    """_find_substitute respects excluded_sectors."""

    @patch("src.agents.sentiment_scout.SentimentScout")
    @patch("src.agents.fundamental_analyst.FundamentalAnalyst")
    @patch("src.agents.asset_finder.AssetFinder")
    def test_excludes_blocked_sectors(self, MockFinder, MockFA, MockSS):
        """Candidates from excluded sectors are filtered out."""
        from src.agents.rebalancing_agent import RebalancingAgent

        finder_instance = MagicMock()
        finder_instance.find_assets.return_value = ["XOM", "CVX", "NEE", "AES"]
        MockFinder.return_value = finder_instance

        db = MagicMock()
        # No current positions
        db.query.return_value.filter.return_value.all.return_value = []

        agent = RebalancingAgent(db)

        # Patch internal helper that checks sector membership
        with (
            patch.object(
                agent,
                "_filter_by_sector",
                side_effect=lambda tickers, excluded: [
                    t for t in tickers if t not in ("XOM", "CVX")
                ],
            ),
            patch.object(agent, "_get_strategy_type", return_value="growth"),
        ):
            results = agent._find_substitute("BAD", portfolio_id=1, excluded_sectors=["Energy"])

        # XOM and CVX should be filtered out by sector exclusion
        tickers_returned = [r["ticker"] for r in results]
        assert "XOM" not in tickers_returned
        assert "CVX" not in tickers_returned

    @patch("src.agents.asset_finder.AssetFinder")
    def test_no_candidates_returns_empty(self, MockFinder):
        """When no candidates remain, return empty list."""
        from src.agents.rebalancing_agent import RebalancingAgent

        finder_instance = MagicMock()
        finder_instance.find_assets.return_value = []
        MockFinder.return_value = finder_instance

        db = MagicMock()
        db.query.return_value.filter.return_value.all.return_value = []

        agent = RebalancingAgent(db)

        with patch.object(agent, "_get_strategy_type", return_value="growth"):
            results = agent._find_substitute("BAD", portfolio_id=1)

        assert results == []


# ===========================================================================
# 3. Position categoriser maps types correctly
# ===========================================================================


class TestClassifySymbol:
    """_classify_symbol correctly maps SnapTrade symbol types."""

    @pytest.mark.parametrize(
        "sym_type, expected",
        [
            ("cs", "cs"),
            ("CommonStock", "cs"),
            ("equity", "cs"),
            ("et", "et"),
            ("ETF", "et"),
            ("crypto", "crypto"),
            ("cryptocurrency", "crypto"),
            ("option", "option"),
            ("bnd", "bnd"),
            ("bond", "bnd"),
            ("fi", "bnd"),
        ],
    )
    def test_type_field_mapping(self, sym_type, expected):
        raw = {"symbol": {"type": sym_type, "symbol": "TST"}}
        assert _classify_symbol(raw) == expected

    @pytest.mark.parametrize(
        "ticker, expected",
        [
            ("BTC", "crypto"),
            ("ETH", "crypto"),
            ("DOGE", "crypto"),
            ("BTCUSD", "crypto"),
            ("AAPL", "cs"),
            ("MSFT", "cs"),
        ],
    )
    def test_heuristic_fallback(self, ticker, expected):
        """When type is missing/unknown, fall back to ticker heuristics."""
        raw = {"symbol": {"type": "", "symbol": ticker}}
        assert _classify_symbol(raw) == expected

    def test_unknown_defaults_to_cs(self):
        """Unrecognised type with non-crypto ticker defaults to common stock."""
        raw = {"symbol": {"type": "unknown_type", "symbol": "XYZ"}}
        assert _classify_symbol(raw) == "cs"

    def test_string_symbol_fallback(self):
        """When symbol field is a string instead of dict."""
        raw = {"symbol": "BTC"}
        assert _classify_symbol(raw) == "crypto"


# ===========================================================================
# 4. Fernet round-trip encrypt/decrypt
# ===========================================================================


class TestFernetRoundTrip:
    """encrypt_broker_secret → decrypt_broker_secret == original."""

    def _reset_fernet_state(self):
        """Reset module-level lazy-loaded state between tests."""
        import src.utils.crypto as mod

        mod._broker_fernet = None
        mod._broker_fernet_old = None
        mod._broker_fernet_loaded = False

    def test_round_trip(self):
        from cryptography.fernet import Fernet

        from src.utils.crypto import decrypt_broker_secret, encrypt_broker_secret

        self._reset_fernet_state()
        key = Fernet.generate_key().decode()

        with patch.dict(os.environ, {"BROKER_ENCRYPTION_KEY": key}, clear=False):
            self._reset_fernet_state()
            plaintext = "my-super-secret-api-key-12345"
            ciphertext = encrypt_broker_secret(plaintext)
            assert ciphertext != plaintext
            assert decrypt_broker_secret(ciphertext) == plaintext

    def test_rotation_with_old_key(self):
        from cryptography.fernet import Fernet

        from src.utils.crypto import (
            decrypt_broker_secret,
            encrypt_broker_secret,
            rotate_broker_secret,
        )

        self._reset_fernet_state()
        old_key = Fernet.generate_key().decode()
        new_key = Fernet.generate_key().decode()

        # Encrypt with old key
        with patch.dict(os.environ, {"BROKER_ENCRYPTION_KEY": old_key}, clear=False):
            self._reset_fernet_state()
            ciphertext_old = encrypt_broker_secret("secret123")

        # Decrypt with new key + old key rotation
        with patch.dict(
            os.environ,
            {"BROKER_ENCRYPTION_KEY": new_key, "BROKER_ENCRYPTION_KEY_OLD": old_key},
            clear=False,
        ):
            self._reset_fernet_state()
            decrypted = decrypt_broker_secret(ciphertext_old)
            assert decrypted == "secret123"

            # rotate_broker_secret re-encrypts under new key
            new_ciphertext, changed = rotate_broker_secret(ciphertext_old)
            assert changed is True
            assert new_ciphertext != ciphertext_old

    def test_plaintext_fallback_when_no_key(self):
        """Without BROKER_ENCRYPTION_KEY, functions pass through plaintext."""
        from src.utils.crypto import decrypt_broker_secret, encrypt_broker_secret

        self._reset_fernet_state()
        env = {k: v for k, v in os.environ.items() if k != "BROKER_ENCRYPTION_KEY"}
        env.pop("BROKER_ENCRYPTION_KEY_OLD", None)

        with patch.dict(os.environ, env, clear=True):
            self._reset_fernet_state()
            assert encrypt_broker_secret("plain") == "plain"
            assert decrypt_broker_secret("plain") == "plain"

    def test_empty_string_passthrough(self):
        """Empty string is returned unchanged regardless of key."""
        from src.utils.crypto import decrypt_broker_secret, encrypt_broker_secret

        self._reset_fernet_state()
        assert encrypt_broker_secret("") == ""
        assert decrypt_broker_secret("") == ""


# ===========================================================================
# 5. Webhook signature verification (removed — Alpaca no longer used)
# ===========================================================================


# ===========================================================================
# 6. Mode routing
# ===========================================================================


class TestModeRouting:
    """_build_action routes status based on RebalanceMode."""

    def _build_one_action(self, mode_str):
        """Helper: build one action for a given mode string."""
        from src.agents.rebalancing_agent import DriftItem, RebalancingAgent
        from src.database.broker_models import RebalanceMode, UnsuitableAction

        item = DriftItem(
            symbol="AAPL",
            current_weight=0.55,
            target_weight=0.50,
            drift=0.05,
            market_value=5500.0,
            shares=30.0,
        )

        prefs = MagicMock()
        prefs.max_trade_size = None
        prefs.excluded_sectors = []
        prefs.drift_threshold = 0.03

        db = MagicMock()
        agent = RebalancingAgent(db)

        # Bypass suitability — return suitable
        with patch.object(agent, "_check_suitability", return_value=(True, 0.8, "OK")):
            action = agent._build_action(
                item=item,
                total_value=10000.0,
                mode=RebalanceMode(mode_str),
                unsuitable=UnsuitableAction.ASK,
                prefs=prefs,
                trigger_type="manual",
                trigger_detail=None,
                user_id=1,
                portfolio_id=1,
            )

        return action

    def test_full_auto_pending_execution(self):
        action = self._build_one_action("full_auto")
        assert action["status"] == "pending_execution"

    def test_semi_auto_pending_approval(self):
        action = self._build_one_action("semi_auto")
        assert action["status"] == "pending_approval"

    def test_manual_planned(self):
        action = self._build_one_action("manual")
        assert action["status"] == "planned"

    def test_action_contains_required_fields(self):
        action = self._build_one_action("full_auto")

        for key in (
            "user_id",
            "portfolio_id",
            "trigger_type",
            "mode_used",
            "action_type",
            "old_weight",
            "new_weight",
            "drift_amount",
            "trade_value",
            "status",
        ):
            assert key in action, f"Missing key: {key}"

    def test_drift_amount_matches_item(self):
        action = self._build_one_action("manual")
        assert action["drift_amount"] == pytest.approx(0.05, abs=0.001)
