"""
Black-Litterman Portfolio Optimization

Implementation of the Black-Litterman model for portfolio construction.
Combines market equilibrium with investor views for optimal allocation.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np
import pandas as pd
from scipy import optimize

from src.utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class InvestorView:
    """
    Represents an investor's view on asset returns.

    Can be absolute (AAPL will return 10%) or relative (AAPL will outperform MSFT by 2%).
    """

    assets: list[str]  # Assets involved in the view
    weights: list[float]  # Weights for each asset (+1 for long, -1 for short in relative views)
    expected_return: float  # Expected return (annualized)
    confidence: float  # 0-1 confidence in the view (higher = more certain)
    description: str = ""


@dataclass
class PortfolioWeights:
    """Portfolio allocation result."""

    weights: dict[str, float]
    expected_return: float
    expected_volatility: float
    sharpe_ratio: float

    # Comparison to benchmark
    tracking_error: float = None
    information_ratio: float = None

    # Component breakdown
    market_weights: dict[str, float] = None
    view_contribution: dict[str, float] = None


class BlackLittermanOptimizer:
    """
    Black-Litterman portfolio optimizer.

    Combines:
    1. Market equilibrium returns (from CAPM)
    2. Investor views with confidence levels

    To produce optimal portfolio weights.
    """

    def __init__(self, risk_aversion: float = 2.5, tau: float = 0.05, risk_free_rate: float = 0.04):
        """
        Initialize optimizer.

        Args:
            risk_aversion: Risk aversion coefficient (δ)
            tau: Uncertainty in equilibrium returns (typically 0.01-0.1)
            risk_free_rate: Risk-free rate for Sharpe calculations
        """
        self.risk_aversion = risk_aversion
        self.tau = tau
        self.risk_free_rate = risk_free_rate

        self._cov_matrix: pd.DataFrame = None
        self._market_weights: dict[str, float] = None
        self._equilibrium_returns: pd.Series = None

    def fit(
        self, returns: pd.DataFrame, market_caps: dict[str, float] = None
    ) -> "BlackLittermanOptimizer":
        """
        Fit the model with historical returns and market data.

        Args:
            returns: Historical returns DataFrame (assets as columns)
            market_caps: Market capitalizations for each asset

        Returns:
            self
        """
        self._cov_matrix = returns.cov() * 252  # Annualize
        assets = returns.columns.tolist()

        # Calculate market weights
        if market_caps:
            total_cap = sum(market_caps.get(a, 1) for a in assets)
            self._market_weights = {a: market_caps.get(a, 1) / total_cap for a in assets}
        else:
            # Equal weight if no market caps
            n = len(assets)
            self._market_weights = {a: 1 / n for a in assets}

        # Calculate equilibrium returns (reverse optimization)
        # π = δ * Σ * w
        w = np.array([self._market_weights[a] for a in assets])
        sigma = self._cov_matrix.values
        pi = self.risk_aversion * sigma @ w

        self._equilibrium_returns = pd.Series(pi, index=assets)

        return self

    def optimize(
        self, views: list[InvestorView] = None, constraints: dict[str, Any] = None
    ) -> PortfolioWeights:
        """
        Optimize portfolio given views.

        Args:
            views: List of investor views (absolute or relative)
            constraints: Optional constraints (min/max weights, etc.)

        Returns:
            Optimal portfolio weights
        """
        if self._cov_matrix is None:
            raise ValueError("Model not fitted. Call fit() first.")

        assets = self._cov_matrix.columns.tolist()
        n = len(assets)
        sigma = self._cov_matrix.values

        if views is None or len(views) == 0:
            # No views - return market equilibrium weights
            return self._market_equilibrium_portfolio(assets, sigma)

        # Construct view matrices
        P, Q, omega = self._construct_view_matrices(views, assets)

        # Black-Litterman formula
        # E[R] = [(τΣ)^-1 + P'Ω^-1 P]^-1 [(τΣ)^-1 π + P'Ω^-1 Q]

        # Add regularization to handle singular matrices
        REGULARIZATION = 1e-6
        tau_sigma = self.tau * sigma
        tau_sigma_reg = tau_sigma + np.eye(n) * REGULARIZATION

        try:
            tau_sigma_inv = np.linalg.inv(tau_sigma_reg)
        except np.linalg.LinAlgError:
            logger.warning("Covariance matrix singular, using pseudo-inverse")
            tau_sigma_inv = np.linalg.pinv(tau_sigma_reg)

        # Ensure omega has positive diagonal (confidence validation)
        omega_diag = np.diag(omega)
        omega_diag = np.maximum(omega_diag, REGULARIZATION)  # Floor at small positive value
        omega = np.diag(omega_diag)

        try:
            omega_inv = np.linalg.inv(omega)
        except np.linalg.LinAlgError:
            logger.warning("Omega matrix singular, using pseudo-inverse")
            omega_inv = np.linalg.pinv(omega)

        # Posterior expected returns
        try:
            term1 = np.linalg.inv(tau_sigma_inv + P.T @ omega_inv @ P + np.eye(n) * REGULARIZATION)
        except np.linalg.LinAlgError:
            term1 = np.linalg.pinv(tau_sigma_inv + P.T @ omega_inv @ P)

        term2 = tau_sigma_inv @ self._equilibrium_returns.values + P.T @ omega_inv @ Q

        bl_returns = term1 @ term2

        # Posterior covariance
        bl_cov = sigma + term1

        # Optimize weights
        if constraints:
            weights = self._optimize_with_constraints(bl_returns, bl_cov, assets, constraints)
        else:
            # Unconstrained optimal: w* = (δΣ)^-1 * E[R]
            weights = np.linalg.inv(self.risk_aversion * bl_cov) @ bl_returns

            # Normalize to sum to 1
            if weights.sum() != 0:
                weights = weights / weights.sum()

        # Calculate portfolio metrics
        port_return = np.dot(weights, bl_returns)
        port_vol = np.sqrt(weights @ bl_cov @ weights)
        sharpe = (port_return - self.risk_free_rate) / port_vol

        # View contribution
        view_contrib = {}
        _equil_return = np.dot(weights, self._equilibrium_returns.values)
        for asset, w, bl_r, eq_r in zip(
            assets, weights, bl_returns, self._equilibrium_returns.values
        ):
            view_contrib[asset] = w * (bl_r - eq_r)

        return PortfolioWeights(
            weights={a: w for a, w in zip(assets, weights)},
            expected_return=port_return,
            expected_volatility=port_vol,
            sharpe_ratio=sharpe,
            market_weights=self._market_weights.copy(),
            view_contribution=view_contrib,
        )

    def _market_equilibrium_portfolio(
        self, assets: list[str], sigma: np.ndarray
    ) -> PortfolioWeights:
        """Return market equilibrium portfolio (no views)."""
        weights = np.array([self._market_weights[a] for a in assets])
        returns = self._equilibrium_returns.values

        port_return = np.dot(weights, returns)
        port_vol = np.sqrt(weights @ sigma @ weights)
        sharpe = (port_return - self.risk_free_rate) / port_vol

        return PortfolioWeights(
            weights=self._market_weights.copy(),
            expected_return=port_return,
            expected_volatility=port_vol,
            sharpe_ratio=sharpe,
            market_weights=self._market_weights.copy(),
            view_contribution={a: 0.0 for a in assets},
        )

    def _construct_view_matrices(
        self, views: list[InvestorView], assets: list[str]
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """
        Construct P (pick matrix), Q (view returns), and Ω (uncertainty).
        """
        k = len(views)
        n = len(assets)

        P = np.zeros((k, n))
        Q = np.zeros(k)
        omega_diag = np.zeros(k)

        for i, view in enumerate(views):
            Q[i] = view.expected_return

            # Map view weights to asset indices
            for asset, weight in zip(view.assets, view.weights):
                if asset in assets:
                    j = assets.index(asset)
                    P[i, j] = weight

            # Uncertainty based on confidence
            # Higher confidence = lower uncertainty
            # ω = (1 - confidence) * P * τΣ * P'
            view_var = P[i : i + 1] @ (self.tau * self._cov_matrix.values) @ P[i : i + 1].T
            omega_diag[i] = view_var[0, 0] * (1 - view.confidence) / view.confidence

        omega = np.diag(omega_diag)

        return P, Q, omega

    def _optimize_with_constraints(
        self,
        expected_returns: np.ndarray,
        cov_matrix: np.ndarray,
        assets: list[str],
        constraints: dict[str, Any],
    ) -> np.ndarray:
        """Optimize with constraints using scipy."""
        n = len(assets)

        # Objective: maximize Sharpe ratio (or minimize negative Sharpe)
        def neg_sharpe(w):
            port_ret = np.dot(w, expected_returns)
            port_vol = np.sqrt(w @ cov_matrix @ w)
            return -(port_ret - self.risk_free_rate) / port_vol

        # Constraints
        cons = [{"type": "eq", "fun": lambda w: np.sum(w) - 1}]  # Weights sum to 1

        # Bounds
        min_weight = constraints.get("min_weight", 0.0)
        max_weight = constraints.get("max_weight", 1.0)
        bounds = [(min_weight, max_weight) for _ in range(n)]

        # Individual asset constraints
        if "asset_bounds" in constraints:
            for asset, (lb, ub) in constraints["asset_bounds"].items():
                if asset in assets:
                    idx = assets.index(asset)
                    bounds[idx] = (lb, ub)

        # Sector constraints would go here

        # Initial guess: equal weight
        w0 = np.ones(n) / n

        result = optimize.minimize(neg_sharpe, w0, method="SLSQP", bounds=bounds, constraints=cons)

        return result.x


class ViewGenerator:
    """
    Generates investment views from various inputs.
    """

    @staticmethod
    def from_analyst_targets(
        current_prices: dict[str, float],
        target_prices: dict[str, float],
        confidences: dict[str, float] = None,
    ) -> list[InvestorView]:
        """
        Generate views from analyst price targets.

        Args:
            current_prices: Current stock prices
            target_prices: 12-month price targets
            confidences: Confidence in each target (0-1)

        Returns:
            List of absolute views
        """
        views = []

        for ticker, target in target_prices.items():
            if ticker in current_prices:
                current = current_prices[ticker]
                expected_return = target / current - 1

                confidence = 0.5  # Default moderate confidence
                if confidences and ticker in confidences:
                    confidence = confidences[ticker]

                views.append(
                    InvestorView(
                        assets=[ticker],
                        weights=[1.0],
                        expected_return=expected_return,
                        confidence=confidence,
                        description=f"{ticker}: Target ${target:.2f} ({expected_return:+.1%})",
                    )
                )

        return views

    @staticmethod
    def relative_view(
        outperformer: str, underperformer: str, spread: float, confidence: float = 0.6
    ) -> InvestorView:
        """
        Create a relative view (A will outperform B by X%).

        Args:
            outperformer: Ticker expected to outperform
            underperformer: Ticker expected to underperform
            spread: Expected return spread
            confidence: Confidence level

        Returns:
            Relative InvestorView
        """
        return InvestorView(
            assets=[outperformer, underperformer],
            weights=[1.0, -1.0],  # Long outperformer, short underperformer
            expected_return=spread,
            confidence=confidence,
            description=f"{outperformer} to outperform {underperformer} by {spread:.1%}",
        )

    @staticmethod
    def sector_view(
        sector_tickers: list[str], expected_return: float, confidence: float = 0.5
    ) -> InvestorView:
        """
        Create a sector-wide view.

        Args:
            sector_tickers: Tickers in the sector
            expected_return: Expected sector return
            confidence: Confidence level

        Returns:
            Sector InvestorView
        """
        n = len(sector_tickers)
        weights = [1.0 / n for _ in range(n)]  # Equal weight within sector

        return InvestorView(
            assets=sector_tickers,
            weights=weights,
            expected_return=expected_return,
            confidence=confidence,
            description=f"Sector view: {expected_return:+.1%} expected return",
        )


# ============================================================================
# MACRO VIEW GENERATOR
# ============================================================================


class MacroViewGenerator:
    """
    Auto-generates Black-Litterman views from macro-economic signals.

    Translates yield curve state, inflation regime, and rate path signals
    into concrete InvestorView objects that can be fed directly into
    BlackLittermanOptimizer.optimize().

    This bridges the gap between MacroDataService intelligence and
    portfolio construction — previously macro data only flowed to the
    dashboard, not to the financial models.
    """

    # ── Sector ETF / ticker proxies used in generated views ──────────
    SECTOR_PROXIES: dict[str, list[str]] = {
        "financials": ["JPM", "BAC", "GS", "MS", "C"],
        "technology": ["AAPL", "MSFT", "GOOGL", "NVDA", "META"],
        "healthcare": ["JNJ", "UNH", "PFE", "ABBV", "MRK"],
        "consumer_staples": ["PG", "KO", "PEP", "WMT", "COST"],
        "utilities": ["NEE", "DUK", "SO", "D", "AEP"],
        "energy": ["XOM", "CVX", "COP", "SLB", "EOG"],
        "real_estate": ["AMT", "PLD", "CCI", "EQIX", "SPG"],
        "materials": ["LIN", "APD", "SHW", "ECL", "NEM"],
        "industrials": ["CAT", "DE", "UNP", "HON", "GE"],
        "consumer_discretionary": ["AMZN", "TSLA", "HD", "MCD", "NKE"],
    }

    @classmethod
    def create_macro_views(
        cls,
        macro_snapshot: dict[str, float],
        *,
        available_assets: list[str] | None = None,
    ) -> list[InvestorView]:
        """
        Generate BL views from a macro data snapshot.

        The snapshot is the dict returned by
        ``MacroDataService.get_macro_snapshot()`` with keys like
        ``yield_spread``, ``inflation``, ``fed_rate``, ``vix``,
        ``credit_spread``, ``recession_probability``.

        Args:
            macro_snapshot: Current macro indicators dict.
            available_assets: If provided, only generate views that
                reference assets in this list.  Otherwise all sector
                proxies may be used.

        Returns:
            List of InvestorView objects ready for BL optimisation.
        """
        views: list[InvestorView] = []

        views.extend(cls._yield_curve_views(macro_snapshot, available_assets))
        views.extend(cls._inflation_views(macro_snapshot, available_assets))
        views.extend(cls._rate_path_views(macro_snapshot, available_assets))
        views.extend(cls._risk_sentiment_views(macro_snapshot, available_assets))

        return views

    # ── Private helpers ───────────────────────────────────────────────

    @classmethod
    def _filter_assets(cls, sector: str, available: list[str] | None) -> list[str]:
        """Return proxy tickers for *sector*, filtered to *available*."""
        tickers = cls.SECTOR_PROXIES.get(sector, [])
        if available is not None:
            tickers = [t for t in tickers if t in available]
        return tickers

    @classmethod
    def _sector_view(
        cls,
        sector: str,
        expected_return: float,
        confidence: float,
        description: str,
        available: list[str] | None,
    ) -> InvestorView | None:
        """Build an equal-weighted sector view; returns None if no assets match."""
        tickers = cls._filter_assets(sector, available)
        if not tickers:
            return None
        n = len(tickers)
        return InvestorView(
            assets=tickers,
            weights=[1.0 / n] * n,
            expected_return=expected_return,
            confidence=confidence,
            description=description,
        )

    @classmethod
    def _relative_sector_view(
        cls,
        long_sector: str,
        short_sector: str,
        spread: float,
        confidence: float,
        description: str,
        available: list[str] | None,
    ) -> InvestorView | None:
        """Build a relative (long/short) sector view."""
        long_tickers = cls._filter_assets(long_sector, available)
        short_tickers = cls._filter_assets(short_sector, available)
        if not long_tickers or not short_tickers:
            return None
        n_long = len(long_tickers)
        n_short = len(short_tickers)
        assets = long_tickers + short_tickers
        weights = [1.0 / n_long] * n_long + [-1.0 / n_short] * n_short
        return InvestorView(
            assets=assets,
            weights=weights,
            expected_return=spread,
            confidence=confidence,
            description=description,
        )

    # ── View generators by macro theme ────────────────────────────────

    @classmethod
    def _yield_curve_views(
        cls,
        snap: dict[str, float],
        available: list[str] | None,
    ) -> list[InvestorView]:
        """Views driven by yield-curve slope (T10Y2Y)."""
        views: list[InvestorView] = []
        spread = snap.get("yield_spread", 0.5)

        if spread < 0:
            # Inverted curve → recession risk → defensives > cyclicals
            v = cls._relative_sector_view(
                "healthcare",
                "consumer_discretionary",
                spread=0.04,
                confidence=0.65,
                description=f"Inverted curve ({spread:.2f}%): healthcare > discretionary",
                available=available,
            )
            if v:
                views.append(v)

            v = cls._sector_view(
                "consumer_staples",
                0.06,
                0.60,
                f"Inverted curve ({spread:.2f}%): overweight staples",
                available,
            )
            if v:
                views.append(v)

        elif spread > 1.5:
            # Steep curve → economic expansion → cyclicals, banks benefit
            v = cls._relative_sector_view(
                "financials",
                "utilities",
                spread=0.05,
                confidence=0.60,
                description=f"Steep curve ({spread:.2f}%): financials > utilities",
                available=available,
            )
            if v:
                views.append(v)

            v = cls._sector_view(
                "industrials",
                0.07,
                0.55,
                f"Steep curve ({spread:.2f}%): overweight industrials",
                available,
            )
            if v:
                views.append(v)

        return views

    @classmethod
    def _inflation_views(
        cls,
        snap: dict[str, float],
        available: list[str] | None,
    ) -> list[InvestorView]:
        """Views driven by CPI inflation rate."""
        views: list[InvestorView] = []
        inflation = snap.get("inflation", 2.5)

        if inflation > 4.0:
            # High inflation → energy, materials outperform; tech underperforms
            v = cls._relative_sector_view(
                "energy",
                "technology",
                spread=0.05,
                confidence=0.60,
                description=f"High inflation ({inflation:.1f}%): energy > tech",
                available=available,
            )
            if v:
                views.append(v)

            v = cls._sector_view(
                "materials",
                0.06,
                0.55,
                f"High inflation ({inflation:.1f}%): overweight materials",
                available,
            )
            if v:
                views.append(v)

        elif inflation < 1.5:
            # Low inflation / disinflation → growth + long-duration wins
            v = cls._relative_sector_view(
                "technology",
                "energy",
                spread=0.04,
                confidence=0.55,
                description=f"Low inflation ({inflation:.1f}%): tech > energy",
                available=available,
            )
            if v:
                views.append(v)

        return views

    @classmethod
    def _rate_path_views(
        cls,
        snap: dict[str, float],
        available: list[str] | None,
    ) -> list[InvestorView]:
        """Views driven by fed funds rate level."""
        views: list[InvestorView] = []
        fed_rate = snap.get("fed_rate", 4.0)

        if fed_rate > 5.0:
            # Very high rates → banks benefit from NIM; REITs hurt
            v = cls._relative_sector_view(
                "financials",
                "real_estate",
                spread=0.05,
                confidence=0.60,
                description=f"High fed rate ({fed_rate:.2f}%): financials > REITs",
                available=available,
            )
            if v:
                views.append(v)

        elif fed_rate < 2.0:
            # Very low rates → REITs and growth benefit
            v = cls._relative_sector_view(
                "real_estate",
                "financials",
                spread=0.04,
                confidence=0.55,
                description=f"Low fed rate ({fed_rate:.2f}%): REITs > financials",
                available=available,
            )
            if v:
                views.append(v)

            v = cls._sector_view(
                "technology",
                0.08,
                0.55,
                f"Low fed rate ({fed_rate:.2f}%): overweight growth/tech",
                available,
            )
            if v:
                views.append(v)

        return views

    @classmethod
    def _risk_sentiment_views(
        cls,
        snap: dict[str, float],
        available: list[str] | None,
    ) -> list[InvestorView]:
        """Views driven by VIX / credit spread / recession probability."""
        views: list[InvestorView] = []
        vix = snap.get("vix", 20.0)
        credit_spread = snap.get("credit_spread", 4.0)
        recession_prob = snap.get("recession_probability", 20)

        if vix > 30 or recession_prob > 50:
            # Crisis / high-fear environment → defensives
            v = cls._relative_sector_view(
                "healthcare",
                "technology",
                spread=0.04,
                confidence=0.60,
                description=f"High fear (VIX={vix:.0f}, P(rec)={recession_prob:.0f}%): "
                "healthcare > tech",
                available=available,
            )
            if v:
                views.append(v)

            v = cls._sector_view(
                "utilities",
                0.05,
                0.55,
                f"High fear (VIX={vix:.0f}): overweight utilities",
                available,
            )
            if v:
                views.append(v)

        elif vix < 15 and credit_spread < 3.5 and recession_prob < 15:
            # Calm, risk-on → cyclicals, small-cap tilt
            v = cls._relative_sector_view(
                "consumer_discretionary",
                "utilities",
                spread=0.04,
                confidence=0.55,
                description=f"Risk-on (VIX={vix:.0f}): discretionary > utilities",
                available=available,
            )
            if v:
                views.append(v)

        return views


# ============================================================================
# SMOLAGENTS TOOLS
# ============================================================================

from smolagents import tool


@tool
def optimize_portfolio_black_litterman(
    tickers: list[str], views_data: list[dict[str, Any]] = None, years: int = 3
) -> str:
    """
    Optimize a portfolio using the Black-Litterman model.

    Args:
        tickers: List of stock tickers to include
        views_data: List of views, each dict with keys:
                   - 'ticker': asset ticker
                   - 'expected_return': expected annual return (e.g., 0.10 for 10%)
                   - 'confidence': 0-1 confidence level
        years: Years of historical data for covariance estimation

    Returns:
        Optimal portfolio allocation
    """
    import yfinance as yf

    end_date = datetime.now(UTC)
    start_date = end_date - timedelta(days=years * 365)

    # Download data
    data = yf.download(tickers, start=start_date, end=end_date, progress=False)

    if data.empty:
        return "Error: Could not download price data"

    # Handle multi-level columns
    if isinstance(data.columns, pd.MultiIndex):
        prices = data["Close"]
    else:
        prices = data[["Close"]]

    returns = prices.pct_change().dropna()

    # Get market caps for weighting
    market_caps = {}
    for ticker in tickers:
        try:
            stock = yf.Ticker(ticker)
            cap = stock.info.get("marketCap", 1e10)
            market_caps[ticker] = cap
        except Exception:
            market_caps[ticker] = 1e10  # Default

    # Create views
    views = []
    if views_data:
        for v in views_data:
            views.append(
                InvestorView(
                    assets=[v["ticker"]],
                    weights=[1.0],
                    expected_return=v["expected_return"],
                    confidence=v.get("confidence", 0.5),
                    description=f"{v['ticker']}: {v['expected_return']:+.1%}",
                )
            )

    # Optimize
    optimizer = BlackLittermanOptimizer()
    optimizer.fit(returns, market_caps)
    result = optimizer.optimize(views)

    # Format output
    lines = [
        "# Black-Litterman Portfolio Optimization",
        "",
        "## Optimal Weights",
        "| Asset | Weight | Market Weight | View Impact |",
        "|-------|--------|---------------|-------------|",
    ]

    for asset in sorted(result.weights.keys()):
        w = result.weights[asset]
        mw = result.market_weights.get(asset, 0)
        vc = result.view_contribution.get(asset, 0)
        lines.append(f"| {asset} | {w:.1%} | {mw:.1%} | {vc:+.2%} |")

    lines.extend(
        [
            "",
            "## Portfolio Metrics",
            f"- Expected Return: {result.expected_return:.2%}",
            f"- Expected Volatility: {result.expected_volatility:.2%}",
            f"- Sharpe Ratio: {result.sharpe_ratio:.2f}",
            "",
            "## Views Applied",
        ]
    )

    if views:
        for view in views:
            lines.append(f"- {view.description} (confidence: {view.confidence:.0%})")
    else:
        lines.append("- No views applied (market equilibrium)")

    return "\n".join(lines)


@tool
def create_relative_view_portfolio(
    long_tickers: list[str],
    short_tickers: list[str],
    spread: float = 0.05,
    confidence: float = 0.6,
    years: int = 3,
) -> str:
    """
    Create a portfolio based on relative views (longs outperform shorts).

    Args:
        long_tickers: Tickers expected to outperform
        short_tickers: Tickers expected to underperform
        spread: Expected outperformance spread (e.g., 0.05 for 5%)
        confidence: Confidence in the view (0-1)
        years: Years of historical data

    Returns:
        Long-short portfolio allocation
    """
    import yfinance as yf

    all_tickers = long_tickers + short_tickers

    end_date = datetime.now(UTC)
    start_date = end_date - timedelta(days=years * 365)

    data = yf.download(all_tickers, start=start_date, end=end_date, progress=False)

    if data.empty:
        return "Error: Could not download price data"

    if isinstance(data.columns, pd.MultiIndex):
        returns = data["Close"].pct_change().dropna()
    else:
        returns = data[["Close"]].pct_change().dropna()

    # Create relative views
    views = []
    for long_t in long_tickers:
        for short_t in short_tickers:
            views.append(
                ViewGenerator.relative_view(
                    outperformer=long_t,
                    underperformer=short_t,
                    spread=spread,
                    confidence=confidence,
                )
            )

    # Optimize
    optimizer = BlackLittermanOptimizer()
    optimizer.fit(returns)
    result = optimizer.optimize(views)

    # Format output
    lines = [
        "# Relative View Portfolio (Long-Short)",
        "",
        f"**Expected Spread:** {spread:.1%}",
        f"**Confidence:** {confidence:.0%}",
        "",
        "## Long Positions",
        "| Asset | Weight |",
        "|-------|--------|",
    ]

    for t in long_tickers:
        if t in result.weights:
            lines.append(f"| {t} | {result.weights[t]:.1%} |")

    lines.extend(["", "## Short Positions", "| Asset | Weight |", "|-------|--------|"])

    for t in short_tickers:
        if t in result.weights:
            lines.append(f"| {t} | {result.weights[t]:.1%} |")

    lines.extend(
        [
            "",
            "## Portfolio Metrics",
            f"- Expected Return: {result.expected_return:.2%}",
            f"- Expected Volatility: {result.expected_volatility:.2%}",
            f"- Sharpe Ratio: {result.sharpe_ratio:.2f}",
        ]
    )

    return "\n".join(lines)


@tool
def optimize_with_macro_views(
    tickers: list[str],
    macro_snapshot: dict[str, float] = None,
    years: int = 3,
) -> str:
    """
    Optimize a portfolio using Black-Litterman with auto-generated macro views.

    Fetches macro data (or uses provided snapshot), translates economic signals
    into sector views, and produces an optimal allocation.

    Args:
        tickers: Stock tickers to include in the portfolio
        macro_snapshot: Optional macro snapshot dict with keys like yield_spread,
                       inflation, fed_rate, vix, credit_spread, recession_probability.
                       If None, a default snapshot is used.
        years: Years of historical data for covariance estimation

    Returns:
        Portfolio allocation with macro-driven tilts
    """
    import yfinance as yf

    end_date = datetime.now(UTC)
    start_date = end_date - timedelta(days=years * 365)

    data = yf.download(tickers, start=start_date, end=end_date, progress=False)
    if data.empty:
        return "Error: Could not download price data"

    if isinstance(data.columns, pd.MultiIndex):
        prices = data["Close"]
    else:
        prices = data[["Close"]]

    returns = prices.pct_change().dropna()

    # Default snapshot if none provided
    if macro_snapshot is None:
        macro_snapshot = {
            "yield_spread": 0.5,
            "inflation": 3.0,
            "fed_rate": 4.5,
            "vix": 20.0,
            "credit_spread": 4.0,
            "recession_probability": 25,
        }

    # Generate macro views filtered to available tickers
    views = MacroViewGenerator.create_macro_views(macro_snapshot, available_assets=tickers)

    # Optimise
    optimizer = BlackLittermanOptimizer()
    optimizer.fit(returns)
    result = optimizer.optimize(views if views else None)

    # Format
    lines = [
        "# Black-Litterman Portfolio — Macro-Driven Views",
        "",
        "## Macro Snapshot",
    ]
    for k, v in sorted(macro_snapshot.items()):
        lines.append(f"- **{k}**: {v}")

    lines.extend(
        [
            "",
            f"## Views Generated: {len(views)}",
        ]
    )
    for view in views:
        lines.append(f"- {view.description} (conf: {view.confidence:.0%})")

    lines.extend(
        [
            "",
            "## Optimal Weights",
            "| Asset | Weight | Market Wt | View Impact |",
            "|-------|--------|-----------|-------------|",
        ]
    )
    for asset in sorted(result.weights.keys()):
        w = result.weights[asset]
        mw = result.market_weights.get(asset, 0)
        vc = result.view_contribution.get(asset, 0)
        lines.append(f"| {asset} | {w:.1%} | {mw:.1%} | {vc:+.2%} |")

    lines.extend(
        [
            "",
            "## Portfolio Metrics",
            f"- Expected Return: {result.expected_return:.2%}",
            f"- Expected Volatility: {result.expected_volatility:.2%}",
            f"- Sharpe Ratio: {result.sharpe_ratio:.2f}",
        ]
    )

    return "\n".join(lines)


@tool
def explain_black_litterman() -> str:
    """
    Explain the Black-Litterman model and how to use it.

    Returns:
        Educational explanation of Black-Litterman
    """
    return """
# Black-Litterman Model Guide

## What is Black-Litterman?

The Black-Litterman model is a sophisticated portfolio optimization framework that combines:
1. **Market Equilibrium** - What the market "thinks" based on current prices
2. **Investor Views** - Your own forecasts and opinions

This solves key problems with traditional mean-variance optimization:
- Reduces sensitivity to input assumptions
- Produces more stable, intuitive portfolios
- Allows incorporation of qualitative views

## Key Concepts

### 1. Market Equilibrium Returns
Starting point is "implied returns" - what expected returns must be for current market cap weights to be optimal.

### 2. Views
You can express views as:
- **Absolute**: "AAPL will return 15%"
- **Relative**: "AAPL will outperform MSFT by 3%"

### 3. Confidence
Each view has a confidence level (0-1):
- Higher confidence → Portfolio tilts more toward your view
- Lower confidence → Portfolio stays closer to market equilibrium

## Parameters

- **Risk Aversion (δ)**: Higher = more conservative (typical: 2-4)
- **Tau (τ)**: Uncertainty in equilibrium (typical: 0.01-0.1)
- **Omega (Ω)**: Uncertainty in your views (derived from confidence)

## Example Usage

```python
views = [
    # Absolute: Tech will return 12%
    InvestorView(assets=['AAPL'], weights=[1.0], expected_return=0.12, confidence=0.7),

    # Relative: AAPL outperforms MSFT by 3%
    InvestorView(assets=['AAPL', 'MSFT'], weights=[1.0, -1.0], expected_return=0.03, confidence=0.6)
]

optimizer = BlackLittermanOptimizer()
optimizer.fit(returns, market_caps)
result = optimizer.optimize(views)
```

## Best Practices

1. **Start with equilibrium** - Run without views first to understand baseline
2. **Few strong views** - Better than many weak views
3. **Appropriate confidence** - Don't be overconfident (50-70% typical)
4. **Relative views often better** - More robust than absolute predictions
5. **Combine with constraints** - Add min/max weights for practical portfolios

## Advantages Over Mean-Variance

| Aspect | Mean-Variance | Black-Litterman |
|--------|---------------|-----------------|
| Input sensitivity | High | Low |
| Extreme weights | Common | Rare |
| Starting point | Historical returns | Market equilibrium |
| Views | Implicit | Explicit |
| Practical portfolios | Often unrealistic | More realistic |
"""
