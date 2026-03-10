"""
Tax-Loss Harvesting Service Tests

Comprehensive tests for:
- TaxLot dataclass and properties
- HarvestOpportunity aggregation
- WashSaleRecord window tracking
- HarvestingPlan calculations
- TaxHarvestingService opportunity identification
- Wash sale violation detection
- Replacement security mapping
- Year-end strategy calculations
"""

from datetime import datetime, timedelta

import pytest

from src.services.tax_harvesting_service import (
    REPLACEMENT_MAPPING,
    HarvestingPlan,
    HarvestingStatus,
    HarvestOpportunity,
    TaxBracket,
    TaxHarvestingService,
    TaxLot,
    WashSaleRecord,
    get_tax_harvesting_service,
)

# =============================================================================
# FIXTURES
# =============================================================================


@pytest.fixture
def service():
    """Fresh service instance (no wash sale history)."""
    return TaxHarvestingService()


@pytest.fixture
def losing_lots():
    """Tax lots with unrealized losses."""
    return [
        TaxLot(
            lot_id="lot-1",
            symbol="AAPL",
            shares=10,
            cost_basis=200.0,
            purchase_date=datetime.now() - timedelta(days=400),  # long-term
            current_price=150.0,
        ),
        TaxLot(
            lot_id="lot-2",
            symbol="AAPL",
            shares=5,
            cost_basis=190.0,
            purchase_date=datetime.now() - timedelta(days=100),  # short-term
            current_price=150.0,
        ),
    ]


@pytest.fixture
def winning_lots():
    """Tax lots with unrealized gains."""
    return [
        TaxLot(
            lot_id="lot-3",
            symbol="GOOGL",
            shares=10,
            cost_basis=100.0,
            purchase_date=datetime.now() - timedelta(days=500),
            current_price=170.0,
        ),
    ]


@pytest.fixture
def mixed_lots(losing_lots, winning_lots):
    return losing_lots + winning_lots


# =============================================================================
# TAX LOT TESTS
# =============================================================================


class TestTaxLot:
    """Test TaxLot dataclass and computed properties."""

    def test_total_cost(self, losing_lots):
        lot = losing_lots[0]
        assert lot.total_cost == pytest.approx(2000.0)  # 10 × 200

    def test_current_value(self, losing_lots):
        lot = losing_lots[0]
        assert lot.current_value == pytest.approx(1500.0)  # 10 × 150

    def test_unrealized_gain_loss_negative(self, losing_lots):
        lot = losing_lots[0]
        assert lot.unrealized_gain_loss == pytest.approx(-500.0)

    def test_unrealized_gain_loss_positive(self, winning_lots):
        lot = winning_lots[0]
        assert lot.unrealized_gain_loss == pytest.approx(700.0)

    def test_gain_loss_percent(self, losing_lots):
        lot = losing_lots[0]
        expected = (-500 / 2000) * 100
        assert lot.gain_loss_percent == pytest.approx(expected, abs=0.01)

    def test_gain_loss_percent_zero_cost(self):
        lot = TaxLot(
            lot_id="x",
            symbol="X",
            shares=0,
            cost_basis=0,
            purchase_date=datetime.now(),
            current_price=100,
        )
        assert lot.gain_loss_percent == 0.0

    def test_holding_period_days(self, losing_lots):
        lot = losing_lots[0]
        assert lot.holding_period_days >= 399

    def test_is_long_term(self, losing_lots):
        assert losing_lots[0].is_long_term is True  # 400 days
        assert losing_lots[1].is_long_term is False  # 100 days

    def test_to_dict(self, losing_lots):
        d = losing_lots[0].to_dict()
        assert d["lot_id"] == "lot-1"
        assert d["symbol"] == "AAPL"
        assert d["shares"] == 10
        assert "total_cost" in d
        assert "current_value" in d
        assert "unrealized_gain_loss" in d
        assert "holding_period_days" in d
        assert "is_long_term" in d


# =============================================================================
# HARVEST OPPORTUNITY TESTS
# =============================================================================


class TestHarvestOpportunity:
    """Test HarvestOpportunity dataclass."""

    def test_total_shares(self, losing_lots):
        opp = HarvestOpportunity(
            symbol="AAPL",
            tax_lots=losing_lots,
            total_loss=700.0,
            estimated_tax_savings=150.0,
            status=HarvestingStatus.AVAILABLE,
        )
        assert opp.total_shares == 15  # 10 + 5

    def test_average_cost(self, losing_lots):
        opp = HarvestOpportunity(
            symbol="AAPL",
            tax_lots=losing_lots,
            total_loss=700.0,
            estimated_tax_savings=150.0,
            status=HarvestingStatus.AVAILABLE,
        )
        # (10*200 + 5*190) / 15 = 2950/15 ≈ 196.67
        assert opp.average_cost == pytest.approx(196.67, abs=0.1)

    def test_to_dict(self, losing_lots):
        opp = HarvestOpportunity(
            symbol="AAPL",
            tax_lots=losing_lots,
            total_loss=700.0,
            estimated_tax_savings=150.0,
            status=HarvestingStatus.AVAILABLE,
            replacement_securities=["MSFT", "GOOGL"],
        )
        d = opp.to_dict()
        assert d["symbol"] == "AAPL"
        assert d["total_shares"] == 15
        assert d["total_loss"] == 700.0
        assert d["status"] == "available"
        assert d["replacement_securities"] == ["MSFT", "GOOGL"]
        assert len(d["tax_lots"]) == 2


# =============================================================================
# WASH SALE RECORD TESTS
# =============================================================================


class TestWashSaleRecord:
    """Test WashSaleRecord."""

    def test_active_window(self):
        record = WashSaleRecord(
            symbol="AAPL",
            sale_date=datetime.now() - timedelta(days=10),
            shares_sold=10,
            loss_amount=500.0,
            wash_sale_window_end=datetime.now() + timedelta(days=20),
        )
        assert record.is_wash_sale_active() is True

    def test_expired_window(self):
        record = WashSaleRecord(
            symbol="AAPL",
            sale_date=datetime.now() - timedelta(days=60),
            shares_sold=10,
            loss_amount=500.0,
            wash_sale_window_end=datetime.now() - timedelta(days=30),
        )
        assert record.is_wash_sale_active() is False

    def test_to_dict(self):
        sale_date = datetime.now() - timedelta(days=5)
        end_date = datetime.now() + timedelta(days=25)
        record = WashSaleRecord(
            symbol="AAPL",
            sale_date=sale_date,
            shares_sold=10,
            loss_amount=500.0,
            wash_sale_window_end=end_date,
        )
        d = record.to_dict()
        assert d["symbol"] == "AAPL"
        assert d["shares_sold"] == 10
        assert d["loss_amount"] == 500.0
        assert d["is_active"] is True


# =============================================================================
# HARVESTING PLAN TESTS
# =============================================================================


class TestHarvestingPlan:
    """Test HarvestingPlan calculations."""

    def test_loss_against_gains(self):
        plan = HarvestingPlan(
            opportunities=[],
            total_harvestable_loss=10000.0,
            total_estimated_savings=2000.0,
        )
        assert plan.loss_against_gains == 10000.0  # Unlimited

    def test_loss_against_income_limited(self):
        plan = HarvestingPlan(
            opportunities=[],
            total_harvestable_loss=10000.0,
            total_estimated_savings=2000.0,
            annual_loss_limit=3000.0,
            carryforward_losses=0.0,
        )
        assert plan.loss_against_income == 3000.0  # Capped at IRS limit

    def test_loss_against_income_small_loss(self):
        plan = HarvestingPlan(
            opportunities=[],
            total_harvestable_loss=1500.0,
            total_estimated_savings=300.0,
        )
        assert plan.loss_against_income == 1500.0  # Under limit

    def test_to_dict(self):
        plan = HarvestingPlan(
            opportunities=[],
            total_harvestable_loss=5000.0,
            total_estimated_savings=1000.0,
        )
        d = plan.to_dict()
        assert d["total_harvestable_loss"] == 5000.0
        assert d["total_estimated_savings"] == 1000.0
        assert d["annual_loss_limit"] == 3000.0
        assert d["opportunity_count"] == 0
        assert "loss_against_gains" in d
        assert "loss_against_income" in d


# =============================================================================
# TAX HARVESTING SERVICE: IDENTIFY OPPORTUNITIES
# =============================================================================


class TestIdentifyOpportunities:
    """Test TaxHarvestingService.identify_opportunities()."""

    def test_finds_losing_positions(self, service, losing_lots):
        plan = service.identify_opportunities(losing_lots)
        assert len(plan.opportunities) == 1
        assert plan.opportunities[0].symbol == "AAPL"
        assert plan.total_harvestable_loss > 0

    def test_ignores_winning_positions(self, service, winning_lots):
        plan = service.identify_opportunities(winning_lots)
        assert len(plan.opportunities) == 0

    def test_mixed_lots_only_losing(self, service, mixed_lots):
        plan = service.identify_opportunities(mixed_lots)
        # Only AAPL has losses, GOOGL has gains
        symbols = {opp.symbol for opp in plan.opportunities}
        assert "AAPL" in symbols
        assert "GOOGL" not in symbols

    def test_min_loss_threshold(self, service):
        """Losses below threshold are excluded."""
        lots = [
            TaxLot(
                lot_id="x",
                symbol="TINY",
                shares=1,
                cost_basis=50.0,
                purchase_date=datetime.now() - timedelta(days=100),
                current_price=49.0,  # Only $1 loss
            ),
        ]
        plan = service.identify_opportunities(lots, min_loss_threshold=100.0)
        assert len(plan.opportunities) == 0

    def test_exclude_long_term(self, service, losing_lots):
        plan = service.identify_opportunities(losing_lots, exclude_long_term=True)
        if plan.opportunities:
            for opp in plan.opportunities:
                for lot in opp.tax_lots:
                    assert lot.is_long_term is False

    def test_tax_savings_calculated(self, service, losing_lots):
        plan = service.identify_opportunities(losing_lots, tax_bracket=TaxBracket.BRACKET_20)
        assert plan.total_estimated_savings > 0

    def test_opportunities_sorted_by_savings(self, service):
        """Opportunities should be sorted by estimated tax savings (desc)."""
        lots = [
            TaxLot("a1", "AAA", 100, 200, datetime.now() - timedelta(days=50), 100),
            TaxLot("b1", "BBB", 10, 200, datetime.now() - timedelta(days=50), 100),
        ]
        plan = service.identify_opportunities(lots)
        if len(plan.opportunities) >= 2:
            assert (
                plan.opportunities[0].estimated_tax_savings
                >= plan.opportunities[1].estimated_tax_savings
            )

    def test_replacement_securities_populated(self, service, losing_lots):
        plan = service.identify_opportunities(losing_lots)
        if plan.opportunities:
            opp = plan.opportunities[0]
            # AAPL should have replacements in REPLACEMENT_MAPPING
            assert len(opp.replacement_securities) > 0


class TestTaxSavingsCalculation:
    """Test _calculate_tax_savings private method."""

    def test_short_term_taxed_at_ordinary_rate(self, service):
        short_lot = TaxLot(
            lot_id="s1",
            symbol="X",
            shares=10,
            cost_basis=100,
            purchase_date=datetime.now() - timedelta(days=100),  # short-term
            current_price=80,
        )
        savings = service._calculate_tax_savings([short_lot], TaxBracket.BRACKET_15)
        # Short-term loss: $200, taxed at 37% (SHORT_TERM rate) = $74
        assert savings == pytest.approx(200 * 0.37, abs=1)

    def test_long_term_taxed_at_bracket_rate(self, service):
        long_lot = TaxLot(
            lot_id="l1",
            symbol="X",
            shares=10,
            cost_basis=100,
            purchase_date=datetime.now() - timedelta(days=400),  # long-term
            current_price=80,
        )
        savings = service._calculate_tax_savings([long_lot], TaxBracket.BRACKET_20)
        # Long-term loss: $200, taxed at 20% = $40
        assert savings == pytest.approx(200 * 0.20, abs=1)


# =============================================================================
# WASH SALE TRACKING
# =============================================================================


class TestRecordHarvest:
    """Test TaxHarvestingService.record_harvest()."""

    def test_record_harvest(self, service):
        record = service.record_harvest("AAPL", 10, 500.0)
        assert record.symbol == "AAPL"
        assert record.shares_sold == 10
        assert record.loss_amount == 500.0
        assert record.is_wash_sale_active() is True

    def test_wash_sale_window_30_days(self, service):
        sale_date = datetime.now()
        record = service.record_harvest("AAPL", 10, 500.0, sale_date=sale_date)
        expected_end = sale_date + timedelta(days=30)
        assert record.wash_sale_window_end.date() == expected_end.date()


class TestCheckWashSaleViolation:
    """Test wash sale violation detection."""

    def test_no_violation_no_history(self, service):
        is_violation, record = service.check_wash_sale_violation("AAPL")
        assert is_violation is False
        assert record is None

    def test_violation_within_window(self, service):
        # Sell AAPL 10 days ago
        sale_date = datetime.now() - timedelta(days=10)
        service.record_harvest("AAPL", 10, 500.0, sale_date=sale_date)

        # Try to buy AAPL now (within 30-day window)
        is_violation, record = service.check_wash_sale_violation("AAPL")
        assert is_violation is True
        assert record is not None

    def test_no_violation_after_window(self, service):
        # Sell AAPL 60 days ago
        sale_date = datetime.now() - timedelta(days=60)
        service.record_harvest("AAPL", 10, 500.0, sale_date=sale_date)

        # Buy now (well outside 30-day window)
        is_violation, _ = service.check_wash_sale_violation("AAPL")
        assert is_violation is False

    def test_violation_different_symbol_no_issue(self, service):
        service.record_harvest("AAPL", 10, 500.0)
        is_violation, _ = service.check_wash_sale_violation("GOOGL")
        assert is_violation is False


class TestGetWashSaleCalendar:
    """Test wash sale calendar generation."""

    def test_empty_calendar(self, service):
        events = service.get_wash_sale_calendar()
        assert events == []

    def test_calendar_with_events(self, service):
        service.record_harvest("AAPL", 10, 500.0, sale_date=datetime.now())
        service.record_harvest("MSFT", 5, 300.0, sale_date=datetime.now())

        events = service.get_wash_sale_calendar()
        assert len(events) == 2
        symbols = {e["symbol"] for e in events}
        assert symbols == {"AAPL", "MSFT"}

    def test_calendar_event_fields(self, service):
        service.record_harvest("AAPL", 10, 500.0)
        events = service.get_wash_sale_calendar()
        e = events[0]
        assert "symbol" in e
        assert "sale_date" in e
        assert "window_start" in e
        assert "window_end" in e
        assert "loss_amount" in e
        assert "is_active" in e

    def test_calendar_sorted_by_date(self, service):
        service.record_harvest("MSFT", 5, 300.0, sale_date=datetime.now() - timedelta(days=5))
        service.record_harvest("AAPL", 10, 500.0, sale_date=datetime.now())
        events = service.get_wash_sale_calendar()
        assert events[0]["symbol"] == "MSFT"  # Earlier date first


# =============================================================================
# REPLACEMENT SECURITIES
# =============================================================================


class TestReplacementSecurities:
    """Test replacement security mapping."""

    def test_known_etf_has_replacements(self, service):
        replacements = service._get_replacement_securities("SPY")
        assert len(replacements) > 0
        assert "VOO" in replacements or "IVV" in replacements

    def test_known_stock_has_replacements(self, service):
        replacements = service._get_replacement_securities("AAPL")
        assert len(replacements) > 0

    def test_unknown_symbol_empty(self, service):
        replacements = service._get_replacement_securities("ZZZZZ")
        assert replacements == []

    def test_mapping_coverage(self):
        """Verify common ETFs and stocks are in the mapping."""
        assert "SPY" in REPLACEMENT_MAPPING
        assert "QQQ" in REPLACEMENT_MAPPING
        assert "BND" in REPLACEMENT_MAPPING
        assert "XLK" in REPLACEMENT_MAPPING
        assert "AAPL" in REPLACEMENT_MAPPING
        assert "TSLA" in REPLACEMENT_MAPPING


# =============================================================================
# YEAR-END STRATEGY
# =============================================================================


class TestYearEndStrategy:
    """Test TaxHarvestingService.calculate_year_end_strategy()."""

    def test_basic_year_end(self, service, losing_lots):
        result = service.calculate_year_end_strategy(losing_lots, realized_gains=2000.0)
        assert "realized_gains_to_offset" in result
        assert result["realized_gains_to_offset"] == 2000.0
        assert "total_harvestable_losses" in result
        assert "optimal_harvest_amount" in result
        assert "recommended_opportunities" in result
        assert "estimated_tax_savings" in result
        assert "notes" in result

    def test_no_losses_available(self, service, winning_lots):
        result = service.calculate_year_end_strategy(winning_lots, realized_gains=5000.0)
        assert result["total_harvestable_losses"] == 0
        assert result["recommended_opportunities"] == []

    def test_excess_loss_carryforward(self, service):
        lots = [
            TaxLot(
                "big-loss", "AAPL", 100, 200, datetime.now() - timedelta(days=100), 100
            ),  # $10,000 loss
        ]
        result = service.calculate_year_end_strategy(lots, realized_gains=500.0)
        # Optimal: 500 (offset gains) + 3000 (income deduction) = 3500
        assert result["optimal_harvest_amount"] == pytest.approx(3500.0)

    def test_strategy_notes_present(self, service, losing_lots):
        result = service.calculate_year_end_strategy(losing_lots, realized_gains=1000.0)
        assert len(result["notes"]) > 0

    def test_notes_contain_wash_sale_reminder(self, service, losing_lots):
        result = service.calculate_year_end_strategy(losing_lots, realized_gains=0)
        notes_text = " ".join(result["notes"])
        assert "wash sale" in notes_text.lower() or "31 days" in notes_text


# =============================================================================
# WASH SALE STATUS IN OPPORTUNITIES
# =============================================================================


class TestWashSaleStatusInOpportunities:
    """Verify wash sale status is correctly reflected in identified opportunities."""

    def test_available_when_no_prior_sale(self, service, losing_lots):
        plan = service.identify_opportunities(losing_lots)
        if plan.opportunities:
            assert plan.opportunities[0].status == HarvestingStatus.AVAILABLE

    def test_wash_sale_risk_after_harvest(self, service, losing_lots):
        # Record a recent harvest for AAPL
        service.record_harvest("AAPL", 5, 200.0, sale_date=datetime.now())

        plan = service.identify_opportunities(losing_lots)
        if plan.opportunities:
            aapl_opp = next((o for o in plan.opportunities if o.symbol == "AAPL"), None)
            if aapl_opp:
                assert aapl_opp.status == HarvestingStatus.WASH_SALE_RISK


# =============================================================================
# SINGLETON TEST
# =============================================================================


class TestTaxHarvestingSingleton:
    def test_singleton_returns_same_instance(self):
        s1 = get_tax_harvesting_service()
        s2 = get_tax_harvesting_service()
        assert s1 is s2

    def test_singleton_is_service(self):
        s = get_tax_harvesting_service()
        assert isinstance(s, TaxHarvestingService)
