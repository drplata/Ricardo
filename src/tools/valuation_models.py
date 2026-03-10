"""
Valuation Models Bridge Module

This module provides backward-compatible function interfaces that delegate
to the unified valuation framework in src/models/valuation.py.

For new code, use the ValuationEngine directly:

    from src.models.valuation import ValuationEngine

    engine = ValuationEngine()
    result = engine.value_stock("AAPL")
"""

import logging
import warnings
from typing import Any

import numpy as np
import pandas as pd
import yfinance as yf

logger = logging.getLogger(__name__)

# Import from the unified valuation module
try:
    from src.models.valuation import ValuationEngine
except ImportError:
    ValuationEngine = None
    logger.warning("ValuationEngine not available - using fallback implementations")


def discounted_cash_flow(
    ticker: str, growth_rate: float, discount_rate: float, years: int
) -> float:
    """
    DEPRECATED: Use src.models.valuation.DCFValuation instead.

    Calculate the intrinsic value of a stock using the Discounted Cash Flow (DCF) model.

    Parameters:
    - ticker: Stock ticker symbol.
    - growth_rate: Expected growth rate of free cash flows.
    - discount_rate: Discount rate (WACC).
    - years: Number of years to project cash flows.

    Returns:
    - Intrinsic value of the stock.
    """
    warnings.warn(
        "discounted_cash_flow is deprecated. Use ValuationEngine.value_stock() instead.",
        DeprecationWarning,
    )
    cash_flows = []
    for year in range(1, years + 1):
        cash_flows.append(100 * (1 + growth_rate) ** year)  # Example cash flow projection

    present_value = sum(
        cf / ((1 + discount_rate) ** year) for year, cf in enumerate(cash_flows, start=1)
    )
    return present_value


def dividend_discount_model(
    ticker: str, dividend: float, growth_rate: float, discount_rate: float
) -> float:
    """
    DEPRECATED: Use src.models.valuation.DDMValuation instead.

    Calculate the intrinsic value of a stock using the Dividend Discount Model (DDM).

    Parameters:
    - ticker: Stock ticker symbol.
    - dividend: Expected annual dividend.
    - growth_rate: Expected growth rate of dividends.
    - discount_rate: Discount rate.

    Returns:
    - Intrinsic value of the stock.
    """
    warnings.warn(
        "dividend_discount_model is deprecated. Use ValuationEngine.value_stock() instead.",
        DeprecationWarning,
    )
    intrinsic_value = dividend * (1 + growth_rate) / (discount_rate - growth_rate)
    return intrinsic_value


def comparable_company_analysis(ticker: str, peer_data: dict[str, Any]) -> dict[str, float]:
    """
    DEPRECATED: Use src.models.valuation.ComparableValuation instead.

    Perform comparable company analysis to value a stock based on peer metrics.

    Parameters:
    - ticker: Stock ticker symbol.
    - peer_data: Dictionary containing peer company metrics (e.g., P/E ratios).

    Returns:
    - Valuation metrics based on peers.
    """
    warnings.warn(
        "comparable_company_analysis is deprecated. Use ValuationEngine.value_stock() instead.",
        DeprecationWarning,
    )
    peer_pe_ratios = [data["pe_ratio"] for data in peer_data.values()]
    average_pe = np.mean(peer_pe_ratios)

    # Fetch current earnings per share (EPS) for the ticker
    stock_info = yf.Ticker(ticker).info
    eps = stock_info["trailingEps"]

    intrinsic_value = average_pe * eps
    return {"intrinsic_value": intrinsic_value, "average_pe": average_pe}


def residual_income_model(
    ticker: str, equity: float, required_return: float, net_income: float
) -> float:
    """
    DEPRECATED: Use src.models.valuation.ResidualIncomeValuation instead.

    Calculate the intrinsic value of a stock using the Residual Income model.

    Parameters:
    - ticker: Stock ticker symbol.
    - equity: Total equity of the company.
    - required_return: Required return on equity.
    - net_income: Net income of the company.

    Returns:
    - Intrinsic value of the stock.
    """
    warnings.warn(
        "residual_income_model is deprecated. Use ValuationEngine.value_stock() instead.",
        DeprecationWarning,
    )
    residual_income = net_income - (equity * required_return)
    intrinsic_value = equity + (residual_income / (1 + required_return))
    return intrinsic_value


def monte_carlo_simulation(
    ticker: str, num_simulations: int, expected_return: float, volatility: float
) -> pd.Series:
    """
    DEPRECATED: Use src.models.monte_carlo.MonteCarloSimulation instead.

    Run a Monte Carlo simulation to forecast stock price movements.

    Parameters:
    - ticker: Stock ticker symbol.
    - num_simulations: Number of simulations to run.
    - expected_return: Expected return of the stock.
    - volatility: Volatility of the stock.

    Returns:
    - Series of simulated stock prices.
    """
    warnings.warn(
        "monte_carlo_simulation is deprecated. Use MonteCarloSimulation class instead.",
        DeprecationWarning,
    )
    simulations = []
    for _ in range(num_simulations):
        price_series = [100]  # Starting price
        for _ in range(252):  # Simulate for one year (252 trading days)
            price_change = np.random.normal(expected_return / 252, volatility / np.sqrt(252))
            price_series.append(price_series[-1] * (1 + price_change))
        simulations.append(price_series)

    return pd.Series([sim[-1] for sim in simulations])


# ============================================================================
# WRAPPER FUNCTIONS FOR REGISTRY COMPATIBILITY
# ============================================================================


def run_dcf_valuation(
    ticker: str, wacc: float = 0.10, terminal_growth: float = 0.025, projection_years: int = 5
) -> dict[str, Any]:
    """
    Run DCF (Discounted Cash Flow) valuation on a stock.

    Args:
        ticker: Stock ticker symbol
        wacc: Weighted average cost of capital (default 10%)
        terminal_growth: Terminal growth rate (default 2.5%)
        projection_years: Number of years to project (default 5)

    Returns:
        Dictionary with valuation results including intrinsic_value, current_price, upside
    """
    try:
        if ValuationEngine:
            engine = ValuationEngine(
                wacc=wacc, terminal_growth=terminal_growth, projection_years=projection_years
            )
            result = engine.value_stock(ticker, methods=["dcf"])

            if result:
                return {
                    "ticker": ticker,
                    "method": "DCF",
                    "intrinsic_value": result.intrinsic_value,
                    "current_price": result.current_price,
                    "upside_potential": result.upside_potential,
                    "undervalued": result.undervalued,
                    "confidence": getattr(result, "confidence", 0.7),
                    "success": True,
                }

        # Fallback to legacy implementation
        value = discounted_cash_flow(ticker, terminal_growth, wacc, projection_years)
        stock = yf.Ticker(ticker)
        current_price = stock.info.get("currentPrice", stock.info.get("regularMarketPrice", 0))

        return {
            "ticker": ticker,
            "method": "DCF",
            "intrinsic_value": value,
            "current_price": current_price,
            "upside_potential": ((value / current_price) - 1) * 100 if current_price > 0 else 0,
            "undervalued": value > current_price if current_price > 0 else False,
            "success": True,
        }
    except Exception as e:
        logger.error(f"DCF valuation failed for {ticker}: {e}")
        return {"ticker": ticker, "method": "DCF", "success": False, "error": str(e)}


def run_ddm_valuation(
    ticker: str, required_return: float = 0.10, growth_rate: float = 0.03
) -> dict[str, Any]:
    """
    Run DDM (Dividend Discount Model) valuation on a stock.

    Args:
        ticker: Stock ticker symbol
        required_return: Required rate of return (default 10%)
        growth_rate: Expected dividend growth rate (default 3%)

    Returns:
        Dictionary with valuation results
    """
    try:
        if ValuationEngine:
            engine = ValuationEngine(wacc=required_return, terminal_growth=growth_rate)
            result = engine.value_stock(ticker, methods=["ddm"])

            if result:
                return {
                    "ticker": ticker,
                    "method": "DDM",
                    "intrinsic_value": result.intrinsic_value,
                    "current_price": result.current_price,
                    "upside_potential": result.upside_potential,
                    "undervalued": result.undervalued,
                    "success": True,
                }

        # Fallback to legacy implementation
        stock = yf.Ticker(ticker)
        dividend = stock.info.get("dividendRate", 0)
        if dividend <= 0:
            return {
                "ticker": ticker,
                "method": "DDM",
                "success": False,
                "error": "Stock does not pay dividends",
            }

        value = dividend_discount_model(ticker, dividend, growth_rate, required_return)
        current_price = stock.info.get("currentPrice", stock.info.get("regularMarketPrice", 0))

        return {
            "ticker": ticker,
            "method": "DDM",
            "intrinsic_value": value,
            "current_price": current_price,
            "upside_potential": ((value / current_price) - 1) * 100 if current_price > 0 else 0,
            "undervalued": value > current_price if current_price > 0 else False,
            "success": True,
        }
    except Exception as e:
        logger.error(f"DDM valuation failed for {ticker}: {e}")
        return {"ticker": ticker, "method": "DDM", "success": False, "error": str(e)}


def run_comparable_analysis(ticker: str, peer_tickers: list | None = None) -> dict[str, Any]:
    """
    Run comparable company analysis on a stock.

    Args:
        ticker: Stock ticker symbol
        peer_tickers: Optional list of peer company tickers

    Returns:
        Dictionary with valuation results based on peer multiples
    """
    try:
        if ValuationEngine:
            engine = ValuationEngine()
            result = engine.value_stock(ticker, methods=["comparable"])

            if result:
                return {
                    "ticker": ticker,
                    "method": "Comparable Analysis",
                    "intrinsic_value": result.intrinsic_value,
                    "current_price": result.current_price,
                    "upside_potential": result.upside_potential,
                    "undervalued": result.undervalued,
                    "success": True,
                }

        # Fallback - return basic P/E based valuation
        stock = yf.Ticker(ticker)
        info = stock.info
        pe = info.get("trailingPE", info.get("forwardPE", 15))
        eps = info.get("trailingEps", 0)
        sector_pe = 18  # Default sector P/E assumption

        intrinsic_value = eps * sector_pe if eps > 0 else 0
        current_price = info.get("currentPrice", info.get("regularMarketPrice", 0))

        return {
            "ticker": ticker,
            "method": "Comparable Analysis",
            "intrinsic_value": intrinsic_value,
            "current_price": current_price,
            "pe_ratio": pe,
            "sector_pe": sector_pe,
            "upside_potential": ((intrinsic_value / current_price) - 1) * 100
            if current_price > 0
            else 0,
            "undervalued": intrinsic_value > current_price if current_price > 0 else False,
            "success": True,
        }
    except Exception as e:
        logger.error(f"Comparable analysis failed for {ticker}: {e}")
        return {
            "ticker": ticker,
            "method": "Comparable Analysis",
            "success": False,
            "error": str(e),
        }


def run_residual_income_valuation(ticker: str, cost_of_equity: float = 0.10) -> dict[str, Any]:
    """
    Run Residual Income Model valuation on a stock.

    Args:
        ticker: Stock ticker symbol
        cost_of_equity: Cost of equity capital (default 10%)

    Returns:
        Dictionary with valuation results
    """
    try:
        if ValuationEngine:
            engine = ValuationEngine(wacc=cost_of_equity)
            result = engine.value_stock(ticker, methods=["residual_income"])

            if result:
                return {
                    "ticker": ticker,
                    "method": "Residual Income",
                    "intrinsic_value": result.intrinsic_value,
                    "current_price": result.current_price,
                    "upside_potential": result.upside_potential,
                    "undervalued": result.undervalued,
                    "success": True,
                }

        # Fallback to legacy implementation
        stock = yf.Ticker(ticker)
        info = stock.info
        equity = info.get("bookValue", 0) * info.get("sharesOutstanding", 0)
        net_income = info.get("netIncomeToCommon", 0)

        if equity <= 0:
            return {
                "ticker": ticker,
                "method": "Residual Income",
                "success": False,
                "error": "Unable to calculate - missing equity data",
            }

        value = residual_income_model(ticker, equity, cost_of_equity, net_income)
        shares = info.get("sharesOutstanding", 1)
        intrinsic_per_share = value / shares if shares > 0 else 0
        current_price = info.get("currentPrice", info.get("regularMarketPrice", 0))

        return {
            "ticker": ticker,
            "method": "Residual Income",
            "intrinsic_value": intrinsic_per_share,
            "current_price": current_price,
            "upside_potential": ((intrinsic_per_share / current_price) - 1) * 100
            if current_price > 0
            else 0,
            "undervalued": intrinsic_per_share > current_price if current_price > 0 else False,
            "success": True,
        }
    except Exception as e:
        logger.error(f"Residual income valuation failed for {ticker}: {e}")
        return {"ticker": ticker, "method": "Residual Income", "success": False, "error": str(e)}


# Export all functions for backward compatibility
__all__ = [
    # New wrapper functions (used by registry)
    "run_dcf_valuation",
    "run_ddm_valuation",
    "run_comparable_analysis",
    "run_residual_income_valuation",
    # Legacy functions (deprecated)
    "discounted_cash_flow",
    "dividend_discount_model",
    "comparable_company_analysis",
    "residual_income_model",
    "monte_carlo_simulation",
]
