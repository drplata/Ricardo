"""
Portfolio Optimization Module

Implements Modern Portfolio Theory (MPT) optimization including:
- Mean-variance optimization
- Sharpe ratio maximization
- Risk parity allocation
- Monte Carlo simulation

All calculations use consistent risk metrics from the centralized module.
"""

import logging

import numpy as np
import pandas as pd
import yfinance as yf

from src.services.macro_data_service import get_risk_free_rate as _live_rfr

from .risk_metrics import RiskMetrics

logger = logging.getLogger(__name__)


class PortfolioOptimizer:
    """
    Portfolio optimizer using Modern Portfolio Theory.

    Supports:
    - Mean-variance optimization
    - Sharpe ratio maximization
    - Custom constraints (sector limits, position limits)
    """

    def __init__(
        self, tickers: list[str], allocations: list[float] | None = None, period: str = "2y"
    ):
        """
        Initialize portfolio optimizer.

        Args:
            tickers: List of ticker symbols
            allocations: Initial allocations (optional, defaults to equal weight)
            period: Historical data period for calculations
        """
        self.tickers = tickers
        self.allocations = allocations or [1.0 / len(tickers)] * len(tickers)
        self.period = period
        self.portfolio_data = pd.DataFrame()
        self._returns = None
        self._cov_matrix = None
        self._risk_metrics = RiskMetrics()

        # Validate inputs
        if len(self.tickers) != len(self.allocations):
            raise ValueError("Number of tickers must match number of allocations")

        if not np.isclose(sum(self.allocations), 1.0, atol=0.01):
            logger.warning("Allocations do not sum to 1.0, normalizing...")
            total = sum(self.allocations)
            self.allocations = [a / total for a in self.allocations]

    def fetch_portfolio_data(self, period: str | None = None) -> pd.DataFrame:
        """
        Fetch historical price data for portfolio tickers.

        Args:
            period: Override default period (e.g., "1y", "2y", "5y")

        Returns:
            DataFrame with adjusted close prices for each ticker
        """
        period = period or self.period

        if not self.tickers:
            logger.warning("No tickers provided")
            return pd.DataFrame()

        try:
            # Use batch download for efficiency
            data = yf.download(self.tickers, period=period, progress=False, threads=True)

            if data.empty:
                logger.warning("No data returned from yfinance")
                return pd.DataFrame()

            # Extract adjusted close prices
            if "Adj Close" in data.columns:
                if isinstance(data.columns, pd.MultiIndex):
                    self.portfolio_data = data["Adj Close"]
                else:
                    self.portfolio_data = data[["Adj Close"]]
                    self.portfolio_data.columns = self.tickers
            elif "Close" in data.columns:
                if isinstance(data.columns, pd.MultiIndex):
                    self.portfolio_data = data["Close"]
                else:
                    self.portfolio_data = data[["Close"]]
                    self.portfolio_data.columns = self.tickers
            else:
                self.portfolio_data = data

            # Clean up - drop rows with NaN
            self.portfolio_data = self.portfolio_data.dropna()

            # Calculate returns and covariance for later use
            if not self.portfolio_data.empty:
                self._returns = self.portfolio_data.pct_change().dropna()
                self._cov_matrix = self._returns.cov()

            logger.info(
                f"Fetched {len(self.portfolio_data)} days of data for {len(self.tickers)} tickers"
            )
            return self.portfolio_data

        except Exception as e:
            logger.error(f"Error fetching portfolio data: {e}")
            return pd.DataFrame()

    def calculate_portfolio_return(self, weights: list[float] | None = None) -> float:
        """
        Calculate expected annualized portfolio return.

        Args:
            weights: Portfolio weights (optional, uses self.allocations if None)

        Returns:
            Annualized expected return as decimal
        """
        weights = weights or self.allocations

        if self.portfolio_data.empty:
            self.fetch_portfolio_data()

        if self._returns is None or self._returns.empty:
            return 0.0

        # Mean daily returns, annualized
        mean_returns = self._returns.mean() * 252
        portfolio_return = float(np.dot(mean_returns, weights))

        return portfolio_return

    def calculate_portfolio_risk(self, weights: list[float] | None = None) -> float:
        """
        Calculate portfolio volatility (annualized standard deviation).

        Args:
            weights: Portfolio weights (optional, uses self.allocations if None)

        Returns:
            Annualized portfolio volatility as decimal
        """
        weights = np.array(weights or self.allocations)

        if self.portfolio_data.empty:
            self.fetch_portfolio_data()

        if self._cov_matrix is None or self._cov_matrix.empty:
            return 0.0

        # Annualized covariance matrix
        cov_annual = self._cov_matrix * 252

        # Portfolio variance: w' * Σ * w
        portfolio_variance = float(np.dot(weights.T, np.dot(cov_annual, weights)))
        portfolio_risk = np.sqrt(portfolio_variance)

        return portfolio_risk

    def optimize_portfolio(
        self,
        risk_free_rate: float | None = None,
        n_simulations: int = 10000,
        constraints: dict | None = None,
    ) -> dict[str, any]:
        """
        Optimize portfolio using Monte Carlo simulation.

        Args:
            risk_free_rate: Annual risk-free rate (fetched live if not provided)
            n_simulations: Number of random portfolios to generate
            constraints: Optional constraints dict with keys:
                - min_weight: Minimum weight per asset
                - max_weight: Maximum weight per asset

        Returns:
            Dict with optimal allocations, max Sharpe ratio, and efficient frontier data
        """
        if risk_free_rate is None:
            risk_free_rate = _live_rfr()
        if self.portfolio_data.empty:
            self.fetch_portfolio_data()

        if self._returns is None or self._returns.empty:
            return {
                "optimal_allocations": dict(zip(self.tickers, self.allocations)),
                "max_sharpe_ratio": 0.0,
                "optimal_return": 0.0,
                "optimal_risk": 0.0,
                "error": "Insufficient data for optimization",
            }

        n_assets = len(self.tickers)
        min_weight = constraints.get("min_weight", 0.0) if constraints else 0.0
        max_weight = constraints.get("max_weight", 1.0) if constraints else 1.0

        # Store results
        results = {"returns": [], "risks": [], "sharpe_ratios": [], "weights": []}

        max_sharpe = -np.inf
        optimal_weights = None

        for _ in range(n_simulations):
            # Generate random weights
            weights = np.random.random(n_assets)

            # Apply constraints
            weights = np.clip(weights, min_weight, max_weight)
            weights /= np.sum(weights)  # Normalize to sum to 1

            # Calculate metrics
            port_return = self.calculate_portfolio_return(weights.tolist())
            port_risk = self.calculate_portfolio_risk(weights.tolist())

            # Calculate Sharpe ratio
            if port_risk > 0:
                sharpe = (port_return - risk_free_rate) / port_risk
            else:
                sharpe = 0.0

            # Store results
            results["returns"].append(port_return)
            results["risks"].append(port_risk)
            results["sharpe_ratios"].append(sharpe)
            results["weights"].append(weights)

            # Track optimal
            if sharpe > max_sharpe:
                max_sharpe = sharpe
                optimal_weights = weights

        optimal_weights = (
            optimal_weights if optimal_weights is not None else np.array(self.allocations)
        )

        return {
            "optimal_allocations": dict(zip(self.tickers, optimal_weights.tolist())),
            "max_sharpe_ratio": float(max_sharpe),
            "optimal_return": self.calculate_portfolio_return(optimal_weights.tolist()),
            "optimal_risk": self.calculate_portfolio_risk(optimal_weights.tolist()),
            "efficient_frontier": {
                "returns": results["returns"],
                "risks": results["risks"],
                "sharpe_ratios": results["sharpe_ratios"],
            },
        }

    def evaluate_portfolio(self, risk_free_rate: float | None = None) -> dict[str, float]:
        """
        Evaluate current portfolio performance metrics.

        Args:
            risk_free_rate: Annual risk-free rate for Sharpe calculation
                (fetched live if not provided)

        Returns:
            Dict with portfolio metrics
        """
        if risk_free_rate is None:
            risk_free_rate = _live_rfr()
        if self.portfolio_data.empty:
            self.fetch_portfolio_data()

        if self._returns is None or self._returns.empty:
            return {
                "expected_return": 0.0,
                "expected_risk": 0.0,
                "sharpe_ratio": 0.0,
                "value_at_risk_95": 0.0,
                "value_at_risk_99": 0.0,
                "error": "Insufficient data",
            }

        portfolio_return = self.calculate_portfolio_return()
        portfolio_risk = self.calculate_portfolio_risk()

        # Calculate portfolio-level returns for VaR
        portfolio_returns = self._returns.dot(self.allocations)

        # Sharpe ratio
        sharpe_ratio = 0.0
        if portfolio_risk > 0:
            sharpe_ratio = (portfolio_return - risk_free_rate) / portfolio_risk

        # Value at Risk
        var_95 = self._risk_metrics.value_at_risk(portfolio_returns.values, confidence_level=0.95)
        var_99 = self._risk_metrics.value_at_risk(portfolio_returns.values, confidence_level=0.99)

        return {
            "expected_return": portfolio_return,
            "expected_risk": portfolio_risk,
            "sharpe_ratio": sharpe_ratio,
            "value_at_risk_95": var_95,
            "value_at_risk_99": var_99,
            "allocations": dict(zip(self.tickers, self.allocations)),
        }

    def get_correlation_matrix(self) -> pd.DataFrame:
        """
        Get correlation matrix between portfolio assets.

        Returns:
            Correlation matrix as DataFrame
        """
        if self._returns is None or self._returns.empty:
            self.fetch_portfolio_data()

        if self._returns is not None and not self._returns.empty:
            return self._returns.corr()
        return pd.DataFrame()

    def suggest_rebalance(
        self, target_allocations: dict[str, float] | None = None
    ) -> dict[str, float]:
        """
        Calculate rebalancing trades needed to reach target allocations.

        Args:
            target_allocations: Target weights (defaults to optimal allocation)

        Returns:
            Dict with suggested trades (positive = buy, negative = sell)
        """
        if target_allocations is None:
            # Use optimized weights as target
            optimized = self.optimize_portfolio()
            target_allocations = optimized.get(
                "optimal_allocations", dict(zip(self.tickers, self.allocations))
            )

        current = dict(zip(self.tickers, self.allocations))
        trades = {}

        for ticker in self.tickers:
            target = target_allocations.get(ticker, 0.0)
            current_weight = current.get(ticker, 0.0)
            trades[ticker] = target - current_weight

        return trades
