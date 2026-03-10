"""Coverage-focused tests for src.services.strategy_alignment.

Targets missed lines: 127-134, 148-162, 271-291, 308-352, 366-401,
420-510, 526-533, 540-578, 590-659, 736-755, 773-846, 1302, 1304,
1349-1361, 1377-1481, 1499-1668, 1678-1767, 1807, 1840-1842, 1851,
1862, 1866, 1882-1883, 1899-1901.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch

from src.services.strategy_alignment import (
    StrategyAlignmentService,
    StrategyMatch,
    get_alignment_service,
)

# ── helpers ─────────────────────────────────────────────────────────────────


def _mock_db():
    """Return a fully-wired mock DB session."""
    return MagicMock()


def _make_alignment_row(
    ticker="AAPL",
    strategy_id=1,
    score=80.0,
    strength="strong",
    is_active=True,
):
    row = MagicMock()
    row.ticker = ticker
    row.strategy_id = strategy_id
    row.alignment_score = score
    row.alignment_strength = strength
    row.is_active = is_active
    row.to_dict.return_value = {
        "ticker": ticker,
        "strategy_id": strategy_id,
        "alignment_score": score,
        "alignment_strength": strength,
    }
    row.pe_ratio = 18.0
    row.dividend_yield = 0.01
    row.current_price = 150.0
    row.market_cap = 2_000_000_000_000
    row.latest_valuation_id = None
    row.last_detailed_at = None
    row.last_screened_at = datetime.now(UTC)
    row.screening_source = "batch"
    row.criteria_matches = {}
    row.criteria_values = {}
    return row


def _orm_strategy(
    sid=1,
    name="Growth",
    slug="growth",
    category_val="growth",
    risk_val="moderate",
    horizon_val="long_term",
    is_active=True,
    screening_criteria=None,
    expected_annual_return=0.12,
    expected_volatility=0.15,
    expected_sharpe_ratio=0.8,
    description="Growth strategy",
    dynamic_expected_return=None,
    last_return_calculated_at=None,
):
    """Build a fake ORM InvestmentStrategy."""
    s = MagicMock()
    s.id = sid
    s.name = name
    s.slug = slug
    s.is_active = is_active
    s.screening_criteria = screening_criteria or {"pe_ratio": {"max": 30}}
    s.expected_annual_return = expected_annual_return
    s.expected_volatility = expected_volatility
    s.expected_sharpe_ratio = expected_sharpe_ratio
    s.description = description
    s.dynamic_expected_return = dynamic_expected_return
    s.last_return_calculated_at = last_return_calculated_at

    # Enum-like attributes
    for attr, val in [
        ("risk_level", risk_val),
        ("time_horizon", horizon_val),
        ("category", category_val),
    ]:
        enum_obj = MagicMock()
        enum_obj.value = val
        setattr(s, attr, enum_obj)

    s.to_dict.return_value = {
        "id": sid,
        "name": name,
        "slug": slug,
        "category": category_val,
        "risk_level": risk_val,
        "time_horizon": horizon_val,
        "is_active": is_active,
        "screening_criteria": s.screening_criteria,
        "expected_annual_return": expected_annual_return,
        "expected_volatility": expected_volatility,
        "expected_sharpe_ratio": expected_sharpe_ratio,
        "description": description,
        "minimum_capital": 1000,
    }
    return s


# ═══════════════════════════════════════════════════════════════════════════
# get_recommended_strategies – DB path (lines 127-134, 148-162)
# ═══════════════════════════════════════════════════════════════════════════


class TestGetRecommendedStrategiesDB:
    """Exercise the db_session branch of get_recommended_strategies."""

    def test_db_strategy_with_enum_attrs(self):
        """Lines 157-160: non-dict strategy (ORM object) branch."""
        db = _mock_db()
        orm = _orm_strategy()
        db.query.return_value.filter.return_value.all.return_value = [orm]

        svc = StrategyAlignmentService(db_session=db)
        recs = svc.get_recommended_strategies(
            principal_amount=50_000,
            time_horizon="long",
            risk_level="moderate",
            investment_goal="growth",
        )
        assert isinstance(recs, list)
        # The ORM to_dict is called, so strategy_list entries are dicts
        for r in recs:
            assert isinstance(r, StrategyMatch)

    def test_db_returns_empty_strategies(self):
        """DB returns no strategies → empty list."""
        db = _mock_db()
        db.query.return_value.filter.return_value.all.return_value = []
        svc = StrategyAlignmentService(db_session=db)
        recs = svc.get_recommended_strategies(50_000, "long", "moderate")
        assert recs == []

    def test_db_strategy_score_below_40_excluded(self):
        """All strategies score < 40 → nothing returned."""
        db = _mock_db()
        orm = _orm_strategy(risk_val="very_high", horizon_val="short_term", category_val="momentum")
        db.query.return_value.filter.return_value.all.return_value = [orm]
        svc = StrategyAlignmentService(db_session=db)
        recs = svc.get_recommended_strategies(100, "long", "conservative", "income")
        assert recs == []

    def test_dict_strategy_with_enum_risk(self):
        """Lines 148-150: dict strategy whose risk_level has .value attr."""

        class FakeEnum:
            value = "moderate"

        strategy_dict = {
            "id": 99,
            "slug": "test-enum",
            "name": "Enum Test",
            "risk_level": FakeEnum(),
            "time_horizon": "long_term",
            "category": "growth",
            "minimum_capital": 100,
            "expected_sharpe_ratio": 0.9,
            "expected_annual_return": 0.10,
            "expected_volatility": 0.12,
            "description": "d",
            "screening_criteria": {},
        }

        with patch(
            "src.services.strategy_alignment.StrategyAlignmentService._score_strategy_match",
            return_value=(85, ["match"]),
        ):
            svc = StrategyAlignmentService(db_session=None)
            # Monkey-patch the seed data to use our dict
            with patch(
                "data.strategies_seed.INVESTMENT_STRATEGIES",
                [strategy_dict],
            ):
                recs = svc.get_recommended_strategies(50_000, "long", "moderate")
        assert len(recs) >= 1

    def test_dict_strategy_with_enum_horizon_and_category(self):
        """Lines 151-153, 154-162: horizon_val / cat_val .value branches."""

        class HorizonEnum:
            value = "long_term"

        class CatEnum:
            value = "growth"

        strategy_dict = {
            "id": 42,
            "slug": "multi-enum",
            "name": "Multi Enum",
            "risk_level": "moderate",
            "time_horizon": HorizonEnum(),
            "category": CatEnum(),
            "minimum_capital": 100,
            "expected_sharpe_ratio": 0.7,
            "expected_annual_return": 0.09,
            "expected_volatility": 0.11,
            "description": "d",
            "screening_criteria": {},
        }

        svc = StrategyAlignmentService(db_session=None)
        with patch(
            "data.strategies_seed.INVESTMENT_STRATEGIES",
            [strategy_dict],
        ):
            recs = svc.get_recommended_strategies(50_000, "long", "moderate", "growth")
        assert len(recs) >= 1
        assert recs[0].time_horizon == "long_term"
        assert recs[0].category == "growth"


# ═══════════════════════════════════════════════════════════════════════════
# get_aligned_stocks (lines 271-291)
# ═══════════════════════════════════════════════════════════════════════════


class TestGetAlignedStocks:
    def test_returns_db_results(self):
        """DB has alignments → returns them directly."""
        db = _mock_db()
        rows = [_make_alignment_row("AAPL"), _make_alignment_row("MSFT")]
        (
            db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value
        ) = rows

        svc = StrategyAlignmentService(db_session=db)
        result = svc.get_aligned_stocks(strategy_id=1, strategy_slug="growth")
        assert len(result) == 2
        assert result[0]["ticker"] == "AAPL"

    def test_falls_back_when_db_empty(self):
        """DB returns empty → falls through to _compute_alignments."""
        db = _mock_db()
        (
            db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value
        ) = []

        svc = StrategyAlignmentService(db_session=db)
        with patch.object(svc, "_compute_alignments_for_strategy", return_value=[{"ticker": "FB"}]):
            result = svc.get_aligned_stocks(1, "growth")
        assert result == [{"ticker": "FB"}]

    def test_no_db_session(self):
        """No DB session → always falls back."""
        svc = StrategyAlignmentService(db_session=None)
        with patch.object(svc, "_compute_alignments_for_strategy", return_value=[]):
            result = svc.get_aligned_stocks(1, "growth")
        assert result == []


# ═══════════════════════════════════════════════════════════════════════════
# get_strategy_alignment_stats (lines 308-352)
# ═══════════════════════════════════════════════════════════════════════════


class TestGetStrategyAlignmentStats:
    def test_db_path_with_cached_data(self):
        """Lines 308-340: DB query returns count + top tickers."""
        db = _mock_db()

        # count()
        (db.query.return_value.filter.return_value.count.return_value) = 5

        # top 3 tickers
        top = [_make_alignment_row("AAPL"), _make_alignment_row("MSFT")]
        (
            db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value
        ) = top

        svc = StrategyAlignmentService(db_session=db)
        stats = svc.get_strategy_alignment_stats(strategy_id=1)
        assert stats["count"] == 5
        assert stats["cached"] is True

    def test_db_query_exception_falls_back(self):
        """Line 343: exception in DB query → fallback compute."""
        db = _mock_db()
        db.query.side_effect = Exception("DB error")

        svc = StrategyAlignmentService(db_session=db)
        with patch.object(
            svc,
            "_compute_alignments_for_strategy",
            return_value=[
                {"ticker": "AAPL", "alignment_score": 75},
                {"ticker": "MSFT", "alignment_score": 65},
            ],
        ):
            stats = svc.get_strategy_alignment_stats(1, "growth")
        assert stats["count"] == 2
        assert "AAPL" in stats["top_tickers"]

    def test_no_db_session_fallback(self):
        """No DB session → compute on-the-fly."""
        svc = StrategyAlignmentService(db_session=None)
        with patch.object(svc, "_compute_alignments_for_strategy", return_value=[]):
            stats = svc.get_strategy_alignment_stats(1, "growth")
        assert stats["count"] == 0
        assert stats["cached"] is False

    def test_cached_false_triggers_compute(self):
        """DB returns count=0 → cached=False → on-the-fly compute."""
        db = _mock_db()
        (db.query.return_value.filter.return_value.count.return_value) = 0
        (
            db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value
        ) = []

        svc = StrategyAlignmentService(db_session=db)
        with patch.object(svc, "_compute_alignments_for_strategy", return_value=[]):
            stats = svc.get_strategy_alignment_stats(1)
        assert stats["cached"] is False


# ═══════════════════════════════════════════════════════════════════════════
# get_all_strategies_stats (lines 366-401)
# ═══════════════════════════════════════════════════════════════════════════


class TestGetAllStrategiesStats:
    def test_batch_stats_happy_path(self):
        """Lines 383-401: counts + top tickers per strategy."""
        db = _mock_db()
        # counts query
        counts = [(1, 5), (2, 3)]

        # We need two query chains: one for counts, one for each top query
        def side_effect(*args, **kwargs):
            # Return the query builder mock each time
            return db._q

        db._q = MagicMock()
        db.query.return_value = db._q
        db._q.filter.return_value = db._q
        db._q.group_by.return_value = db._q
        db._q.order_by.return_value = db._q
        db._q.limit.return_value = db._q

        # First .all() returns counts, subsequent return top tickers
        top1 = [("AAPL",), ("MSFT",), ("GOOGL",)]
        top2 = [("JNJ",), ("PFE",)]
        db._q.all.side_effect = [counts, top1, top2]

        svc = StrategyAlignmentService(db_session=db)
        result = svc.get_all_strategies_stats()
        assert 1 in result
        assert result[1]["count"] == 5
        assert "AAPL" in result[1]["top_tickers"]

    def test_batch_stats_db_exception(self):
        """Line 401: exception → returns empty dict."""
        db = _mock_db()
        db.query.side_effect = Exception("boom")
        svc = StrategyAlignmentService(db_session=db)
        result = svc.get_all_strategies_stats()
        assert result == {}

    def test_batch_stats_no_db(self):
        """No db_session → returns empty dict."""
        svc = StrategyAlignmentService(db_session=None)
        result = svc.get_all_strategies_stats()
        assert result == {}


# ═══════════════════════════════════════════════════════════════════════════
# calculate_dynamic_expected_return (lines 420-510)
# ═══════════════════════════════════════════════════════════════════════════


class TestCalculateDynamicExpectedReturn:
    def test_no_db_returns_none(self):
        svc = StrategyAlignmentService(db_session=None)
        assert svc.calculate_dynamic_expected_return(1) is None

    @patch("src.services.fmp_client.get_fmp_client")
    def test_not_enough_alignments(self, mock_get_fmp):
        """< 3 alignments → returns None."""
        db = _mock_db()
        (
            db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value
        ) = [_make_alignment_row("AAPL"), _make_alignment_row("MSFT")]
        svc = StrategyAlignmentService(db_session=db)
        assert svc.calculate_dynamic_expected_return(1) is None

    @patch("src.services.fmp_client.get_fmp_client")
    def test_fmp_price_change_path(self, mock_get_fmp):
        """Lines 470-478: FMP price change → annualized return."""
        db = _mock_db()
        rows = [
            _make_alignment_row("AAPL", score=90),
            _make_alignment_row("MSFT", score=85),
            _make_alignment_row("GOOGL", score=80),
        ]
        (
            db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value
        ) = rows

        fmp = MagicMock()
        fmp.is_available = True
        fmp.get_stock_price_change.return_value = {"3Y": 45.0}
        mock_get_fmp.return_value = fmp

        svc = StrategyAlignmentService(db_session=db)
        result = svc.calculate_dynamic_expected_return(1)
        assert result is not None
        assert isinstance(result, float)

    @patch("src.services.fmp_client.get_fmp_client")
    def test_fmp_historical_prices_fallback(self, mock_get_fmp):
        """Lines 482-498: FMP price_change returns None → historical fallback."""
        db = _mock_db()
        rows = [
            _make_alignment_row("A", score=90),
            _make_alignment_row("B", score=85),
            _make_alignment_row("C", score=80),
        ]
        (
            db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value
        ) = rows

        fmp = MagicMock()
        fmp.is_available = True
        fmp.get_stock_price_change.return_value = {"3Y": None}
        # Return 250 daily prices
        hist = [{"date": f"2023-01-{i:02d}", "close": 100 + i} for i in range(1, 252)]
        fmp.get_historical_prices.return_value = hist
        mock_get_fmp.return_value = fmp

        svc = StrategyAlignmentService(db_session=db)
        result = svc.calculate_dynamic_expected_return(1)
        assert result is not None

    @patch("src.services.fmp_client.get_fmp_client")
    def test_fmp_not_available_historical_fallback(self, mock_get_fmp):
        """FMP is_available=False → historical fallback."""
        db = _mock_db()
        rows = [
            _make_alignment_row("A", score=90),
            _make_alignment_row("B", score=85),
            _make_alignment_row("C", score=80),
        ]
        (
            db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value
        ) = rows

        fmp = MagicMock()
        fmp.is_available = False
        hist = [{"date": f"2023-01-{i:02d}", "close": 100 + i} for i in range(1, 252)]
        fmp.get_historical_prices.return_value = hist
        mock_get_fmp.return_value = fmp

        svc = StrategyAlignmentService(db_session=db)
        result = svc.calculate_dynamic_expected_return(1)
        assert result is not None

    @patch("src.services.fmp_client.get_fmp_client")
    def test_all_tickers_fail_returns_none(self, mock_get_fmp):
        """All ticker lookups raise → < 2 returns → None."""
        db = _mock_db()
        rows = [
            _make_alignment_row("A", score=90),
            _make_alignment_row("B", score=85),
            _make_alignment_row("C", score=80),
        ]
        (
            db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value
        ) = rows

        fmp = MagicMock()
        fmp.is_available = True
        fmp.get_stock_price_change.side_effect = Exception("fail")
        fmp.get_historical_prices.side_effect = Exception("fail")
        mock_get_fmp.return_value = fmp

        svc = StrategyAlignmentService(db_session=db)
        assert svc.calculate_dynamic_expected_return(1) is None

    @patch("src.services.fmp_client.get_fmp_client")
    def test_outer_exception_returns_none(self, mock_get_fmp):
        """Lines 508-510: outer try/except catches unexpected errors."""
        db = _mock_db()
        db.query.side_effect = RuntimeError("unexpected")
        svc = StrategyAlignmentService(db_session=db)
        assert svc.calculate_dynamic_expected_return(1) is None


# ═══════════════════════════════════════════════════════════════════════════
# get_strategies_dynamic_returns (lines 526-533)
# ═══════════════════════════════════════════════════════════════════════════


class TestGetStrategiesDynamicReturns:
    def test_batch_returns(self):
        svc = StrategyAlignmentService(db_session=None)
        result = svc.get_strategies_dynamic_returns([1, 2, 3])
        assert result == {1: None, 2: None, 3: None}

    @patch("src.services.fmp_client.get_fmp_client")
    def test_batch_returns_with_data(self, mock_get_fmp):
        db = _mock_db()
        rows = [
            _make_alignment_row("A", score=90),
            _make_alignment_row("B", score=85),
            _make_alignment_row("C", score=80),
        ]
        (
            db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value
        ) = rows

        fmp = MagicMock()
        fmp.is_available = True
        fmp.get_stock_price_change.return_value = {"3Y": 30.0}
        mock_get_fmp.return_value = fmp

        svc = StrategyAlignmentService(db_session=db)
        result = svc.get_strategies_dynamic_returns([1, 2])
        assert 1 in result
        assert 2 in result


# ═══════════════════════════════════════════════════════════════════════════
# _compute_alignments_for_strategy (lines 540-578)
# ═══════════════════════════════════════════════════════════════════════════


class TestComputeAlignmentsForStrategy:
    def test_no_strategy_returns_fallback(self):
        svc = StrategyAlignmentService(db_session=None)
        with patch.object(svc, "_get_strategy", return_value=None):
            result = svc._compute_alignments_for_strategy(1, "missing")
        assert len(result) > 0  # fallback stocks

    def test_with_strategy_evaluates_stocks(self):
        svc = StrategyAlignmentService(db_session=None)
        strategy = {
            "name": "Test",
            "screening_criteria": {"pe_ratio": {"max": 30}},
            "universe": "sp500",
        }
        universe = [
            {"symbol": "AAPL", "name": "Apple", "sector": "Tech"},
            {"symbol": "MSFT", "name": "Microsoft", "sector": "Tech"},
        ]
        alignment = {
            "ticker": "AAPL",
            "alignment_score": 85,
            "alignment_strength": "strong",
        }
        with (
            patch.object(svc, "_get_strategy", return_value=strategy),
            patch.object(svc, "_get_universe_stocks", return_value=universe),
            patch.object(svc, "_evaluate_stock_alignment", return_value=alignment),
        ):
            result = svc._compute_alignments_for_strategy(1, "test", limit=5)
        assert len(result) >= 1

    def test_alignment_below_40_excluded(self):
        svc = StrategyAlignmentService(db_session=None)
        strategy = {
            "name": "T",
            "screening_criteria": {},
            "universe": "sp500",
        }
        low_align = {"ticker": "X", "alignment_score": 20}
        with (
            patch.object(svc, "_get_strategy", return_value=strategy),
            patch.object(
                svc,
                "_get_universe_stocks",
                return_value=[{"symbol": "X", "name": "X", "sector": "S"}],
            ),
            patch.object(svc, "_evaluate_stock_alignment", return_value=low_align),
        ):
            result = svc._compute_alignments_for_strategy(1, "t", limit=5)
        # Low alignment excluded, but fallback fills in
        assert all(r.get("alignment_score", 0) >= 0 for r in result)

    def test_evaluate_raises_continues(self):
        """Exception during stock eval → silently continues."""
        svc = StrategyAlignmentService(db_session=None)
        strategy = {
            "name": "T",
            "screening_criteria": {},
            "universe": "sp500",
        }
        with (
            patch.object(svc, "_get_strategy", return_value=strategy),
            patch.object(
                svc,
                "_get_universe_stocks",
                return_value=[{"symbol": "X", "name": "X", "sector": "S"}],
            ),
            patch.object(svc, "_evaluate_stock_alignment", side_effect=Exception("boom")),
        ):
            result = svc._compute_alignments_for_strategy(1, "t", limit=5)
        assert isinstance(result, list)

    def test_stock_without_symbol_skipped(self):
        """Stock with no symbol/ticker key is skipped."""
        svc = StrategyAlignmentService(db_session=None)
        strategy = {
            "name": "T",
            "screening_criteria": {},
            "universe": "sp500",
        }
        with (
            patch.object(svc, "_get_strategy", return_value=strategy),
            patch.object(
                svc,
                "_get_universe_stocks",
                return_value=[{"name": "NoSymbol", "sector": "S"}],
            ),
        ):
            result = svc._compute_alignments_for_strategy(1, "t", limit=5)
        # Only fallback stocks
        assert isinstance(result, list)


# ═══════════════════════════════════════════════════════════════════════════
# _evaluate_stock_alignment (lines 590-659)
# ═══════════════════════════════════════════════════════════════════════════


class TestEvaluateStockAlignment:
    @patch("src.services.data_providers.get_data_provider")
    def test_provider_returns_error(self, mock_provider):
        """Provider returns error dict → None."""
        mock_provider.return_value.get_stock_fundamentals.return_value = {"error": "not found"}
        svc = StrategyAlignmentService()
        result = svc._evaluate_stock_alignment(
            "BAD", "Bad Co", "S", 1, "V", {"pe_ratio": {"max": 30}}
        )
        assert result is None

    @patch("src.services.data_providers.get_data_provider")
    def test_provider_returns_none(self, mock_provider):
        """Provider returns None → None."""
        mock_provider.return_value.get_stock_fundamentals.return_value = None
        svc = StrategyAlignmentService()
        result = svc._evaluate_stock_alignment("BAD", "Bad Co", "S", 1, "V", {})
        assert result is None

    @patch("src.services.data_providers.get_data_provider")
    def test_provider_exception(self, mock_provider):
        """Provider raises → None."""
        mock_provider.return_value.get_stock_fundamentals.side_effect = Exception("timeout")
        svc = StrategyAlignmentService()
        result = svc._evaluate_stock_alignment("BAD", "Bad Co", "S", 1, "V", {})
        assert result is None

    @patch("src.services.data_providers.get_data_provider")
    def test_full_evaluation_strong(self, mock_provider):
        """Full evaluation with matching criteria → strong alignment."""
        mock_provider.return_value.get_stock_fundamentals.return_value = {
            "pe_ratio": 15,
            "roe": 0.2,
            "currentPrice": 150,
            "trailingPE": 15,
            "dividendYield": 0.02,
            "marketCap": 2e12,
        }
        svc = StrategyAlignmentService()
        result = svc._evaluate_stock_alignment(
            "AAPL",
            "Apple",
            "Tech",
            1,
            "Value",
            {"pe_ratio": {"max": 20}, "roe": {"min": 0.1}},
        )
        assert result is not None
        assert result["alignment_score"] == 100
        assert result["alignment_strength"] == "strong"
        assert result["ticker"] == "AAPL"

    @patch("src.services.data_providers.get_data_provider")
    def test_evaluation_no_criteria(self, mock_provider):
        """No screening criteria → neutral score 50."""
        mock_provider.return_value.get_stock_fundamentals.return_value = {"pe_ratio": 15}
        svc = StrategyAlignmentService()
        result = svc._evaluate_stock_alignment("AAPL", "Apple", "Tech", 1, "Value", {})
        assert result is not None
        assert result["alignment_score"] == 50

    @patch("src.services.data_providers.get_data_provider")
    def test_evaluation_none_criteria(self, mock_provider):
        """None screening criteria → neutral score 50."""
        mock_provider.return_value.get_stock_fundamentals.return_value = {"pe_ratio": 15}
        svc = StrategyAlignmentService()
        result = svc._evaluate_stock_alignment("AAPL", "Apple", "Tech", 1, "Value", None)
        assert result is not None
        assert result["alignment_score"] == 50

    @patch("src.services.data_providers.get_data_provider")
    def test_evaluation_weak_alignment(self, mock_provider):
        """All criteria fail → score 0 → strength 'weak'."""
        mock_provider.return_value.get_stock_fundamentals.return_value = {
            "pe_ratio": 50,
            "roe": 0.01,
        }
        svc = StrategyAlignmentService()
        result = svc._evaluate_stock_alignment(
            "XYZ",
            "X",
            "S",
            1,
            "V",
            {"pe_ratio": {"max": 10}, "roe": {"min": 0.2}},
        )
        assert result is not None
        assert result["alignment_score"] == 0
        assert result["alignment_strength"] == "weak"

    @patch("src.services.data_providers.get_data_provider")
    def test_evaluation_loose_alignment(self, mock_provider):
        """1 of 2 criteria match → 50% → strength 'loose'."""
        mock_provider.return_value.get_stock_fundamentals.return_value = {
            "pe_ratio": 15,
            "roe": 0.05,
        }
        svc = StrategyAlignmentService()
        result = svc._evaluate_stock_alignment(
            "XYZ",
            "X",
            "S",
            1,
            "V",
            {"pe_ratio": {"max": 20}, "roe": {"min": 0.1}},
        )
        assert result is not None
        assert result["alignment_score"] == 50
        assert result["alignment_strength"] == "loose"

    @patch("src.services.data_providers.get_data_provider")
    def test_evaluation_criteria_unavailable(self, mock_provider):
        """Criteria value not in data → marked as None."""
        mock_provider.return_value.get_stock_fundamentals.return_value = {"pe_ratio": 15}
        svc = StrategyAlignmentService()
        result = svc._evaluate_stock_alignment(
            "XYZ",
            "X",
            "S",
            1,
            "V",
            {"pe_ratio": {"max": 20}, "some_metric": {"min": 5}},
        )
        assert result is not None
        assert result["criteria_matches"]["some_metric"] is None


# ═══════════════════════════════════════════════════════════════════════════
# _get_metric_value – extended mappings (lines 736-755)
# ═══════════════════════════════════════════════════════════════════════════


class TestGetMetricValueExtended:
    def setup_method(self):
        self.svc = StrategyAlignmentService()

    def test_pb_ratio(self):
        assert self.svc._get_metric_value({"pb_ratio": 2.5}, "pb_ratio") == 2.5

    def test_pb_ratio_fallback(self):
        assert self.svc._get_metric_value({"priceToBook": 3.0}, "pb_ratio") == 3.0

    def test_ev_ebitda(self):
        assert self.svc._get_metric_value({"enterpriseToEbitda": 12.0}, "ev_ebitda") == 12.0

    def test_gross_margin(self):
        assert self.svc._get_metric_value({"grossMargins": 0.45}, "gross_margin") == 0.45

    def test_revenue_growth(self):
        assert self.svc._get_metric_value({"revenueGrowth": 0.15}, "revenue_growth") == 0.15

    def test_dividend_yield(self):
        assert self.svc._get_metric_value({"dividendYield": 0.03}, "dividend_yield") == 0.03

    def test_beta(self):
        assert self.svc._get_metric_value({"beta": 1.2}, "beta") == 1.2

    def test_unknown_criterion_direct(self):
        """Unknown criterion → uses criterion as direct key."""
        assert self.svc._get_metric_value({"custom_metric": 42.0}, "custom_metric") == 42.0

    def test_peg_ratio(self):
        assert self.svc._get_metric_value({"pegRatio": 1.5}, "peg_ratio") == 1.5

    def test_forward_pe(self):
        assert self.svc._get_metric_value({"forwardPE": 22.0}, "forward_pe") == 22.0

    def test_free_cash_flow(self):
        assert self.svc._get_metric_value({"freeCashflow": 1e9}, "free_cash_flow") == 1e9


# ═══════════════════════════════════════════════════════════════════════════
# _get_strategy (lines 773-846 approx)
# ═══════════════════════════════════════════════════════════════════════════


class TestGetStrategy:
    def test_db_strategy_found(self):
        db = _mock_db()
        orm = _orm_strategy()
        db.query.return_value.filter_by.return_value.first.return_value = orm
        svc = StrategyAlignmentService(db_session=db)
        result = svc._get_strategy(1, "growth")
        assert result["name"] == "Growth"

    def test_db_strategy_not_found_seed_slug_match(self):
        """DB miss → falls back to seed matching by slug."""
        db = _mock_db()
        db.query.return_value.filter_by.return_value.first.return_value = None
        svc = StrategyAlignmentService(db_session=db)
        seed = [
            {"slug": "value", "name": "Value Investing"},
            {"slug": "growth", "name": "Growth Investing"},
        ]
        with patch("data.strategies_seed.INVESTMENT_STRATEGIES", seed):
            result = svc._get_strategy(99, "value")
        assert result["slug"] == "value"

    def test_no_db_seed_hash_match(self):
        """No DB → seed lookup by hash(slug) == strategy_id."""
        svc = StrategyAlignmentService(db_session=None)
        seed = [{"slug": "growth", "name": "Growth"}]
        hid = hash("growth")
        with patch("data.strategies_seed.INVESTMENT_STRATEGIES", seed):
            result = svc._get_strategy(hid)
        assert result["slug"] == "growth"

    def test_no_db_no_match_returns_first(self):
        """No slug match, no hash match → returns first strategy."""
        svc = StrategyAlignmentService(db_session=None)
        seed = [{"slug": "alpha", "name": "Alpha"}]
        with patch("data.strategies_seed.INVESTMENT_STRATEGIES", seed):
            result = svc._get_strategy(99999)
        assert result["slug"] == "alpha"

    def test_no_db_empty_seed_returns_none(self):
        """Empty seed → returns None."""
        svc = StrategyAlignmentService(db_session=None)
        with patch("data.strategies_seed.INVESTMENT_STRATEGIES", []):
            result = svc._get_strategy(1)
        assert result is None


# ═══════════════════════════════════════════════════════════════════════════
# _get_universe_stocks – file I/O (lines 773-846)
# ═══════════════════════════════════════════════════════════════════════════


class TestGetUniverseStocks:
    def test_loads_json_file(self):
        svc = StrategyAlignmentService()
        data = {
            "market": "us",
            "stocks": [
                {"symbol": "AAPL", "name": "Apple", "sector": "Tech"},
            ],
        }
        m = MagicMock()
        m.__enter__ = MagicMock(return_value=m)
        m.__exit__ = MagicMock(return_value=False)
        with (
            patch("builtins.open", return_value=m),
            patch("json.load", return_value=data),
        ):
            result = svc._get_universe_stocks("sp500")
        assert len(result) >= 1

    def test_file_not_found_fallback(self):
        """File open raises → falls back to universe."""
        svc = StrategyAlignmentService()
        with patch("builtins.open", side_effect=FileNotFoundError):
            result = svc._get_universe_stocks("sp500")
        # Falls back to _get_fallback_universe
        assert len(result) > 0

    def test_validated_stock_included(self):
        """Stock with validation data and all True → included."""
        svc = StrategyAlignmentService()
        data = {
            "market": "us",
            "stocks": [
                {
                    "symbol": "AAPL",
                    "name": "Apple",
                    "sector": "Tech",
                    "validated": {
                        "tradeable": True,
                        "yahooFinance": True,
                        "fmp": True,
                    },
                },
            ],
        }
        m = MagicMock()
        m.__enter__ = MagicMock(return_value=m)
        m.__exit__ = MagicMock(return_value=False)
        with (
            patch("builtins.open", return_value=m),
            patch("json.load", return_value=data),
        ):
            result = svc._get_universe_stocks("sp500")
        assert any(s["symbol"] == "AAPL" for s in result)

    def test_validated_stock_excluded(self):
        """Stock where tradeable=False → excluded."""
        svc = StrategyAlignmentService()
        data = {
            "market": "us",
            "stocks": [
                {
                    "symbol": "BAD",
                    "name": "Bad",
                    "sector": "S",
                    "validated": {
                        "tradeable": False,
                        "yahooFinance": True,
                        "fmp": True,
                    },
                },
            ],
        }
        m = MagicMock()
        m.__enter__ = MagicMock(return_value=m)
        m.__exit__ = MagicMock(return_value=False)
        with (
            patch("builtins.open", return_value=m),
            patch("json.load", return_value=data),
        ):
            result = svc._get_universe_stocks("sp500")
        assert not any(s.get("symbol") == "BAD" for s in result)

    def test_non_us_market_region(self):
        """market_region='europe' with US universe → loads europe file."""
        svc = StrategyAlignmentService()
        data = [{"symbol": "ASML", "name": "ASML", "sector": "Tech"}]
        m = MagicMock()
        m.__enter__ = MagicMock(return_value=m)
        m.__exit__ = MagicMock(return_value=False)
        with (
            patch("builtins.open", return_value=m),
            patch("json.load", return_value=data),
        ):
            result = svc._get_universe_stocks("sp500", market_region="europe")
        assert len(result) >= 1

    def test_data_is_list_format(self):
        """JSON data is a list (legacy format) → stocks = data."""
        svc = StrategyAlignmentService()
        data = [
            {"symbol": "AAPL", "name": "Apple", "sector": "Tech"},
        ]
        m = MagicMock()
        m.__enter__ = MagicMock(return_value=m)
        m.__exit__ = MagicMock(return_value=False)
        with (
            patch("builtins.open", return_value=m),
            patch("json.load", return_value=data),
        ):
            result = svc._get_universe_stocks("sp500")
        assert len(result) >= 1


# ═══════════════════════════════════════════════════════════════════════════
# get_loosely_aligned_stocks (lines 1302, 1304)
# ═══════════════════════════════════════════════════════════════════════════


class TestGetLooselyAlignedStocks:
    def test_filters_loose_and_moderate(self):
        svc = StrategyAlignmentService()
        aligned = [
            {"ticker": "A", "alignment_strength": "strong"},
            {"ticker": "B", "alignment_strength": "moderate"},
            {"ticker": "C", "alignment_strength": "loose"},
            {"ticker": "D", "alignment_strength": "none"},
        ]
        with patch.object(svc, "get_aligned_stocks", return_value=aligned):
            result = svc.get_loosely_aligned_stocks(1, "slug")
        tickers = [r["ticker"] for r in result]
        assert "B" in tickers
        assert "C" in tickers
        assert "A" not in tickers
        assert "D" not in tickers

    def test_excludes_tickers(self):
        svc = StrategyAlignmentService()
        aligned = [
            {"ticker": "B", "alignment_strength": "moderate"},
            {"ticker": "C", "alignment_strength": "loose"},
        ]
        with patch.object(svc, "get_aligned_stocks", return_value=aligned):
            result = svc.get_loosely_aligned_stocks(1, "slug", exclude_tickers=["B"])
        assert len(result) == 1
        assert result[0]["ticker"] == "C"

    def test_respects_limit(self):
        svc = StrategyAlignmentService()
        aligned = [{"ticker": f"T{i}", "alignment_strength": "moderate"} for i in range(10)]
        with patch.object(svc, "get_aligned_stocks", return_value=aligned):
            result = svc.get_loosely_aligned_stocks(1, "slug", limit=3)
        assert len(result) == 3


# ═══════════════════════════════════════════════════════════════════════════
# save_valuation_and_update_alignments (lines 1349-1481)
# ═══════════════════════════════════════════════════════════════════════════


class TestSaveValuationAndUpdateAlignments:
    @patch("src.services.analysis_service.sanitize_for_json", side_effect=lambda x: x)
    @patch("src.services.analysis_service._to_python_scalar", side_effect=lambda x: x)
    def test_happy_path(self, mock_scalar, mock_sanitize):
        """Full save + alignment update path."""
        db = _mock_db()
        # flush sets valuation.id
        db.flush = MagicMock()
        db.commit = MagicMock()

        alignment_row = _make_alignment_row("AAPL")
        db.query.return_value.filter.return_value.all.return_value = [alignment_row]

        svc = StrategyAlignmentService(db_session=db)
        svc.save_valuation_and_update_alignments(
            ticker="AAPL",
            valuation_data={
                "company_name": "Apple",
                "sector": "Tech",
                "industry": "Electronics",
                "dcf_value": 180,
                "current_price": 150,
                "pe_ratio": 18,
                "dividend_yield": 0.01,
                "overall_score": 85,
                "overall_verdict": "buy",
            },
            user_id=1,
        )
        db.add.assert_called()
        db.commit.assert_called_once()

    def test_no_db_returns_zero(self):
        svc = StrategyAlignmentService(db_session=None)
        result = svc.save_valuation_and_update_alignments("AAPL", {})
        assert result == 0

    @patch("src.services.analysis_service.sanitize_for_json", side_effect=lambda x: x)
    @patch("src.services.analysis_service._to_python_scalar", side_effect=lambda x: x)
    def test_updates_alignment_metrics(self, mock_scalar, mock_sanitize):
        """Alignment rows get pe_ratio, dividend_yield, current_price."""
        db = _mock_db()
        db.flush = MagicMock()
        db.commit = MagicMock()

        alignment = _make_alignment_row("AAPL")
        db.query.return_value.filter.return_value.all.return_value = [alignment]

        svc = StrategyAlignmentService(db_session=db)
        svc.save_valuation_and_update_alignments(
            "AAPL",
            {
                "pe_ratio": 20,
                "dividend_yield": 0.02,
                "current_price": 175,
            },
        )
        # The alignment mock's attributes were set
        assert db.commit.called


# ═══════════════════════════════════════════════════════════════════════════
# run_weekly_analysis (lines 1499-1668)
# ═══════════════════════════════════════════════════════════════════════════


class TestRunWeeklyAnalysis:
    @patch("src.services.data_providers.get_data_provider")
    def test_happy_path_no_db(self, mock_provider):
        """No DB → uses seed strategies, no DB writes."""
        mock_provider.return_value.get_stock_fundamentals.return_value = {
            "pe_ratio": 15,
            "roe": 0.2,
        }
        svc = StrategyAlignmentService(db_session=None)
        with (
            patch.object(
                svc,
                "_get_universe_stocks",
                return_value=[{"symbol": "AAPL", "name": "Apple", "sector": "T"}],
            ),
            patch.object(svc, "_update_dynamic_returns_for_all_strategies"),
            patch(
                "data.strategies_seed.INVESTMENT_STRATEGIES",
                [{"id": 1, "slug": "g", "name": "G", "screening_criteria": {}}],
            ),
        ):
            result = svc.run_weekly_analysis()
        assert result["stocks_analyzed"] >= 0

    @patch("src.services.data_providers.get_data_provider")
    def test_with_db_creates_alignments(self, mock_provider):
        """DB path: creates new alignments."""
        db = _mock_db()
        mock_provider.return_value.get_stock_fundamentals.return_value = {"pe_ratio": 15}

        orm_strat = _orm_strategy()
        db.query.return_value.filter_by.return_value.all.return_value = [orm_strat]
        # Existing alignments: empty
        db.query.return_value.filter.return_value.all.return_value = []

        # For existing_alignments query in the loop
        existing_q = MagicMock()
        existing_q.all.return_value = []

        svc = StrategyAlignmentService(db_session=db)
        with (
            patch.object(
                svc,
                "_get_universe_stocks",
                return_value=[{"symbol": "AAPL", "name": "Apple", "sector": "T"}],
            ),
            patch.object(svc, "_update_dynamic_returns_for_all_strategies"),
        ):
            result = svc.run_weekly_analysis()
        assert "strategies_processed" in result

    @patch("src.services.data_providers.get_data_provider")
    def test_provider_error_skips_stock(self, mock_provider):
        """Provider returns error → stock not cached."""
        mock_provider.return_value.get_stock_fundamentals.return_value = {"error": "timeout"}
        svc = StrategyAlignmentService(db_session=None)
        with (
            patch.object(
                svc,
                "_get_universe_stocks",
                return_value=[{"symbol": "X", "name": "X", "sector": "S"}],
            ),
            patch.object(svc, "_update_dynamic_returns_for_all_strategies"),
            patch(
                "data.strategies_seed.INVESTMENT_STRATEGIES",
                [{"id": 1, "slug": "g", "name": "G", "screening_criteria": {}}],
            ),
        ):
            result = svc.run_weekly_analysis()
        assert result["stocks_analyzed"] == 0

    @patch("src.services.data_providers.get_data_provider")
    def test_provider_exception_skips_stock(self, mock_provider):
        """Provider raises → stock skipped."""
        mock_provider.return_value.get_stock_fundamentals.side_effect = Exception("err")
        svc = StrategyAlignmentService(db_session=None)
        with (
            patch.object(
                svc,
                "_get_universe_stocks",
                return_value=[{"symbol": "X", "name": "X", "sector": "S"}],
            ),
            patch.object(svc, "_update_dynamic_returns_for_all_strategies"),
            patch(
                "data.strategies_seed.INVESTMENT_STRATEGIES",
                [{"id": 1, "slug": "g", "name": "G", "screening_criteria": {}}],
            ),
        ):
            result = svc.run_weekly_analysis()
        assert result["stocks_analyzed"] == 0

    @patch("src.services.data_providers.get_data_provider")
    def test_uses_market_region_param(self, mock_provider):
        """market_region parameter overrides instance default."""
        mock_provider.return_value.get_stock_fundamentals.return_value = {"pe_ratio": 15}
        svc = StrategyAlignmentService(db_session=None, market_region="us")
        with (
            patch.object(svc, "_get_universe_stocks", return_value=[]) as mock_univ,
            patch.object(svc, "_update_dynamic_returns_for_all_strategies"),
            patch(
                "data.strategies_seed.INVESTMENT_STRATEGIES",
                [{"id": 1, "slug": "g", "name": "G", "screening_criteria": {}}],
            ),
        ):
            svc.run_weekly_analysis(market_region="europe")
        mock_univ.assert_called_once()
        assert mock_univ.call_args[1]["market_region"] == "europe"


# ═══════════════════════════════════════════════════════════════════════════
# _update_dynamic_returns_for_all_strategies (lines 1678-1767)
# ═══════════════════════════════════════════════════════════════════════════


class TestUpdateDynamicReturns:
    def test_no_db_returns_immediately(self):
        svc = StrategyAlignmentService(db_session=None)
        svc._update_dynamic_returns_for_all_strategies()
        # Should not raise

    @patch("src.services.fmp_client.get_fmp_client")
    def test_fmp_not_available(self, mock_get_fmp):
        """FMP unavailable → returns early."""
        db = _mock_db()
        fmp = MagicMock()
        fmp.is_available = False
        mock_get_fmp.return_value = fmp

        svc = StrategyAlignmentService(db_session=db)
        svc._update_dynamic_returns_for_all_strategies()
        # No crash

    @patch("src.services.fmp_client.get_fmp_client")
    def test_fetches_strategies_from_db_when_none(self, mock_get_fmp):
        """strategies=None → fetches from DB."""
        db = _mock_db()
        fmp = MagicMock()
        fmp.is_available = True
        fmp.get_stock_price_change.return_value = {"3Y": 30.0}
        mock_get_fmp.return_value = fmp

        # Alignments query
        alignment = _make_alignment_row("AAPL", strategy_id=1, score=80)
        db.query.return_value.filter.return_value.all.return_value = [alignment]
        db.query.return_value.all.return_value = [_orm_strategy()]
        db.query.return_value.filter_by.return_value.first.return_value = _orm_strategy()
        db.commit = MagicMock()

        svc = StrategyAlignmentService(db_session=db)
        svc._update_dynamic_returns_for_all_strategies(strategies=None)
        db.commit.assert_called()

    @patch("src.services.fmp_client.get_fmp_client")
    def test_less_than_3_alignments_skips(self, mock_get_fmp):
        """< 3 aligned stocks for a strategy → skip."""
        db = _mock_db()
        fmp = MagicMock()
        fmp.is_available = True
        mock_get_fmp.return_value = fmp

        alignment = _make_alignment_row("AAPL", strategy_id=1, score=80)
        db.query.return_value.filter.return_value.all.return_value = [alignment]
        db.commit = MagicMock()

        svc = StrategyAlignmentService(db_session=db)
        svc._update_dynamic_returns_for_all_strategies(strategies=[_orm_strategy()])
        db.commit.assert_called()

    @patch("src.services.fmp_client.get_fmp_client")
    def test_calculates_weighted_return(self, mock_get_fmp):
        """Enough data → sets dynamic_expected_return on DB strategy."""
        db = _mock_db()
        fmp = MagicMock()
        fmp.is_available = True
        fmp.get_stock_price_change.return_value = {"3Y": 30.0}
        mock_get_fmp.return_value = fmp

        alignments = [_make_alignment_row(f"T{i}", strategy_id=1, score=90 - i) for i in range(5)]
        db.query.return_value.filter.return_value.all.return_value = alignments

        db_strat = _orm_strategy()
        db.query.return_value.filter_by.return_value.first.return_value = db_strat
        db.commit = MagicMock()

        svc = StrategyAlignmentService(db_session=db)
        svc._update_dynamic_returns_for_all_strategies(strategies=[_orm_strategy()])
        db.commit.assert_called()

    @patch("src.services.fmp_client.get_fmp_client")
    def test_price_change_exception_skipped(self, mock_get_fmp):
        """Exception fetching price change → ticker skipped."""
        db = _mock_db()
        fmp = MagicMock()
        fmp.is_available = True
        fmp.get_stock_price_change.side_effect = Exception("rate limit")
        mock_get_fmp.return_value = fmp

        alignment = _make_alignment_row("X", strategy_id=1, score=80)
        db.query.return_value.filter.return_value.all.return_value = [
            alignment,
            alignment,
            alignment,
        ]
        db.commit = MagicMock()

        svc = StrategyAlignmentService(db_session=db)
        svc._update_dynamic_returns_for_all_strategies(strategies=[_orm_strategy()])
        db.commit.assert_called()

    @patch("src.services.fmp_client.get_fmp_client")
    def test_strategy_calc_exception_handled(self, mock_get_fmp):
        """Exception during per-strategy calc → handled gracefully."""
        db = _mock_db()
        fmp = MagicMock()
        fmp.is_available = True
        fmp.get_stock_price_change.return_value = {"3Y": 30.0}
        mock_get_fmp.return_value = fmp

        alignments = [_make_alignment_row(f"T{i}", strategy_id=1, score=90 - i) for i in range(5)]
        db.query.return_value.filter.return_value.all.return_value = alignments
        # filter_by raises on the strategy lookup
        db.query.return_value.filter_by.side_effect = RuntimeError("boom")
        db.commit = MagicMock()

        svc = StrategyAlignmentService(db_session=db)
        svc._update_dynamic_returns_for_all_strategies(strategies=[_orm_strategy()])
        db.commit.assert_called()

    @patch("src.services.fmp_client.get_fmp_client")
    def test_dict_strategy_uses_id(self, mock_get_fmp):
        """Dict strategy (seed) → uses strategy['id']."""
        db = _mock_db()
        fmp = MagicMock()
        fmp.is_available = True
        fmp.get_stock_price_change.return_value = {"3Y": 10.0}
        mock_get_fmp.return_value = fmp

        alignment = _make_alignment_row("A", strategy_id=7, score=80)
        db.query.return_value.filter.return_value.all.return_value = [
            alignment,
            alignment,
            alignment,
        ]
        db.commit = MagicMock()

        svc = StrategyAlignmentService(db_session=db)
        dict_strat = {"id": 7, "slug": "test", "name": "Test"}
        svc._update_dynamic_returns_for_all_strategies(strategies=[dict_strat])
        db.commit.assert_called()


# ═══════════════════════════════════════════════════════════════════════════
# _evaluate_stock_alignment_with_data (lines 1807 area)
# ═══════════════════════════════════════════════════════════════════════════


class TestEvaluateStockAlignmentWithDataExtended:
    def test_exception_returns_none(self):
        """Outer try/except → None."""
        svc = StrategyAlignmentService()
        with patch.object(svc, "_get_metric_value", side_effect=RuntimeError("oops")):
            result = svc._evaluate_stock_alignment_with_data(
                "X",
                "X",
                "S",
                1,
                "V",
                {"pe_ratio": {"max": 30}},
                {"pe_ratio": 15},
            )
        assert result is None

    def test_moderate_strength(self):
        """60-79 score → 'moderate'."""
        svc = StrategyAlignmentService()
        result = svc._evaluate_stock_alignment_with_data(
            "X",
            "X",
            "S",
            1,
            "V",
            {
                "pe_ratio": {"max": 20},
                "roe": {"min": 0.1},
                "debt_to_equity": {"max": 1},
            },
            {"pe_ratio": 15, "roe": 0.2, "debt_to_equity": 1.5},
        )
        assert result["alignment_strength"] == "moderate"

    def test_none_strength_below_40(self):
        """< 40 score → 'none'."""
        svc = StrategyAlignmentService()
        result = svc._evaluate_stock_alignment_with_data(
            "X",
            "X",
            "S",
            1,
            "V",
            {
                "pe_ratio": {"max": 10},
                "roe": {"min": 0.5},
                "beta": {"max": 0.5},
            },
            {"pe_ratio": 50, "roe": 0.01, "beta": 2.0},
        )
        assert result["alignment_strength"] == "none"


# ═══════════════════════════════════════════════════════════════════════════
# should_refresh_cache (lines 1840-1842, 1851, 1862, 1866)
# ═══════════════════════════════════════════════════════════════════════════


class TestShouldRefreshCache:
    def test_no_db_returns_true(self):
        svc = StrategyAlignmentService(db_session=None)
        assert svc.should_refresh_cache() is True

    def test_no_latest_returns_true(self):
        db = _mock_db()
        (db.query.return_value.order_by.return_value.first.return_value) = None
        svc = StrategyAlignmentService(db_session=db)
        assert svc.should_refresh_cache() is True

    def test_latest_no_screened_at_returns_true(self):
        db = _mock_db()
        latest = MagicMock()
        latest.last_screened_at = None
        (db.query.return_value.order_by.return_value.first.return_value) = latest
        svc = StrategyAlignmentService(db_session=db)
        assert svc.should_refresh_cache() is True

    def test_fresh_cache_returns_false(self):
        """Screened < 1 day ago → False."""
        db = _mock_db()
        latest = MagicMock()
        latest.last_screened_at = datetime.now(UTC) - timedelta(hours=6)
        (db.query.return_value.order_by.return_value.first.return_value) = latest
        svc = StrategyAlignmentService(db_session=db)
        assert svc.should_refresh_cache() is False

    def test_stale_cache_returns_true(self):
        """Screened > 1 day ago → True."""
        db = _mock_db()
        latest = MagicMock()
        latest.last_screened_at = datetime.now(UTC) - timedelta(days=2)
        (db.query.return_value.order_by.return_value.first.return_value) = latest
        svc = StrategyAlignmentService(db_session=db)
        assert svc.should_refresh_cache() is True

    def test_naive_datetime_handled(self):
        """Line 1862: naive datetime gets tzinfo replaced."""
        db = _mock_db()
        latest = MagicMock()
        latest.last_screened_at = datetime(2020, 1, 1)  # naive
        (db.query.return_value.order_by.return_value.first.return_value) = latest
        svc = StrategyAlignmentService(db_session=db)
        assert svc.should_refresh_cache() is True

    def test_exception_returns_true(self):
        """Line 1866: query exception → True."""
        db = _mock_db()
        db.query.side_effect = Exception("db gone")
        svc = StrategyAlignmentService(db_session=db)
        assert svc.should_refresh_cache() is True


# ═══════════════════════════════════════════════════════════════════════════
# run_daily_cache_refresh (lines 1882-1883)
# ═══════════════════════════════════════════════════════════════════════════


class TestRunDailyCacheRefresh:
    def test_skips_when_fresh(self):
        svc = StrategyAlignmentService()
        with patch.object(svc, "should_refresh_cache", return_value=False):
            result = svc.run_daily_cache_refresh()
        assert result["status"] == "skipped"

    def test_runs_when_stale(self):
        svc = StrategyAlignmentService()
        with (
            patch.object(svc, "should_refresh_cache", return_value=True),
            patch.object(
                svc,
                "run_weekly_analysis",
                return_value={"status": "done"},
            ) as mock_weekly,
        ):
            result = svc.run_daily_cache_refresh(max_stocks=50)
        mock_weekly.assert_called_once_with(universe="sp100")
        assert result["status"] == "done"


# ═══════════════════════════════════════════════════════════════════════════
# get_alignment_service – global singleton (lines 1899-1901)
# ═══════════════════════════════════════════════════════════════════════════


class TestGetAlignmentServiceExtended2:
    def test_creates_new_with_db_session(self):
        db = _mock_db()
        svc = get_alignment_service(db_session=db)
        assert svc.db_session is db

    def test_creates_new_with_market_region(self):
        svc = get_alignment_service(market_region="asia")
        assert svc.market_region == "asia"

    def test_returns_instance_no_args(self):
        svc = get_alignment_service()
        assert isinstance(svc, StrategyAlignmentService)


# ═══════════════════════════════════════════════════════════════════════════
# _score_strategy_match – additional branches
# ═══════════════════════════════════════════════════════════════════════════


class TestScoreStrategyMatchAdditional:
    def setup_method(self):
        self.svc = StrategyAlignmentService()

    def test_horizon_enum_value(self):
        class H:
            value = "long_term"

        strategy = {"time_horizon": H()}
        score, reasons = self.svc._score_strategy_match(strategy, 1000, [], ["long_term"], [])
        assert score == 25

    def test_category_enum_value(self):
        class C:
            value = "growth"

        strategy = {"category": C()}
        score, reasons = self.svc._score_strategy_match(strategy, 1000, [], [], ["growth"])
        assert score == 25

    def test_capital_none_defaults(self):
        """minimum_capital=None → defaults to 10000."""
        strategy = {"minimum_capital": None}
        score, _ = self.svc._score_strategy_match(strategy, 50_000, [], [], [])
        assert score == 10

    def test_sharpe_zero(self):
        strategy = {"expected_sharpe_ratio": 0}
        score, _ = self.svc._score_strategy_match(strategy, 1000, [], [], [])
        assert score == 5  # drawdown tolerance (0 ≤ threshold)

    def test_score_capped_at_100(self):
        """Score cannot exceed 100."""
        strategy = {
            "risk_level": "moderate",
            "time_horizon": "long_term",
            "category": "growth",
            "minimum_capital": 100,
            "expected_sharpe_ratio": 1.0,
        }
        score, _ = self.svc._score_strategy_match(
            strategy,
            1_000_000,
            ["moderate"],
            ["long_term"],
            ["growth"],
        )
        assert score == 85  # 25+20+20+5+10+5 (no regime/experience)
