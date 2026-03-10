"""
Monte Carlo Simulation for Portfolio Valuation

Uses stochastic modeling to generate price path distributions
and estimate probability-weighted outcomes for stocks and portfolios.
"""

import logging
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
import yfinance as yf
from scipy import stats

logger = logging.getLogger(__name__)


@dataclass
class MonteCarloResult:
    """Monte Carlo simulation result."""

    ticker: str
    current_price: float

    # Simulation parameters
    num_simulations: int
    time_horizon_days: int
    expected_return: float
    volatility: float

    # Probability distribution
    mean_price: float
    median_price: float
    std_dev: float
    min_price: float
    max_price: float

    # Percentiles
    percentile_5: float  # 5th percentile (95% VaR)
    percentile_25: float  # 25th percentile
    percentile_75: float  # 75th percentile
    percentile_95: float  # 95th percentile

    # Risk metrics
    probability_loss: float  # P(final < current)
    probability_gain_10: float  # P(gain > 10%)
    probability_gain_20: float  # P(gain > 20%)
    expected_shortfall: float  # CVaR at 5%

    # Price paths for visualization (sample)
    sample_paths: list[list[float]] = field(default_factory=list)
    final_prices: list[float] = field(default_factory=list)

    # Confidence
    confidence: float = 0.0
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ticker": self.ticker,
            "current_price": self.current_price,
            "num_simulations": self.num_simulations,
            "time_horizon_days": self.time_horizon_days,
            "expected_return": self.expected_return,
            "volatility": self.volatility,
            "mean_price": self.mean_price,
            "median_price": self.median_price,
            "std_dev": self.std_dev,
            "min_price": self.min_price,
            "max_price": self.max_price,
            "percentile_5": self.percentile_5,
            "percentile_25": self.percentile_25,
            "percentile_75": self.percentile_75,
            "percentile_95": self.percentile_95,
            "probability_loss": self.probability_loss,
            "probability_gain_10": self.probability_gain_10,
            "probability_gain_20": self.probability_gain_20,
            "expected_shortfall": self.expected_shortfall,
            "confidence": self.confidence,
            "errors": self.errors,
        }


@dataclass
class PortfolioMonteCarloResult:
    """Monte Carlo result for a portfolio."""

    portfolio: dict[str, float]  # ticker -> weight
    initial_value: float

    # Simulation parameters
    num_simulations: int
    time_horizon_days: int

    # Portfolio metrics
    mean_value: float
    median_value: float
    std_dev: float
    min_value: float
    max_value: float

    # Risk metrics
    var_95: float
    var_99: float
    cvar_95: float
    probability_loss: float
    max_drawdown_avg: float

    # Percentiles
    percentiles: dict[int, float] = field(default_factory=dict)

    # Sample paths
    sample_paths: list[list[float]] = field(default_factory=list)

    confidence: float = 0.0
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "portfolio": self.portfolio,
            "initial_value": self.initial_value,
            "num_simulations": self.num_simulations,
            "time_horizon_days": self.time_horizon_days,
            "mean_value": self.mean_value,
            "median_value": self.median_value,
            "std_dev": self.std_dev,
            "var_95": self.var_95,
            "var_99": self.var_99,
            "cvar_95": self.cvar_95,
            "probability_loss": self.probability_loss,
            "max_drawdown_avg": self.max_drawdown_avg,
            "percentiles": self.percentiles,
            "confidence": self.confidence,
            "errors": self.errors,
        }


class MonteCarloSimulation:
    """
    Monte Carlo simulation for stock price forecasting.

    Uses Geometric Brownian Motion (GBM) to model price paths:
    dS = μS dt + σS dW

    Discretized as:
    S(t+1) = S(t) * exp((μ - 0.5*σ²)Δt + σ*√Δt*Z)

    Where:
        - S = Stock price
        - μ = Expected return (drift)
        - σ = Volatility
        - W = Wiener process
        - Z = Standard normal random variable
    """

    # Default parameters
    DEFAULT_SIMULATIONS = 10000
    DEFAULT_TIME_HORIZON = 252  # Trading days in a year
    TRADING_DAYS_PER_YEAR = 252

    # VIX scaling constants
    VIX_LONG_TERM_MEDIAN = 18.0  # Historical median (1990-present)
    VIX_SCALING_CAP = 2.5  # Max multiplier to avoid extreme explosion
    RECESSION_DRIFT_PENALTY = 0.5  # Halve drift when P(recession) ≈ 100%

    def __init__(
        self,
        ticker: str = None,
        initial_investment: float = None,
        expected_return: float = None,
        volatility: float = None,
        time_horizon: int = DEFAULT_TIME_HORIZON,
        num_simulations: int = DEFAULT_SIMULATIONS,
        macro_service: object | None = None,
    ):
        """
        Initialize Monte Carlo simulation.

        Args:
            ticker: Stock ticker symbol (if provided, fetches data automatically)
            initial_investment: Starting investment/price
            expected_return: Annual expected return (decimal)
            volatility: Annual volatility (decimal)
            time_horizon: Number of trading days to simulate
            num_simulations: Number of simulation paths
            macro_service: Optional MacroDataService for VIX scaling
                and recession-aware drift adjustment.
        """
        self.ticker = ticker
        self.initial_investment = initial_investment
        self.expected_return = expected_return
        self.volatility = volatility
        self.time_horizon = time_horizon
        self.num_simulations = num_simulations
        self._stock = None
        self._macro = macro_service

    def _get_stock(self) -> yf.Ticker:
        """Get yfinance Ticker object."""
        if self._stock is None and self.ticker:
            self._stock = yf.Ticker(self.ticker)
        return self._stock

    def fetch_stock_parameters(self) -> tuple[float, float, float]:
        """
        Fetch stock price and calculate historical volatility and return.

        Uses yfinance as primary source with DataProviderRouter fallback
        for resilience (4-level failover: FMP → Polygon → Tiingo → yfinance).

        Returns:
            Tuple of (current_price, expected_return, volatility)
        """
        if not self.ticker:
            raise ValueError("Ticker required to fetch stock parameters")

        # Try yfinance first (original path)
        try:
            return self._fetch_via_yfinance()
        except Exception as yf_err:
            logger.warning(
                "yfinance fetch failed for %s: %s — falling back to DataProviderRouter",
                self.ticker,
                yf_err,
            )

        # Fallback: use DataProviderRouter (FMP → Polygon → Tiingo → yfinance)
        try:
            return self._fetch_via_provider_router()
        except Exception as router_err:
            logger.error(
                "DataProviderRouter fallback also failed for %s: %s",
                self.ticker,
                router_err,
            )
            raise ValueError(f"No historical data available for {self.ticker}") from router_err

    def _fetch_via_yfinance(self) -> tuple[float, float, float]:
        """Fetch parameters directly from yfinance."""
        stock = self._get_stock()

        # Get historical data
        hist = stock.history(period="2y")

        if hist.empty or len(hist) < 252:
            # Try shorter period
            hist = stock.history(period="1y")

        if hist.empty:
            raise ValueError(f"yfinance returned no data for {self.ticker}")

        return self._compute_params_from_series(hist["Close"])

    def _fetch_via_provider_router(self) -> tuple[float, float, float]:
        """Fetch parameters via the 4-level DataProviderRouter failover chain."""
        from src.services.data_provider_router import DataProviderRouter

        router = DataProviderRouter()
        data = router.get_price_history(self.ticker, period="2y", interval="1d")

        if data.get("error"):
            # Try shorter period
            data = router.get_price_history(self.ticker, period="1y", interval="1d")

        # DataProviderRouter returns {"prices": [...], "dates": [...], "volumes": [...]}
        prices = data.get("prices")
        if data.get("error") or not prices:
            raise ValueError(f"DataProviderRouter returned no data for {self.ticker}")

        close_prices = [float(p) for p in prices if p is not None]
        if len(close_prices) < 20:
            raise ValueError(
                f"Insufficient data points ({len(close_prices)}) from provider for {self.ticker}"
            )

        series = pd.Series(close_prices)
        return self._compute_params_from_series(series)

    def _compute_params_from_series(self, close_series: pd.Series) -> tuple[float, float, float]:
        """Compute (current_price, expected_return, volatility) from a price series."""
        current_price = float(close_series.iloc[-1])

        # Calculate daily returns
        daily_returns = close_series.pct_change().dropna()

        # Annualized volatility
        volatility = float(daily_returns.std() * np.sqrt(self.TRADING_DAYS_PER_YEAR))

        # Annualized expected return (historical)
        # Use geometric mean for more accurate long-term estimate
        total_return = (close_series.iloc[-1] / close_series.iloc[0]) - 1
        years = len(close_series) / self.TRADING_DAYS_PER_YEAR
        expected_return = (1 + total_return) ** (1 / years) - 1 if years > 0 else 0.0

        return current_price, expected_return, volatility

    # ── Macro adjustments ─────────────────────────────────────────────────

    def _vix_vol_multiplier(self) -> float:
        """Scale volatility by current VIX relative to its long-term median.

        Returns 1.0 (no scaling) when macro_service is unavailable.
        """
        if self._macro is None:
            return 1.0
        try:
            vix = self._macro.get_vix()  # type: ignore[union-attr]
            if vix is None or vix <= 0:
                return 1.0
            ratio = vix / self.VIX_LONG_TERM_MEDIAN
            multiplier = min(ratio, self.VIX_SCALING_CAP)
            logger.info(
                "VIX scaling: VIX=%.1f, median=%.1f → vol multiplier=%.2f",
                vix,
                self.VIX_LONG_TERM_MEDIAN,
                multiplier,
            )
            return multiplier
        except Exception as exc:
            logger.debug("VIX scaling skipped: %s", exc)
            return 1.0

    def _recession_drift_factor(self) -> float:
        """Reduce expected return when recession probability is elevated.

        Returns a factor in [1 - RECESSION_DRIFT_PENALTY, 1.0].
        For example, if P(recession) = 0.80 and penalty = 0.5,
        the factor is 1 - 0.5 × 0.80 = 0.60  (drift reduced by 40%).
        """
        if self._macro is None:
            return 1.0
        try:
            prob = self._macro.get_recession_probability()  # type: ignore[union-attr]
            if prob is None or prob <= 0:
                return 1.0
            # Service returns 0-100 scale; convert to 0-1 for math
            if prob > 1.0:
                prob = prob / 100.0
            prob = min(prob, 1.0)
            factor = 1.0 - self.RECESSION_DRIFT_PENALTY * prob
            logger.info(
                "Recession drift adjustment: P(recession)=%.2f → drift factor=%.2f", prob, factor
            )
            return factor
        except Exception as exc:
            logger.debug("Recession drift adjustment skipped: %s", exc)
            return 1.0

    # ── Simulation ───────────────────────────────────────────────────────

    def run_simulation(self, use_antithetic: bool = True) -> np.ndarray:
        """
        Run Monte Carlo simulation using Geometric Brownian Motion.

        When a ``macro_service`` is available the simulation becomes
        regime-aware:

        * **VIX-scaled volatility**: σ_adj = σ_hist × (VIX / VIX_median),
          capped at ``VIX_SCALING_CAP`` to prevent extreme explosion.
        * **Recession-adjusted drift**: μ_adj = μ_hist × (1 - penalty × P_recession),
          so expected return is dampened when macro signals are bearish.

        Both adjustments fall back silently to neutral (×1.0) on failure.

        Args:
            use_antithetic: Use antithetic variates for variance reduction

        Returns:
            Array of simulated price paths (num_simulations x time_horizon+1)
        """
        # Ensure we have parameters
        if self.ticker and (
            self.initial_investment is None
            or self.expected_return is None
            or self.volatility is None
        ):
            current_price, exp_return, vol = self.fetch_stock_parameters()
            self.initial_investment = self.initial_investment or current_price
            self.expected_return = self.expected_return or exp_return
            self.volatility = self.volatility or vol

        # Apply macro adjustments
        adj_vol = self.volatility * self._vix_vol_multiplier()
        adj_return = self.expected_return * self._recession_drift_factor()

        # Daily parameters
        dt = 1 / self.TRADING_DAYS_PER_YEAR
        drift = (adj_return - 0.5 * adj_vol**2) * dt
        diffusion = adj_vol * np.sqrt(dt)

        # Generate random numbers
        if use_antithetic:
            # Antithetic variates for variance reduction
            half_sims = self.num_simulations // 2
            z = np.random.standard_normal((half_sims, self.time_horizon))
            z = np.vstack([z, -z])  # Antithetic pairs
        else:
            z = np.random.standard_normal((self.num_simulations, self.time_horizon))

        # Calculate log returns
        log_returns = drift + diffusion * z

        # Calculate price paths
        price_paths = np.zeros((self.num_simulations, self.time_horizon + 1))
        price_paths[:, 0] = self.initial_investment

        # Cumulative sum of log returns
        price_paths[:, 1:] = self.initial_investment * np.exp(np.cumsum(log_returns, axis=1))

        return price_paths

    def calculate_statistics(self, results: np.ndarray) -> dict[str, float]:
        """
        Calculate comprehensive statistics from simulation results.

        Args:
            results: Array of final prices

        Returns:
            Dictionary of statistics
        """
        return {
            "mean": float(np.mean(results)),
            "median": float(np.median(results)),
            "std_dev": float(np.std(results)),
            "min": float(np.min(results)),
            "max": float(np.max(results)),
            "percentile_5": float(np.percentile(results, 5)),
            "percentile_25": float(np.percentile(results, 25)),
            "percentile_75": float(np.percentile(results, 75)),
            "percentile_95": float(np.percentile(results, 95)),
            "skewness": float(stats.skew(results)),
            "kurtosis": float(stats.kurtosis(results)),
        }

    def calculate_risk_metrics(self, results: np.ndarray) -> dict[str, float]:
        """
        Calculate risk metrics from simulation results.

        Args:
            results: Array of final prices

        Returns:
            Dictionary of risk metrics
        """
        initial = self.initial_investment
        returns = (results - initial) / initial

        # Probability of loss
        prob_loss = np.mean(results < initial)

        # Probability of various gains
        prob_gain_10 = np.mean(returns > 0.10)
        prob_gain_20 = np.mean(returns > 0.20)

        # Value at Risk (as price level)
        var_95 = float(np.percentile(results, 5))
        var_99 = float(np.percentile(results, 1))

        # Expected Shortfall (CVaR) - average of worst 5%
        threshold = np.percentile(results, 5)
        worst_outcomes = results[results <= threshold]
        cvar_95 = float(np.mean(worst_outcomes)) if len(worst_outcomes) > 0 else var_95

        return {
            "probability_loss": float(prob_loss),
            "probability_gain_10": float(prob_gain_10),
            "probability_gain_20": float(prob_gain_20),
            "var_95": var_95,
            "var_99": var_99,
            "expected_shortfall": cvar_95,
        }

    def simulate(self) -> MonteCarloResult:
        """
        Run full Monte Carlo simulation for a single stock.

        Returns:
            MonteCarloResult with all statistics
        """
        errors = []

        try:
            # Run simulation
            price_paths = self.run_simulation()
            final_prices = price_paths[:, -1]

            # Calculate statistics
            stats_dict = self.calculate_statistics(final_prices)
            risk_metrics = self.calculate_risk_metrics(final_prices)

            # Sample paths for visualization (10 random paths)
            sample_indices = np.random.choice(
                self.num_simulations, size=min(10, self.num_simulations), replace=False
            )
            sample_paths = [price_paths[i].tolist() for i in sample_indices]

            # Calculate confidence
            confidence = self._calculate_confidence(price_paths, stats_dict)

            return MonteCarloResult(
                ticker=self.ticker or "CUSTOM",
                current_price=self.initial_investment,
                num_simulations=self.num_simulations,
                time_horizon_days=self.time_horizon,
                expected_return=self.expected_return,
                volatility=self.volatility,
                mean_price=stats_dict["mean"],
                median_price=stats_dict["median"],
                std_dev=stats_dict["std_dev"],
                min_price=stats_dict["min"],
                max_price=stats_dict["max"],
                percentile_5=stats_dict["percentile_5"],
                percentile_25=stats_dict["percentile_25"],
                percentile_75=stats_dict["percentile_75"],
                percentile_95=stats_dict["percentile_95"],
                probability_loss=risk_metrics["probability_loss"],
                probability_gain_10=risk_metrics["probability_gain_10"],
                probability_gain_20=risk_metrics["probability_gain_20"],
                expected_shortfall=risk_metrics["expected_shortfall"],
                sample_paths=sample_paths,
                final_prices=final_prices.tolist(),
                confidence=confidence,
                errors=errors,
            )

        except Exception as e:
            logger.error(f"Monte Carlo simulation failed: {e}")
            errors.append(str(e))
            return MonteCarloResult(
                ticker=self.ticker or "CUSTOM",
                current_price=self.initial_investment or 0,
                num_simulations=self.num_simulations,
                time_horizon_days=self.time_horizon,
                expected_return=self.expected_return or 0,
                volatility=self.volatility or 0,
                mean_price=0,
                median_price=0,
                std_dev=0,
                min_price=0,
                max_price=0,
                percentile_5=0,
                percentile_25=0,
                percentile_75=0,
                percentile_95=0,
                probability_loss=0,
                probability_gain_10=0,
                probability_gain_20=0,
                expected_shortfall=0,
                confidence=0,
                errors=errors,
            )

    def _calculate_confidence(self, price_paths: np.ndarray, stats_dict: dict[str, float]) -> float:
        """Calculate confidence score for simulation."""
        confidence = 85.0  # Base confidence for Monte Carlo

        # Check convergence (standard error)
        std_error = stats_dict["std_dev"] / np.sqrt(self.num_simulations)
        relative_error = std_error / stats_dict["mean"] if stats_dict["mean"] > 0 else 1

        if relative_error > 0.05:
            confidence -= 20
        elif relative_error > 0.02:
            confidence -= 10

        # Check for extreme skewness
        if abs(stats_dict.get("skewness", 0)) > 2:
            confidence -= 10

        # Adjust for number of simulations
        if self.num_simulations < 1000:
            confidence -= 15
        elif self.num_simulations < 5000:
            confidence -= 5

        return max(confidence, 0)


class PortfolioMonteCarloSimulation:
    """
    Monte Carlo simulation for portfolio of multiple assets.

    Accounts for correlations between assets using Cholesky decomposition.
    """

    TRADING_DAYS_PER_YEAR = 252

    def __init__(
        self,
        portfolio: dict[str, float],  # ticker -> weight
        initial_value: float,
        time_horizon: int = 252,
        num_simulations: int = 10000,
    ):
        """
        Initialize portfolio Monte Carlo simulation.

        Args:
            portfolio: Dictionary of ticker -> weight
            initial_value: Total portfolio value
            time_horizon: Number of trading days
            num_simulations: Number of simulation paths
        """
        self.portfolio = portfolio
        self.initial_value = initial_value
        self.time_horizon = time_horizon
        self.num_simulations = num_simulations

    def fetch_portfolio_parameters(self) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """
        Fetch returns, volatilities, and correlation matrix for portfolio.

        Returns:
            Tuple of (expected_returns, volatilities, correlation_matrix)
        """
        tickers = list(self.portfolio.keys())

        # Download historical data
        hist_data = {}
        for ticker in tickers:
            stock = yf.Ticker(ticker)
            hist = stock.history(period="2y")
            if not hist.empty:
                hist_data[ticker] = hist["Close"]

        if not hist_data:
            raise ValueError("No historical data available for portfolio")

        # Create DataFrame of prices
        prices_df = pd.DataFrame(hist_data)
        returns_df = prices_df.pct_change().dropna()

        # Calculate parameters
        expected_returns = returns_df.mean().values * self.TRADING_DAYS_PER_YEAR
        volatilities = returns_df.std().values * np.sqrt(self.TRADING_DAYS_PER_YEAR)
        correlation_matrix = returns_df.corr().values

        return expected_returns, volatilities, correlation_matrix

    def run_simulation(self) -> np.ndarray:
        """
        Run correlated Monte Carlo simulation for portfolio.

        Returns:
            Array of portfolio value paths (num_simulations x time_horizon+1)
        """
        tickers = list(self.portfolio.keys())
        weights = np.array([self.portfolio[t] for t in tickers])
        n_assets = len(tickers)

        # Fetch parameters
        expected_returns, volatilities, corr_matrix = self.fetch_portfolio_parameters()

        # Daily parameters
        dt = 1 / self.TRADING_DAYS_PER_YEAR

        # Cholesky decomposition for correlated random numbers
        try:
            cholesky = np.linalg.cholesky(corr_matrix)
        except np.linalg.LinAlgError:
            # If correlation matrix is not positive definite, use diagonal
            cholesky = np.eye(n_assets)

        # Initialize portfolio values
        portfolio_paths = np.zeros((self.num_simulations, self.time_horizon + 1))
        portfolio_paths[:, 0] = self.initial_value

        # Simulate each day
        for t in range(1, self.time_horizon + 1):
            # Generate correlated random numbers
            z_uncorr = np.random.standard_normal((self.num_simulations, n_assets))
            z_corr = z_uncorr @ cholesky.T

            # Calculate asset returns for this day
            asset_returns = np.zeros((self.num_simulations, n_assets))
            for i in range(n_assets):
                drift = (expected_returns[i] - 0.5 * volatilities[i] ** 2) * dt
                diffusion = volatilities[i] * np.sqrt(dt)
                asset_returns[:, i] = np.exp(drift + diffusion * z_corr[:, i])

            # Portfolio return is weighted average
            portfolio_return = (asset_returns * weights).sum(axis=1)
            portfolio_paths[:, t] = portfolio_paths[:, t - 1] * portfolio_return

        return portfolio_paths

    def simulate(self) -> PortfolioMonteCarloResult:
        """
        Run portfolio Monte Carlo simulation.

        Returns:
            PortfolioMonteCarloResult with all statistics
        """
        errors = []

        try:
            # Run simulation
            portfolio_paths = self.run_simulation()
            final_values = portfolio_paths[:, -1]

            # Statistics
            mean_value = float(np.mean(final_values))
            median_value = float(np.median(final_values))
            std_dev = float(np.std(final_values))

            # Risk metrics
            var_95 = float(np.percentile(final_values, 5))
            var_99 = float(np.percentile(final_values, 1))

            # CVaR
            threshold = np.percentile(final_values, 5)
            worst = final_values[final_values <= threshold]
            cvar_95 = float(np.mean(worst)) if len(worst) > 0 else var_95

            # Probability of loss
            prob_loss = float(np.mean(final_values < self.initial_value))

            # Max drawdown (average)
            running_max = np.maximum.accumulate(portfolio_paths, axis=1)
            drawdowns = (running_max - portfolio_paths) / running_max
            max_drawdowns = np.max(drawdowns, axis=1)
            max_dd_avg = float(np.mean(max_drawdowns))

            # Percentiles
            percentiles = {
                5: float(np.percentile(final_values, 5)),
                25: float(np.percentile(final_values, 25)),
                50: float(np.percentile(final_values, 50)),
                75: float(np.percentile(final_values, 75)),
                95: float(np.percentile(final_values, 95)),
            }

            # Sample paths
            sample_indices = np.random.choice(
                self.num_simulations, size=min(10, self.num_simulations), replace=False
            )
            sample_paths = [portfolio_paths[i].tolist() for i in sample_indices]

            return PortfolioMonteCarloResult(
                portfolio=self.portfolio,
                initial_value=self.initial_value,
                num_simulations=self.num_simulations,
                time_horizon_days=self.time_horizon,
                mean_value=mean_value,
                median_value=median_value,
                std_dev=std_dev,
                min_value=float(np.min(final_values)),
                max_value=float(np.max(final_values)),
                var_95=var_95,
                var_99=var_99,
                cvar_95=cvar_95,
                probability_loss=prob_loss,
                max_drawdown_avg=max_dd_avg,
                percentiles=percentiles,
                sample_paths=sample_paths,
                confidence=85.0,
                errors=errors,
            )

        except Exception as e:
            logger.error(f"Portfolio Monte Carlo failed: {e}")
            errors.append(str(e))
            return PortfolioMonteCarloResult(
                portfolio=self.portfolio,
                initial_value=self.initial_value,
                num_simulations=self.num_simulations,
                time_horizon_days=self.time_horizon,
                mean_value=0,
                median_value=0,
                std_dev=0,
                min_value=0,
                max_value=0,
                var_95=0,
                var_99=0,
                cvar_95=0,
                probability_loss=0,
                max_drawdown_avg=0,
                confidence=0,
                errors=errors,
            )
