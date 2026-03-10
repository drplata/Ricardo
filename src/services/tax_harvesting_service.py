"""
Tax-Loss Harvesting Service

Identifies tax-loss harvesting opportunities, tracks wash sale rules,
and suggests replacement securities.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import Enum

from src.utils.logger import get_logger

logger = get_logger(__name__)


class TaxBracket(Enum):
    """Federal tax brackets for capital gains."""

    BRACKET_0 = 0.0  # 0% for lowest brackets
    BRACKET_15 = 0.15  # 15% for middle brackets
    BRACKET_20 = 0.20  # 20% for highest brackets
    SHORT_TERM = 0.37  # Short-term taxed as ordinary income (max rate)


class HarvestingStatus(Enum):
    """Status of harvesting opportunity."""

    AVAILABLE = "available"
    WASH_SALE_RISK = "wash_sale_risk"
    HARVESTED = "harvested"
    INELIGIBLE = "ineligible"


@dataclass
class TaxLot:
    """
    Represents a specific tax lot of shares.
    """

    lot_id: str
    symbol: str
    shares: float
    cost_basis: float
    purchase_date: datetime
    current_price: float = 0.0

    @property
    def total_cost(self) -> float:
        """Total cost basis."""
        return self.shares * self.cost_basis

    @property
    def current_value(self) -> float:
        """Current market value."""
        return self.shares * self.current_price

    @property
    def unrealized_gain_loss(self) -> float:
        """Unrealized gain or loss."""
        return self.current_value - self.total_cost

    @property
    def gain_loss_percent(self) -> float:
        """Percentage gain or loss."""
        if self.total_cost == 0:
            return 0.0
        return (self.unrealized_gain_loss / self.total_cost) * 100

    @property
    def holding_period_days(self) -> int:
        """Days held."""
        purchase = self.purchase_date
        if purchase.tzinfo is None:
            purchase = purchase.replace(tzinfo=UTC)
        return (datetime.now(UTC) - purchase).days

    @property
    def is_long_term(self) -> bool:
        """Whether the lot qualifies for long-term capital gains."""
        return self.holding_period_days > 365

    def to_dict(self) -> dict:
        return {
            "lot_id": self.lot_id,
            "symbol": self.symbol,
            "shares": self.shares,
            "cost_basis": self.cost_basis,
            "purchase_date": self.purchase_date.isoformat(),
            "current_price": self.current_price,
            "total_cost": round(self.total_cost, 2),
            "current_value": round(self.current_value, 2),
            "unrealized_gain_loss": round(self.unrealized_gain_loss, 2),
            "gain_loss_percent": round(self.gain_loss_percent, 2),
            "holding_period_days": self.holding_period_days,
            "is_long_term": self.is_long_term,
        }


@dataclass
class HarvestOpportunity:
    """
    A tax-loss harvesting opportunity.
    """

    symbol: str
    tax_lots: list[TaxLot]
    total_loss: float
    estimated_tax_savings: float
    status: HarvestingStatus
    wash_sale_end_date: datetime | None = None
    replacement_securities: list[str] = field(default_factory=list)
    notes: str = ""

    @property
    def total_shares(self) -> float:
        return sum(lot.shares for lot in self.tax_lots)

    @property
    def average_cost(self) -> float:
        total_cost = sum(lot.total_cost for lot in self.tax_lots)
        total_shares = self.total_shares
        return total_cost / total_shares if total_shares > 0 else 0.0

    def to_dict(self) -> dict:
        return {
            "symbol": self.symbol,
            "total_shares": self.total_shares,
            "total_loss": round(self.total_loss, 2),
            "estimated_tax_savings": round(self.estimated_tax_savings, 2),
            "status": self.status.value,
            "wash_sale_end_date": self.wash_sale_end_date.isoformat()
            if self.wash_sale_end_date
            else None,
            "replacement_securities": self.replacement_securities,
            "tax_lots": [lot.to_dict() for lot in self.tax_lots],
            "notes": self.notes,
        }


@dataclass
class WashSaleRecord:
    """
    Record of a wash sale triggering event.
    """

    symbol: str
    sale_date: datetime
    shares_sold: float
    loss_amount: float
    wash_sale_window_end: datetime
    disallowed_loss: float = 0.0

    def is_wash_sale_active(self) -> bool:
        """Check if wash sale window is still active."""
        end = self.wash_sale_window_end
        if end.tzinfo is None:
            end = end.replace(tzinfo=UTC)
        return datetime.now(UTC) < end

    def to_dict(self) -> dict:
        return {
            "symbol": self.symbol,
            "sale_date": self.sale_date.isoformat(),
            "shares_sold": self.shares_sold,
            "loss_amount": round(self.loss_amount, 2),
            "wash_sale_window_end": self.wash_sale_window_end.isoformat(),
            "is_active": self.is_wash_sale_active(),
            "disallowed_loss": round(self.disallowed_loss, 2),
        }


@dataclass
class HarvestingPlan:
    """
    A comprehensive tax-loss harvesting plan.
    """

    opportunities: list[HarvestOpportunity]
    total_harvestable_loss: float
    total_estimated_savings: float
    annual_loss_limit: float = 3000.0  # IRS limit for net loss deduction against ordinary income
    carryforward_losses: float = 0.0

    @property
    def loss_against_gains(self) -> float:
        """Losses that can offset capital gains (unlimited)."""
        return self.total_harvestable_loss

    @property
    def loss_against_income(self) -> float:
        """Losses that can offset ordinary income (limited)."""
        remaining = self.total_harvestable_loss - self.carryforward_losses
        return min(remaining, self.annual_loss_limit)

    def to_dict(self) -> dict:
        return {
            "opportunities": [opp.to_dict() for opp in self.opportunities],
            "total_harvestable_loss": round(self.total_harvestable_loss, 2),
            "total_estimated_savings": round(self.total_estimated_savings, 2),
            "annual_loss_limit": self.annual_loss_limit,
            "carryforward_losses": round(self.carryforward_losses, 2),
            "loss_against_gains": round(self.loss_against_gains, 2),
            "loss_against_income": round(self.loss_against_income, 2),
            "opportunity_count": len(self.opportunities),
        }


# =============================================================================
# REPLACEMENT SECURITY MAPPING
# =============================================================================

# Similar but not "substantially identical" securities for wash sale avoidance
REPLACEMENT_MAPPING = {
    # US Large Cap
    "SPY": ["VOO", "IVV", "SPLG"],  # S&P 500 ETFs
    "VOO": ["SPY", "IVV", "SPLG"],
    "IVV": ["SPY", "VOO", "SPLG"],
    "QQQ": ["QQQM", "VGT", "XLK"],  # Nasdaq/Tech ETFs
    "VTI": ["ITOT", "SCHB", "SPTM"],  # Total Market
    # Sector ETFs
    "XLK": ["VGT", "FTEC", "IYW"],  # Technology
    "XLF": ["VFH", "IYF", "FNCL"],  # Financials
    "XLE": ["VDE", "IYE", "FENY"],  # Energy
    "XLV": ["VHT", "IYH", "FHLC"],  # Healthcare
    "XLY": ["VCR", "IYC", "FDIS"],  # Consumer Discretionary
    "XLP": ["VDC", "IYK", "FSTA"],  # Consumer Staples
    "XLI": ["VIS", "IYJ", "FIDU"],  # Industrials
    "XLU": ["VPU", "IDU", "FUTY"],  # Utilities
    "XLRE": ["VNQ", "IYR", "FREL"],  # Real Estate
    "XLB": ["VAW", "IYM", "FMAT"],  # Materials
    # International
    "EFA": ["VEA", "IEFA", "SCHF"],  # Developed International
    "VEA": ["EFA", "IEFA", "SCHF"],
    "EEM": ["VWO", "IEMG", "SCHE"],  # Emerging Markets
    "VWO": ["EEM", "IEMG", "SCHE"],
    # Bonds
    "BND": ["AGG", "SCHZ", "IUSB"],  # Total Bond
    "AGG": ["BND", "SCHZ", "IUSB"],
    "TLT": ["VGLT", "SPTL", "SCHQ"],  # Long-term Treasury
    "LQD": ["VCIT", "IGIB", "SPIB"],  # Corporate Bonds
    # Individual stocks - similar companies in same sector
    "AAPL": ["MSFT", "GOOGL"],
    "MSFT": ["AAPL", "GOOGL"],
    "GOOGL": ["META", "MSFT"],
    "AMZN": ["WMT", "COST"],
    "TSLA": ["RIVN", "F", "GM"],
    "JPM": ["BAC", "WFC", "C"],
    "XOM": ["CVX", "COP", "OXY"],
}


class TaxHarvestingService:
    """
    Service for identifying and managing tax-loss harvesting opportunities.
    """

    WASH_SALE_WINDOW_DAYS = 30
    ANNUAL_LOSS_DEDUCTION_LIMIT = 3000.0

    def __init__(self):
        self._wash_sale_records: dict[str, list[WashSaleRecord]] = {}
        self._harvested_this_year: list[HarvestOpportunity] = []

    def identify_opportunities(
        self,
        tax_lots: list[TaxLot],
        tax_bracket: TaxBracket = TaxBracket.BRACKET_15,
        min_loss_threshold: float = 100.0,
        exclude_long_term: bool = False,
    ) -> HarvestingPlan:
        """
        Identify tax-loss harvesting opportunities from a list of tax lots.

        Args:
            tax_lots: List of tax lots to analyze
            tax_bracket: User's tax bracket for calculating savings
            min_loss_threshold: Minimum loss to consider harvesting
            exclude_long_term: Whether to exclude long-term positions

        Returns:
            HarvestingPlan with opportunities and estimated savings
        """
        opportunities = []

        # Group lots by symbol
        lots_by_symbol: dict[str, list[TaxLot]] = {}
        for lot in tax_lots:
            if lot.symbol not in lots_by_symbol:
                lots_by_symbol[lot.symbol] = []
            lots_by_symbol[lot.symbol].append(lot)

        for symbol, lots in lots_by_symbol.items():
            # Filter lots with losses
            loss_lots = [
                lot
                for lot in lots
                if lot.unrealized_gain_loss < 0
                and abs(lot.unrealized_gain_loss) >= min_loss_threshold / len(lots)
            ]

            if exclude_long_term:
                loss_lots = [lot for lot in loss_lots if not lot.is_long_term]

            if not loss_lots:
                continue

            total_loss = sum(lot.unrealized_gain_loss for lot in loss_lots)

            if abs(total_loss) < min_loss_threshold:
                continue

            # Calculate tax savings based on bracket and holding period
            tax_savings = self._calculate_tax_savings(loss_lots, tax_bracket)

            # Check wash sale status
            status = self._check_wash_sale_status(symbol)
            wash_sale_end = self._get_wash_sale_end_date(symbol)

            # Get replacement securities
            replacements = self._get_replacement_securities(symbol)

            opportunity = HarvestOpportunity(
                symbol=symbol,
                tax_lots=loss_lots,
                total_loss=abs(total_loss),
                estimated_tax_savings=tax_savings,
                status=status,
                wash_sale_end_date=wash_sale_end,
                replacement_securities=replacements,
            )
            opportunities.append(opportunity)

        # Sort by tax savings (highest first)
        opportunities.sort(key=lambda x: x.estimated_tax_savings, reverse=True)

        total_loss = sum(opp.total_loss for opp in opportunities)
        total_savings = sum(opp.estimated_tax_savings for opp in opportunities)

        return HarvestingPlan(
            opportunities=opportunities,
            total_harvestable_loss=total_loss,
            total_estimated_savings=total_savings,
        )

    def _calculate_tax_savings(
        self,
        lots: list[TaxLot],
        tax_bracket: TaxBracket,
    ) -> float:
        """Calculate estimated tax savings from harvesting losses."""
        short_term_loss = sum(
            abs(lot.unrealized_gain_loss)
            for lot in lots
            if not lot.is_long_term and lot.unrealized_gain_loss < 0
        )
        long_term_loss = sum(
            abs(lot.unrealized_gain_loss)
            for lot in lots
            if lot.is_long_term and lot.unrealized_gain_loss < 0
        )

        # Short-term losses offset short-term gains (taxed at ordinary income rates)
        # Long-term losses offset long-term gains (taxed at capital gains rates)
        short_term_savings = short_term_loss * TaxBracket.SHORT_TERM.value
        long_term_savings = long_term_loss * tax_bracket.value

        return short_term_savings + long_term_savings

    def _check_wash_sale_status(self, symbol: str) -> HarvestingStatus:
        """Check if symbol is under wash sale restriction."""
        if symbol in self._wash_sale_records:
            active_records = [r for r in self._wash_sale_records[symbol] if r.is_wash_sale_active()]
            if active_records:
                return HarvestingStatus.WASH_SALE_RISK
        return HarvestingStatus.AVAILABLE

    def _get_wash_sale_end_date(self, symbol: str) -> datetime | None:
        """Get the end date of any active wash sale window."""
        if symbol not in self._wash_sale_records:
            return None

        active_records = [r for r in self._wash_sale_records[symbol] if r.is_wash_sale_active()]

        if not active_records:
            return None

        return max(r.wash_sale_window_end for r in active_records)

    def _get_replacement_securities(self, symbol: str) -> list[str]:
        """Get replacement securities to avoid wash sale."""
        return REPLACEMENT_MAPPING.get(symbol, [])

    def record_harvest(
        self,
        symbol: str,
        shares_sold: float,
        loss_amount: float,
        sale_date: datetime | None = None,
    ) -> WashSaleRecord:
        """
        Record a tax-loss harvest transaction.

        Args:
            symbol: Symbol sold
            shares_sold: Number of shares
            loss_amount: Loss amount realized
            sale_date: Date of sale (defaults to now)

        Returns:
            WashSaleRecord for tracking
        """
        sale_date = sale_date or datetime.now(UTC)
        wash_sale_end = sale_date + timedelta(days=self.WASH_SALE_WINDOW_DAYS)

        record = WashSaleRecord(
            symbol=symbol,
            sale_date=sale_date,
            shares_sold=shares_sold,
            loss_amount=loss_amount,
            wash_sale_window_end=wash_sale_end,
        )

        if symbol not in self._wash_sale_records:
            self._wash_sale_records[symbol] = []
        self._wash_sale_records[symbol].append(record)

        logger.info(
            f"Recorded tax-loss harvest: {symbol} "
            f"({shares_sold} shares, ${loss_amount:.2f} loss). "
            f"Wash sale window ends {wash_sale_end.strftime('%Y-%m-%d')}"
        )

        return record

    def check_wash_sale_violation(
        self,
        symbol: str,
        purchase_date: datetime | None = None,
    ) -> tuple[bool, WashSaleRecord | None]:
        """
        Check if a purchase would trigger a wash sale.

        Args:
            symbol: Symbol to purchase
            purchase_date: Date of intended purchase

        Returns:
            Tuple of (is_violation, related_record)
        """
        purchase_date = purchase_date or datetime.now(UTC)
        if purchase_date.tzinfo is None:
            purchase_date = purchase_date.replace(tzinfo=UTC)

        if symbol not in self._wash_sale_records:
            return False, None

        for record in self._wash_sale_records[symbol]:
            window_start = record.sale_date - timedelta(days=self.WASH_SALE_WINDOW_DAYS)
            window_end = record.wash_sale_window_end
            if window_start.tzinfo is None:
                window_start = window_start.replace(tzinfo=UTC)
            if window_end.tzinfo is None:
                window_end = window_end.replace(tzinfo=UTC)

            if window_start <= purchase_date <= window_end:
                return True, record

        return False, None

    def get_wash_sale_calendar(
        self,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
    ) -> list[dict]:
        """
        Get a calendar of wash sale windows.

        Returns list of events with symbol, start, end dates.
        """
        start_date = start_date or datetime.now(UTC) - timedelta(days=60)
        end_date = end_date or datetime.now(UTC) + timedelta(days=60)
        # Ensure timezone-aware for comparison
        if start_date.tzinfo is None:
            start_date = start_date.replace(tzinfo=UTC)
        if end_date.tzinfo is None:
            end_date = end_date.replace(tzinfo=UTC)

        events = []
        for symbol, records in self._wash_sale_records.items():
            for record in records:
                window_start = record.sale_date - timedelta(days=self.WASH_SALE_WINDOW_DAYS)
                window_end = record.wash_sale_window_end
                # Ensure timezone-aware for comparison
                if window_start.tzinfo is None:
                    window_start = window_start.replace(tzinfo=UTC)
                if window_end.tzinfo is None:
                    window_end = window_end.replace(tzinfo=UTC)

                if window_end >= start_date and window_start <= end_date:
                    events.append(
                        {
                            "symbol": symbol,
                            "sale_date": record.sale_date.isoformat(),
                            "window_start": window_start.isoformat(),
                            "window_end": window_end.isoformat(),
                            "loss_amount": round(record.loss_amount, 2),
                            "is_active": record.is_wash_sale_active(),
                        }
                    )

        events.sort(key=lambda x: x["sale_date"])
        return events

    def calculate_year_end_strategy(
        self,
        tax_lots: list[TaxLot],
        realized_gains: float,
        tax_bracket: TaxBracket = TaxBracket.BRACKET_15,
    ) -> dict:
        """
        Calculate optimal year-end tax-loss harvesting strategy.

        Args:
            tax_lots: Current holdings
            realized_gains: Already realized capital gains this year
            tax_bracket: User's tax bracket

        Returns:
            Strategy recommendations
        """
        plan = self.identify_opportunities(tax_lots, tax_bracket)

        # Calculate how much loss we need to offset gains
        loss_needed_for_gains = max(0, realized_gains)

        # Additional loss for ordinary income deduction
        additional_deductible = min(
            self.ANNUAL_LOSS_DEDUCTION_LIMIT,
            max(0, plan.total_harvestable_loss - loss_needed_for_gains),
        )

        optimal_harvest_amount = loss_needed_for_gains + additional_deductible

        # Select opportunities to achieve optimal amount
        selected_opportunities = []
        current_total = 0.0

        for opp in plan.opportunities:
            if opp.status == HarvestingStatus.AVAILABLE:
                if current_total < optimal_harvest_amount:
                    selected_opportunities.append(opp)
                    current_total += opp.total_loss

        return {
            "realized_gains_to_offset": round(realized_gains, 2),
            "total_harvestable_losses": round(plan.total_harvestable_loss, 2),
            "optimal_harvest_amount": round(optimal_harvest_amount, 2),
            "recommended_opportunities": [opp.to_dict() for opp in selected_opportunities],
            "estimated_tax_savings": round(
                sum(o.estimated_tax_savings for o in selected_opportunities), 2
            ),
            "excess_for_carryforward": round(max(0, current_total - optimal_harvest_amount), 2),
            "notes": self._get_strategy_notes(realized_gains, plan.total_harvestable_loss),
        }

    def _get_strategy_notes(self, realized_gains: float, harvestable_losses: float) -> list[str]:
        """Generate strategy notes."""
        notes = []

        if harvestable_losses > realized_gains:
            excess = harvestable_losses - realized_gains
            if excess > self.ANNUAL_LOSS_DEDUCTION_LIMIT:
                notes.append(
                    f"You have ${excess - self.ANNUAL_LOSS_DEDUCTION_LIMIT:.2f} in losses "
                    f"that can be carried forward to future years."
                )

        if realized_gains > 0 and harvestable_losses >= realized_gains:
            notes.append("You can offset all realized gains with available losses.")
        elif realized_gains > harvestable_losses:
            notes.append(
                f"You'll still have ${realized_gains - harvestable_losses:.2f} in taxable gains."
            )

        notes.append(
            "Remember: You must wait 31 days before repurchasing the same security "
            "to avoid wash sale rules."
        )

        return notes


# =============================================================================
# SINGLETON
# =============================================================================

_tax_harvesting_service: TaxHarvestingService | None = None


def get_tax_harvesting_service() -> TaxHarvestingService:
    """Get the tax harvesting service singleton."""
    global _tax_harvesting_service
    if _tax_harvesting_service is None:
        _tax_harvesting_service = TaxHarvestingService()
    return _tax_harvesting_service
