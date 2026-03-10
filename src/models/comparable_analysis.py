"""
Comparable Company Analysis (Trading Comps)

Estimates fair value by comparing valuation multiples
with peer companies in the same industry/sector.
"""

import logging
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import yfinance as yf

logger = logging.getLogger(__name__)


@dataclass
class PeerMetrics:
    """Valuation metrics for a peer company."""

    ticker: str
    name: str
    market_cap: float

    # Valuation multiples
    pe_ratio: float | None = None
    forward_pe: float | None = None
    pb_ratio: float | None = None
    ps_ratio: float | None = None
    ev_ebitda: float | None = None
    ev_revenue: float | None = None
    ev_fcf: float | None = None
    peg_ratio: float | None = None

    # Profitability
    profit_margin: float | None = None
    operating_margin: float | None = None
    roe: float | None = None
    roic: float | None = None

    # Growth
    revenue_growth: float | None = None
    earnings_growth: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "ticker": self.ticker,
            "name": self.name,
            "market_cap": self.market_cap,
            "pe_ratio": self.pe_ratio,
            "forward_pe": self.forward_pe,
            "pb_ratio": self.pb_ratio,
            "ps_ratio": self.ps_ratio,
            "ev_ebitda": self.ev_ebitda,
            "ev_revenue": self.ev_revenue,
            "peg_ratio": self.peg_ratio,
            "profit_margin": self.profit_margin,
            "roe": self.roe,
            "revenue_growth": self.revenue_growth,
        }


@dataclass
class ComparableResult:
    """Comparable company analysis result."""

    ticker: str
    current_price: float

    # Target company metrics
    target_metrics: dict[str, Any] = field(default_factory=dict)

    # Peer analysis
    peer_count: int = 0
    peer_metrics: list[PeerMetrics] = field(default_factory=list)

    # Peer averages
    peer_mean: dict[str, float] = field(default_factory=dict)
    peer_median: dict[str, float] = field(default_factory=dict)

    # Implied values (based on peer multiples)
    implied_values: dict[str, float] = field(default_factory=dict)

    # Fair value estimates
    fair_value_low: float = 0.0
    fair_value_mid: float = 0.0
    fair_value_high: float = 0.0

    # Premium/discount analysis
    premium_discount: dict[str, float] = field(default_factory=dict)

    # Overall assessment
    upside_potential: float = 0.0
    undervalued: bool = False

    # Confidence
    confidence: float = 0.0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ticker": self.ticker,
            "current_price": self.current_price,
            "target_metrics": self.target_metrics,
            "peer_count": self.peer_count,
            "peer_mean": self.peer_mean,
            "peer_median": self.peer_median,
            "implied_values": self.implied_values,
            "fair_value_low": self.fair_value_low,
            "fair_value_mid": self.fair_value_mid,
            "fair_value_high": self.fair_value_high,
            "premium_discount": self.premium_discount,
            "upside_potential": self.upside_potential,
            "undervalued": self.undervalued,
            "confidence": self.confidence,
            "errors": self.errors,
            "warnings": self.warnings,
        }


class ComparableCompanyAnalysis:
    """
    Comparable Company Analysis (Trading Comps).

    Values a company by comparing its valuation multiples
    to similar publicly traded companies.

    Key Multiples:
    - P/E (Price-to-Earnings)
    - P/B (Price-to-Book)
    - P/S (Price-to-Sales)
    - EV/EBITDA
    - EV/Revenue
    - EV/FCF
    - PEG Ratio
    """

    # Metrics to analyze
    MULTIPLE_KEYS = [
        ("pe_ratio", "trailingPE"),
        ("forward_pe", "forwardPE"),
        ("pb_ratio", "priceToBook"),
        ("ps_ratio", "priceToSalesTrailing12Months"),
        ("ev_ebitda", "enterpriseToEbitda"),
        ("ev_revenue", "enterpriseToRevenue"),
        ("peg_ratio", "pegRatio"),
    ]

    PROFITABILITY_KEYS = [
        ("profit_margin", "profitMargins"),
        ("operating_margin", "operatingMargins"),
        ("roe", "returnOnEquity"),
        ("roic", "returnOnAssets"),  # Proxy
    ]

    GROWTH_KEYS = [("revenue_growth", "revenueGrowth"), ("earnings_growth", "earningsGrowth")]

    def __init__(self, ticker: str, peer_tickers: list[str] = None):
        """
        Initialize Comparable Company Analysis.

        Args:
            ticker: Target company ticker
            peer_tickers: List of peer company tickers
        """
        self.ticker = ticker
        self.peer_tickers = peer_tickers or []
        self._target_stock = None
        self._target_info = None

    def _get_stock(self, ticker: str) -> yf.Ticker:
        """Get yfinance Ticker object."""
        return yf.Ticker(ticker)

    def _get_target_info(self) -> dict:
        """Get target company info."""
        if self._target_info is None:
            self._target_stock = self._get_stock(self.ticker)
            self._target_info = self._target_stock.info
        return self._target_info

    def auto_select_peers(self, max_peers: int = 5) -> list[str]:
        """
        Automatically select peer companies based on sector/industry.

        Args:
            max_peers: Maximum number of peers to select

        Returns:
            List of peer ticker symbols
        """
        info = self._get_target_info()
        sector = info.get("sector", "")
        _industry = info.get("industry", "")
        market_cap = info.get("marketCap", 0)

        # Industry-specific peer mapping
        industry_peers = {
            "Technology": [
                "AAPL",
                "MSFT",
                "GOOGL",
                "META",
                "NVDA",
                "AMD",
                "INTC",
                "CRM",
                "ORCL",
                "ADBE",
            ],
            "Consumer Cyclical": ["AMZN", "TSLA", "HD", "NKE", "MCD", "SBUX", "TGT", "LOW"],
            "Healthcare": ["JNJ", "UNH", "PFE", "ABBV", "MRK", "LLY", "TMO", "ABT"],
            "Financial Services": ["JPM", "BAC", "WFC", "GS", "MS", "BLK", "C", "AXP"],
            "Communication Services": ["GOOGL", "META", "DIS", "NFLX", "CMCSA", "VZ", "T", "TMUS"],
            "Consumer Defensive": ["PG", "KO", "PEP", "WMT", "COST", "PM", "MO", "CL"],
            "Industrials": ["CAT", "DE", "HON", "UPS", "RTX", "BA", "GE", "MMM"],
            "Energy": ["XOM", "CVX", "COP", "SLB", "EOG", "PXD", "OXY", "MPC"],
            "Basic Materials": ["LIN", "APD", "SHW", "ECL", "FCX", "NEM", "NUE", "DD"],
            "Real Estate": ["AMT", "PLD", "CCI", "EQIX", "PSA", "SPG", "O", "WELL"],
            "Utilities": ["NEE", "DUK", "SO", "D", "AEP", "EXC", "XEL", "SRE"],
        }

        # Get sector peers
        sector_list = industry_peers.get(sector, [])

        # Filter out target company
        peers = [p for p in sector_list if p.upper() != self.ticker.upper()]

        # Try to match by market cap (within 3x)
        filtered_peers = []
        for peer in peers[:15]:  # Check up to 15 potential peers
            try:
                peer_info = self._get_stock(peer).info
                peer_mcap = peer_info.get("marketCap", 0)

                # Within 3x market cap range
                if market_cap > 0 and peer_mcap > 0:
                    ratio = max(market_cap, peer_mcap) / min(market_cap, peer_mcap)
                    if ratio <= 3:
                        filtered_peers.append(peer)
                else:
                    filtered_peers.append(peer)

                if len(filtered_peers) >= max_peers:
                    break
            except Exception as e:
                logger.warning("Failed to fetch peer info for %s: %s", peer, e)
                continue

        return filtered_peers[:max_peers] if filtered_peers else peers[:max_peers]

    def fetch_company_metrics(self, ticker: str) -> PeerMetrics:
        """
        Fetch valuation and financial metrics for a company.

        Args:
            ticker: Stock ticker symbol

        Returns:
            PeerMetrics object
        """
        stock = self._get_stock(ticker)
        info = stock.info

        metrics = PeerMetrics(
            ticker=ticker,
            name=info.get("shortName", ticker),
            market_cap=info.get("marketCap", 0) or 0,
        )

        # Fetch multiples
        for attr, key in self.MULTIPLE_KEYS:
            value = info.get(key)
            if value is not None and value > 0:
                setattr(metrics, attr, float(value))

        # Fetch profitability
        for attr, key in self.PROFITABILITY_KEYS:
            value = info.get(key)
            if value is not None:
                setattr(metrics, attr, float(value))

        # Fetch growth
        for attr, key in self.GROWTH_KEYS:
            value = info.get(key)
            if value is not None:
                setattr(metrics, attr, float(value))

        return metrics

    def calculate_peer_statistics(
        self, peer_metrics: list[PeerMetrics]
    ) -> tuple[dict[str, float], dict[str, float]]:
        """
        Calculate mean and median multiples across peers.

        Args:
            peer_metrics: List of PeerMetrics objects

        Returns:
            Tuple of (mean dict, median dict)
        """
        multiple_attrs = [attr for attr, _ in self.MULTIPLE_KEYS]

        means = {}
        medians = {}

        for attr in multiple_attrs:
            values = [
                getattr(m, attr)
                for m in peer_metrics
                if getattr(m, attr) is not None and getattr(m, attr) > 0
            ]

            if values:
                means[attr] = float(np.mean(values))
                medians[attr] = float(np.median(values))

        return means, medians

    def calculate_implied_values(
        self, target_info: dict, peer_medians: dict[str, float]
    ) -> dict[str, float]:
        """
        Calculate implied share price based on peer multiples.

        Args:
            target_info: Target company info dict
            peer_medians: Median multiples from peers

        Returns:
            Dictionary of implied values by multiple
        """
        implied = {}

        shares = target_info.get("sharesOutstanding", 0)
        if shares <= 0:
            return implied

        # P/E implied value
        if "pe_ratio" in peer_medians or "forward_pe" in peer_medians:
            eps = target_info.get("trailingEps", 0)
            if eps and eps > 0:
                pe = peer_medians.get("forward_pe", peer_medians.get("pe_ratio", 0))
                if pe > 0:
                    implied["pe_value"] = eps * pe

        # P/B implied value
        if "pb_ratio" in peer_medians:
            book_value = target_info.get("bookValue", 0)
            if book_value and book_value > 0:
                implied["pb_value"] = book_value * peer_medians["pb_ratio"]

        # P/S implied value
        if "ps_ratio" in peer_medians:
            revenue = target_info.get("totalRevenue", 0)
            if revenue and revenue > 0:
                revenue_per_share = revenue / shares
                implied["ps_value"] = revenue_per_share * peer_medians["ps_ratio"]

        # EV/EBITDA implied value
        if "ev_ebitda" in peer_medians:
            ebitda = target_info.get("ebitda", 0)
            total_debt = target_info.get("totalDebt", 0) or 0
            cash = target_info.get("totalCash", 0) or 0

            if ebitda and ebitda > 0:
                implied_ev = ebitda * peer_medians["ev_ebitda"]
                implied_equity = implied_ev - total_debt + cash
                implied["ev_ebitda_value"] = implied_equity / shares if shares > 0 else 0

        # EV/Revenue implied value
        if "ev_revenue" in peer_medians:
            revenue = target_info.get("totalRevenue", 0)
            total_debt = target_info.get("totalDebt", 0) or 0
            cash = target_info.get("totalCash", 0) or 0

            if revenue and revenue > 0:
                implied_ev = revenue * peer_medians["ev_revenue"]
                implied_equity = implied_ev - total_debt + cash
                implied["ev_revenue_value"] = implied_equity / shares if shares > 0 else 0

        return implied

    def calculate_premium_discount(
        self, target_metrics: dict[str, Any], peer_medians: dict[str, float]
    ) -> dict[str, float]:
        """
        Calculate premium/discount vs peers for each multiple.

        Args:
            target_metrics: Target company metrics
            peer_medians: Peer median multiples

        Returns:
            Dictionary of premium/discount percentages
        """
        premium_discount = {}

        for attr, _ in self.MULTIPLE_KEYS:
            target_val = target_metrics.get(attr)
            peer_val = peer_medians.get(attr)

            if target_val and peer_val and peer_val > 0:
                premium = (target_val - peer_val) / peer_val
                premium_discount[attr] = float(premium)

        return premium_discount

    def analyze(self) -> ComparableResult:
        """
        Run full comparable company analysis.

        Returns:
            ComparableResult with all analysis
        """
        errors = []
        warnings = []

        try:
            # Get target info
            target_info = self._get_target_info()

            # Get current price
            hist = self._target_stock.history(period="5d")
            current_price = (
                float(hist["Close"].iloc[-1])
                if not hist.empty
                else target_info.get("currentPrice", 0)
            )

            if current_price == 0:
                errors.append("Current price not available")

            # Auto-select peers if not provided
            if not self.peer_tickers:
                self.peer_tickers = self.auto_select_peers()
                if not self.peer_tickers:
                    errors.append("Could not find suitable peer companies")
                    return self._create_error_result(errors, current_price)

            # Fetch target metrics
            target_peer_metrics = self.fetch_company_metrics(self.ticker)
            target_metrics = target_peer_metrics.to_dict()

            # Fetch peer metrics
            peer_metrics = []
            for peer_ticker in self.peer_tickers:
                try:
                    metrics = self.fetch_company_metrics(peer_ticker)
                    if metrics.market_cap > 0:
                        peer_metrics.append(metrics)
                except Exception as e:
                    warnings.append(f"Failed to fetch {peer_ticker}: {str(e)}")

            if len(peer_metrics) < 2:
                errors.append("Insufficient peer data for comparison")
                return self._create_error_result(errors, current_price)

            # Calculate peer statistics
            peer_mean, peer_median = self.calculate_peer_statistics(peer_metrics)

            # Calculate implied values
            implied_values = self.calculate_implied_values(target_info, peer_median)

            # Calculate premium/discount
            premium_discount = self.calculate_premium_discount(target_metrics, peer_median)

            # Calculate fair value range
            valid_implied = [v for v in implied_values.values() if v > 0]

            if valid_implied:
                fair_value_low = float(np.percentile(valid_implied, 25))
                fair_value_mid = float(np.median(valid_implied))
                fair_value_high = float(np.percentile(valid_implied, 75))
            else:
                fair_value_low = fair_value_mid = fair_value_high = current_price

            # Calculate upside
            upside = (fair_value_mid - current_price) / current_price if current_price > 0 else 0
            undervalued = fair_value_mid > current_price

            # Calculate confidence
            confidence = self._calculate_confidence(peer_metrics, implied_values, errors, warnings)

            return ComparableResult(
                ticker=self.ticker,
                current_price=current_price,
                target_metrics=target_metrics,
                peer_count=len(peer_metrics),
                peer_metrics=peer_metrics,
                peer_mean=peer_mean,
                peer_median=peer_median,
                implied_values=implied_values,
                fair_value_low=fair_value_low,
                fair_value_mid=fair_value_mid,
                fair_value_high=fair_value_high,
                premium_discount=premium_discount,
                upside_potential=upside,
                undervalued=undervalued,
                confidence=confidence,
                errors=errors,
                warnings=warnings,
            )

        except Exception as e:
            logger.error(f"Comparable analysis failed for {self.ticker}: {e}")
            errors.append(str(e))
            return self._create_error_result(errors, 0)

    def _create_error_result(self, errors: list[str], current_price: float) -> ComparableResult:
        """Create result for error cases."""
        return ComparableResult(
            ticker=self.ticker, current_price=current_price, confidence=0, errors=errors
        )

    def _calculate_confidence(
        self,
        peer_metrics: list[PeerMetrics],
        implied_values: dict[str, float],
        errors: list[str],
        warnings: list[str],
    ) -> float:
        """Calculate confidence score."""
        confidence = 100.0

        # Reduce for errors/warnings
        confidence -= len(errors) * 20
        confidence -= len(warnings) * 5

        # Reduce for few peers
        if len(peer_metrics) < 5:
            confidence -= (5 - len(peer_metrics)) * 10

        # Reduce for limited implied values
        if len(implied_values) < 3:
            confidence -= (3 - len(implied_values)) * 10

        # Reduce for high variance in implied values
        if len(implied_values) >= 2:
            values = list(implied_values.values())
            cv = np.std(values) / np.mean(values) if np.mean(values) > 0 else 1
            if cv > 0.5:
                confidence -= 15
            elif cv > 0.3:
                confidence -= 10

        return max(min(confidence, 100), 0)


# Legacy function for backward compatibility
def comparable_analysis(ticker: str, peer_tickers: list[str]) -> dict[str, float]:
    """
    Perform comparable company analysis for a given ticker against its peers.
    Legacy function maintained for backward compatibility.

    Parameters:
    - ticker (str): The stock symbol of the company to analyze.
    - peer_tickers (List[str]): A list of stock symbols for peer companies.

    Returns:
    - Dict[str, float]: Analysis results
    """
    analysis = ComparableCompanyAnalysis(ticker, peer_tickers)
    result = analysis.analyze()

    return {
        "Target Ratios": result.target_metrics,
        "Peer Average Ratios": result.peer_mean,
        "Peer Median Ratios": result.peer_median,
        "Implied Values": result.implied_values,
        "Fair Value": result.fair_value_mid,
        "Current Price": result.current_price,
        "Undervalued": result.undervalued,
    }
