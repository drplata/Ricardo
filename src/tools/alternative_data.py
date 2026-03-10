"""
Alternative Data Sources

Integration with alternative data providers for alpha generation:
- FRED (Federal Reserve Economic Data)
- Congressional trading data
- Options flow analytics
- Earnings estimates
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import pandas as pd
import requests

from src.utils.logger import get_logger

logger = get_logger(__name__)


# ============================================================================
# FRED API (Federal Reserve Economic Data)
# ============================================================================


class FREDClient:
    """
    Client for Federal Reserve Economic Data.

    Free API key from https://fred.stlouisfed.org/docs/api/api_key.html
    """

    BASE_URL = "https://api.stlouisfed.org/fred"

    # Key economic indicators
    INDICATORS = {
        # Interest Rates
        "DFF": "Federal Funds Rate",
        "DGS10": "10-Year Treasury Rate",
        "DGS2": "2-Year Treasury Rate",
        "T10Y2Y": "10Y-2Y Yield Spread (Inversion Signal)",
        # Inflation
        "CPIAUCSL": "Consumer Price Index",
        "PCEPI": "PCE Price Index",
        "T10YIE": "10-Year Breakeven Inflation",
        # Employment
        "UNRATE": "Unemployment Rate",
        "PAYEMS": "Total Nonfarm Payrolls",
        "ICSA": "Initial Jobless Claims",
        # GDP & Production
        "GDP": "Gross Domestic Product",
        "INDPRO": "Industrial Production Index",
        # Consumer
        "UMCSENT": "Consumer Sentiment (Michigan)",
        "RSXFS": "Retail Sales ex Food",
        # Housing
        "HOUST": "Housing Starts",
        "CSUSHPINSA": "Case-Shiller Home Price Index",
        # Markets
        "VIXCLS": "VIX Volatility Index",
        "SP500": "S&P 500 Index",
        "BAMLH0A0HYM2": "High Yield Credit Spread",
        # Money Supply
        "M2SL": "M2 Money Supply",
        "WALCL": "Fed Balance Sheet",
    }

    def __init__(self, api_key: str = None):
        """
        Initialize FRED client.

        Args:
            api_key: FRED API key (free from their website)
        """
        self.api_key = api_key or "DEMO_KEY"  # Demo key has limitations

    def get_series(
        self,
        series_id: str,
        start_date: datetime = None,
        end_date: datetime = None,
        frequency: str = None,
    ) -> pd.Series:
        """
        Get a FRED data series.

        Args:
            series_id: FRED series ID (e.g., 'DFF', 'UNRATE')
            start_date: Start date
            end_date: End date
            frequency: 'd', 'w', 'm', 'q', 'a' for daily, weekly, etc.

        Returns:
            Series of values
        """
        params = {"series_id": series_id, "api_key": self.api_key, "file_type": "json"}

        if start_date:
            params["observation_start"] = start_date.strftime("%Y-%m-%d")
        if end_date:
            params["observation_end"] = end_date.strftime("%Y-%m-%d")
        if frequency:
            params["frequency"] = frequency

        try:
            response = requests.get(
                f"{self.BASE_URL}/series/observations", params=params, timeout=30
            )
            response.raise_for_status()
            data = response.json()

            observations = data.get("observations", [])

            values = []
            dates = []
            for obs in observations:
                if obs["value"] != ".":  # FRED uses '.' for missing
                    dates.append(pd.to_datetime(obs["date"]))
                    values.append(float(obs["value"]))

            return pd.Series(values, index=dates, name=series_id)

        except Exception as e:
            logger.warning(f"FRED API error: {e}")
            return pd.Series(name=series_id)

    def get_multiple_series(
        self, series_ids: list[str], start_date: datetime = None, end_date: datetime = None
    ) -> pd.DataFrame:
        """Get multiple series as DataFrame."""
        data = {}
        for series_id in series_ids:
            series = self.get_series(series_id, start_date, end_date)
            if not series.empty:
                data[series_id] = series

        return pd.DataFrame(data)

    def get_economic_dashboard(self, lookback_years: int = 5) -> dict[str, Any]:
        """
        Get comprehensive economic dashboard.

        Args:
            lookback_years: Years of history

        Returns:
            Dictionary with economic indicators and analysis
        """
        end_date = datetime.now(UTC)
        start_date = end_date - timedelta(days=lookback_years * 365)

        # Key indicators to fetch
        indicators = ["DFF", "DGS10", "T10Y2Y", "UNRATE", "CPIAUCSL", "VIXCLS"]

        data = self.get_multiple_series(indicators, start_date, end_date)

        result = {"indicators": {}, "signals": [], "recession_probability": 0.0}

        for ind in indicators:
            if ind in data.columns:
                series = data[ind].dropna()
                if len(series) > 0:
                    result["indicators"][ind] = {
                        "name": self.INDICATORS.get(ind, ind),
                        "current": series.iloc[-1],
                        "prev_month": series.iloc[-21] if len(series) > 21 else None,
                        "prev_year": series.iloc[-252] if len(series) > 252 else None,
                        "percentile": (series.rank().iloc[-1] / len(series)) * 100,
                    }

        # Generate signals
        if "T10Y2Y" in result["indicators"]:
            spread = result["indicators"]["T10Y2Y"]["current"]
            if spread < 0:
                result["signals"].append(
                    {
                        "signal": "Yield Curve Inverted",
                        "level": "warning",
                        "description": "Historically precedes recessions by 6-18 months",
                    }
                )

        if "VIXCLS" in result["indicators"]:
            vix = result["indicators"]["VIXCLS"]["current"]
            if vix > 30:
                result["signals"].append(
                    {
                        "signal": "High VIX",
                        "level": "warning",
                        "description": "Elevated market fear/uncertainty",
                    }
                )
            elif vix < 15:
                result["signals"].append(
                    {
                        "signal": "Low VIX",
                        "level": "info",
                        "description": "Market complacency - watch for surprise",
                    }
                )

        # Simple recession probability based on indicators
        recession_score = 0
        t10y2y = result["indicators"].get("T10Y2Y")
        if t10y2y and isinstance(t10y2y.get("current"), int | float) and t10y2y["current"] < 0:
            recession_score += 30
        unrate = result["indicators"].get("UNRATE")
        if unrate and isinstance(unrate.get("current"), int | float):
            prev = unrate.get("prev_year")
            if isinstance(prev, int | float) and unrate["current"] > prev:
                recession_score += 20

        result["recession_probability"] = min(recession_score, 100)

        return result


# ============================================================================
# OPTIONS FLOW ANALYTICS
# ============================================================================


@dataclass
class OptionsFlow:
    """Options flow data."""

    ticker: str
    timestamp: datetime
    strike: float
    expiry: datetime
    call_put: str
    premium: float
    volume: int
    open_interest: int
    implied_volatility: float
    delta: float
    unusual_activity: bool


class OptionsFlowAnalyzer:
    """
    Analyzes options flow for unusual activity signals.

    Note: Real-time options flow requires paid data subscription.
    This provides a framework and uses synthetic data for demonstration.
    """

    @staticmethod
    def analyze_put_call_ratio(ticker: str, lookback_days: int = 30) -> dict[str, Any]:
        """
        Calculate put/call ratio from options data.

        In production, would use real options data API.
        """
        # This would integrate with CBOE or options data provider
        # For now, use synthetic data
        import yfinance as yf

        stock = yf.Ticker(ticker)

        try:
            # Get options chain
            expirations = stock.options
            if not expirations:
                return {"error": "No options data available"}

            # Use nearest expiration
            opts = stock.option_chain(expirations[0])

            call_volume = opts.calls["volume"].sum()
            put_volume = opts.puts["volume"].sum()

            call_oi = opts.calls["openInterest"].sum()
            put_oi = opts.puts["openInterest"].sum()

            pc_ratio_volume = put_volume / call_volume if call_volume > 0 else 0
            pc_ratio_oi = put_oi / call_oi if call_oi > 0 else 0

            # Interpret
            sentiment = "neutral"
            if pc_ratio_volume > 1.2:
                sentiment = "bearish"
            elif pc_ratio_volume < 0.7:
                sentiment = "bullish"

            return {
                "ticker": ticker,
                "put_call_ratio_volume": pc_ratio_volume,
                "put_call_ratio_oi": pc_ratio_oi,
                "call_volume": call_volume,
                "put_volume": put_volume,
                "call_open_interest": call_oi,
                "put_open_interest": put_oi,
                "sentiment": sentiment,
                "interpretation": f"Put/Call ratio of {pc_ratio_volume:.2f} indicates {sentiment} sentiment",
            }
        except Exception as e:
            logger.error(f"Options analysis error: {e}")
            return {"error": str(e)}

    @staticmethod
    def get_max_pain(ticker: str) -> dict[str, Any]:
        """
        Calculate max pain price (price at expiration where options sellers profit most).
        """
        import yfinance as yf

        stock = yf.Ticker(ticker)

        try:
            expirations = stock.options
            if not expirations:
                return {"error": "No options data"}

            opts = stock.option_chain(expirations[0])
            current_price = stock.info.get("regularMarketPrice", 0)

            # Get unique strikes
            strikes = sorted(set(opts.calls["strike"].tolist() + opts.puts["strike"].tolist()))

            # Calculate pain at each strike
            pain = {}
            for strike in strikes:
                call_pain = 0
                put_pain = 0

                # Calls: pain for writers if price > strike
                calls_at_strike = opts.calls[opts.calls["strike"] <= strike]
                for _, row in calls_at_strike.iterrows():
                    call_pain += row["openInterest"] * (strike - row["strike"])

                # Puts: pain for writers if price < strike
                puts_at_strike = opts.puts[opts.puts["strike"] >= strike]
                for _, row in puts_at_strike.iterrows():
                    put_pain += row["openInterest"] * (row["strike"] - strike)

                pain[strike] = call_pain + put_pain

            # Max pain is strike with minimum total pain
            max_pain_strike = min(pain.keys(), key=lambda x: pain[x]) if pain else current_price

            return {
                "ticker": ticker,
                "current_price": current_price,
                "max_pain_strike": max_pain_strike,
                "expiration": expirations[0],
                "price_vs_max_pain": (current_price / max_pain_strike - 1) * 100,
                "interpretation": f"Max pain at ${max_pain_strike:.2f}. Current price is {((current_price / max_pain_strike) - 1) * 100:+.1f}% from max pain.",
            }
        except Exception as e:
            logger.error(f"Max pain error: {e}")
            return {"error": str(e)}


# ============================================================================
# EARNINGS DATA
# ============================================================================


class EarningsAnalyzer:
    """
    Analyze earnings estimates and surprises.
    """

    @staticmethod
    def get_earnings_calendar(
        start_date: datetime = None, end_date: datetime = None
    ) -> list[dict[str, Any]]:
        """
        Get upcoming earnings announcements.

        Uses yfinance as data source.
        """
        if start_date is None:
            start_date = datetime.now(UTC)
        if end_date is None:
            end_date = start_date + timedelta(days=14)

        # This would use an earnings calendar API in production
        # yfinance doesn't provide a comprehensive earnings calendar
        # Returning sample structure
        return [
            {
                "date": start_date + timedelta(days=i),
                "tickers": ["AAPL", "MSFT", "GOOGL"][i % 3 : i % 3 + 1],
                "market_cap_total": 3e12,
            }
            for i in range(14)
        ]

    @staticmethod
    def analyze_earnings_history(ticker: str) -> dict[str, Any]:
        """
        Analyze historical earnings performance.
        """
        import yfinance as yf

        stock = yf.Ticker(ticker)

        try:
            # Get earnings history
            earnings = stock.earnings_history

            if earnings is None or earnings.empty:
                return {"error": "No earnings history available"}

            # Calculate metrics
            surprises = earnings["epsActual"] - earnings["epsEstimate"]
            surprise_pct = (surprises / earnings["epsEstimate"].abs()) * 100

            beat_count = (surprises > 0).sum()
            miss_count = (surprises < 0).sum()

            return {
                "ticker": ticker,
                "quarters_analyzed": len(earnings),
                "beats": int(beat_count),
                "misses": int(miss_count),
                "beat_rate": beat_count / len(earnings),
                "avg_surprise_pct": surprise_pct.mean(),
                "recent_surprises": surprise_pct.tail(4).tolist(),
                "interpretation": f"{ticker} has beaten estimates {beat_count}/{len(earnings)} times with avg surprise of {surprise_pct.mean():+.1f}%",
            }
        except Exception as e:
            logger.error(f"Earnings analysis error: {e}")
            return {"error": str(e)}


# ============================================================================
# SMOLAGENTS TOOLS
# ============================================================================

from smolagents import tool


@tool
def get_economic_indicators(indicators: list[str] = None, years: int = 5) -> str:
    """
    Get key economic indicators from FRED.

    Args:
        indicators: List of FRED series IDs (e.g., ['DFF', 'UNRATE', 'CPIAUCSL'])
                   If None, returns key indicators
        years: Years of history

    Returns:
        Economic indicator data and analysis
    """
    client = FREDClient()

    if indicators is None:
        indicators = ["DFF", "DGS10", "T10Y2Y", "UNRATE", "CPIAUCSL", "VIXCLS"]

    dashboard = client.get_economic_dashboard(years)

    lines = [
        "# Economic Indicators Dashboard",
        "",
        "## Current Readings",
        "| Indicator | Value | vs Last Month | vs Last Year | Percentile |",
        "|-----------|-------|---------------|--------------|------------|",
    ]

    for ind_id, ind_data in dashboard["indicators"].items():
        prev_m = ind_data.get("prev_month")
        prev_y = ind_data.get("prev_year")

        chg_m = f"{ind_data['current'] - prev_m:+.2f}" if prev_m else "N/A"
        chg_y = f"{ind_data['current'] - prev_y:+.2f}" if prev_y else "N/A"

        lines.append(
            f"| {ind_data['name'][:30]} | {ind_data['current']:.2f} | "
            f"{chg_m} | {chg_y} | {ind_data['percentile']:.0f}% |"
        )

    if dashboard["signals"]:
        lines.extend(
            [
                "",
                "## Signals",
            ]
        )
        for signal in dashboard["signals"]:
            emoji = "⚠️" if signal["level"] == "warning" else "ℹ️"
            lines.append(f"{emoji} **{signal['signal']}**: {signal['description']}")

    lines.extend(
        [
            "",
            f"## Recession Probability: {dashboard['recession_probability']:.0f}%",
            "",
            "## Available FRED Series",
            "Common series: DFF (Fed Funds), DGS10 (10Y Treasury), UNRATE (Unemployment), ",
            "CPIAUCSL (CPI), VIXCLS (VIX), T10Y2Y (Yield Curve), GDP, PAYEMS (Payrolls)",
        ]
    )

    return "\n".join(lines)


@tool
def analyze_options_flow(ticker: str) -> str:
    """
    Analyze options flow and sentiment for a stock.

    Args:
        ticker: Stock ticker

    Returns:
        Options analysis including put/call ratio and max pain
    """
    pc_analysis = OptionsFlowAnalyzer.analyze_put_call_ratio(ticker)
    max_pain = OptionsFlowAnalyzer.get_max_pain(ticker)

    if "error" in pc_analysis:
        return f"Error analyzing options: {pc_analysis['error']}"

    lines = [
        f"# Options Flow Analysis: {ticker}",
        "",
        "## Put/Call Ratio",
        f"- Volume P/C Ratio: {pc_analysis['put_call_ratio_volume']:.2f}",
        f"- Open Interest P/C Ratio: {pc_analysis['put_call_ratio_oi']:.2f}",
        f"- Call Volume: {pc_analysis['call_volume']:,}",
        f"- Put Volume: {pc_analysis['put_volume']:,}",
        f"- **Sentiment:** {pc_analysis['sentiment'].upper()}",
        "",
        "## Max Pain Analysis",
    ]

    if "error" not in max_pain:
        lines.extend(
            [
                f"- Current Price: ${max_pain['current_price']:.2f}",
                f"- Max Pain Strike: ${max_pain['max_pain_strike']:.2f}",
                f"- Distance from Max Pain: {max_pain['price_vs_max_pain']:+.1f}%",
                f"- Expiration: {max_pain['expiration']}",
            ]
        )
    else:
        lines.append(f"Max pain unavailable: {max_pain['error']}")

    lines.extend(
        [
            "",
            "## Interpretation",
            pc_analysis["interpretation"],
            "",
            "## Key Levels",
            "- P/C > 1.2: Bearish sentiment (contrarian bullish)",
            "- P/C < 0.7: Bullish sentiment (contrarian bearish)",
            "- Price typically gravitates toward max pain at expiration",
        ]
    )

    return "\n".join(lines)


@tool
def get_earnings_analysis(ticker: str) -> str:
    """
    Analyze earnings history and track record.

    Args:
        ticker: Stock ticker

    Returns:
        Earnings beat/miss history and patterns
    """
    analysis = EarningsAnalyzer.analyze_earnings_history(ticker)

    if "error" in analysis:
        return f"Error: {analysis['error']}"

    lines = [
        f"# Earnings Analysis: {ticker}",
        "",
        "## Historical Performance",
        f"- Quarters Analyzed: {analysis['quarters_analyzed']}",
        f"- Beats: {analysis['beats']}",
        f"- Misses: {analysis['misses']}",
        f"- Beat Rate: {analysis['beat_rate']:.0%}",
        f"- Average Surprise: {analysis['avg_surprise_pct']:+.1f}%",
        "",
        "## Recent Quarters",
        "| Quarter | Surprise |",
        "|---------|----------|",
    ]

    for i, surprise in enumerate(analysis["recent_surprises"]):
        lines.append(f"| Q{i + 1} | {surprise:+.1f}% |")

    lines.extend(
        [
            "",
            analysis["interpretation"],
            "",
            "## Trading Implications",
            f"- {'Strong' if analysis['beat_rate'] > 0.75 else 'Moderate' if analysis['beat_rate'] > 0.5 else 'Weak'} earnings track record",
            f"- {'Typically beats' if analysis['avg_surprise_pct'] > 0 else 'Typically misses'} by {abs(analysis['avg_surprise_pct']):.1f}%",
        ]
    )

    return "\n".join(lines)


@tool
def get_yield_curve_analysis() -> str:
    """
    Analyze the Treasury yield curve for recession signals.

    Returns:
        Yield curve analysis and recession indicators
    """
    client = FREDClient()

    end_date = datetime.now(UTC)
    start_date = end_date - timedelta(days=365 * 10)

    # Get yield data
    yields = client.get_multiple_series(
        ["DGS1MO", "DGS3MO", "DGS6MO", "DGS1", "DGS2", "DGS5", "DGS10", "DGS30", "T10Y2Y"],
        start_date,
        end_date,
    )

    lines = ["# Treasury Yield Curve Analysis", "", "## Current Yields"]

    if not yields.empty:
        latest = yields.iloc[-1]

        lines.extend(["| Maturity | Yield |", "|----------|-------|"])

        maturity_names = {
            "DGS1MO": "1 Month",
            "DGS3MO": "3 Month",
            "DGS6MO": "6 Month",
            "DGS1": "1 Year",
            "DGS2": "2 Year",
            "DGS5": "5 Year",
            "DGS10": "10 Year",
            "DGS30": "30 Year",
        }

        for col, name in maturity_names.items():
            if col in latest.index:
                lines.append(f"| {name} | {latest[col]:.2f}% |")

        # Analyze spread
        if "T10Y2Y" in yields.columns:
            spread = yields["T10Y2Y"].iloc[-1]
            spread_1y = yields["T10Y2Y"].iloc[-252] if len(yields) > 252 else spread

            lines.extend(
                [
                    "",
                    "## 10Y-2Y Spread (Inversion Signal)",
                    f"- Current Spread: {spread:.2f}%",
                    f"- 1 Year Ago: {spread_1y:.2f}%",
                    f"- Status: {'⚠️ INVERTED' if spread < 0 else '✅ Normal'}",
                    "",
                    "## Historical Context",
                    "- Yield curve inversion has preceded every recession since 1970",
                    "- Average lead time: 12-18 months before recession",
                    "- Not every inversion leads to recession",
                    "",
                    "## Current Assessment",
                ]
            )

            if spread < -0.5:
                lines.append("⚠️ **Deeply inverted** - High recession probability in 6-18 months")
            elif spread < 0:
                lines.append("⚠️ **Inverted** - Elevated recession risk")
            elif spread < 0.5:
                lines.append("📊 **Flat curve** - Economic slowdown possible")
            else:
                lines.append("✅ **Normal curve** - No inversion signal")
    else:
        lines.append("Unable to fetch yield data")

    return "\n".join(lines)
