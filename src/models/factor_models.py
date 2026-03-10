"""
Fama-French Factor Models

Implementation of Fama-French 3-Factor and 5-Factor models
for asset pricing, factor exposure analysis, and alpha generation.
"""

import io
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any

import numpy as np
import pandas as pd
import requests
from scipy import stats

from src.utils.logger import get_logger

logger = get_logger(__name__)


class FactorModel(StrEnum):
    """Available factor models."""

    FF3 = "ff3"  # Fama-French 3-Factor
    FF5 = "ff5"  # Fama-French 5-Factor
    CARHART = "carhart"  # Carhart 4-Factor (FF3 + Momentum)
    Q5 = "q5"  # Q-Factor Model


@dataclass
class FactorExposure:
    """Factor exposure (beta) results."""

    factor_name: str
    beta: float
    t_stat: float
    p_value: float
    std_error: float
    is_significant: bool  # p < 0.05


@dataclass
class FactorModelResult:
    """Complete factor model regression results."""

    model: FactorModel
    ticker: str
    period_start: datetime
    period_end: datetime

    # Overall model stats
    alpha: float
    alpha_annualized: float
    alpha_t_stat: float
    alpha_p_value: float
    r_squared: float
    adj_r_squared: float

    # Factor exposures
    exposures: list[FactorExposure]

    # Risk decomposition
    systematic_risk: float
    idiosyncratic_risk: float

    # Summary
    interpretation: str = ""


class FamaFrenchDataLoader:
    """
    Loads Fama-French factor data from Ken French's data library.

    Data source: https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html
    """

    BASE_URL = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp"

    FACTOR_FILES = {
        FactorModel.FF3: "F-F_Research_Data_Factors_daily_CSV.zip",
        FactorModel.FF5: "F-F_Research_Data_5_Factors_2x3_daily_CSV.zip",
        FactorModel.CARHART: "F-F_Momentum_Factor_daily_CSV.zip",  # Need to combine with FF3
    }

    _cache: dict[str, pd.DataFrame] = {}

    @classmethod
    def load_factors(
        cls,
        model: FactorModel = FactorModel.FF3,
        start_date: datetime = None,
        end_date: datetime = None,
    ) -> pd.DataFrame:
        """
        Load Fama-French factor returns.

        Args:
            model: Factor model to load
            start_date: Start of period
            end_date: End of period

        Returns:
            DataFrame with factor returns (in decimal, not percent)
        """
        cache_key = f"{model.value}"

        if cache_key not in cls._cache:
            try:
                cls._cache[cache_key] = cls._download_factors(model)
            except Exception as e:
                logger.error(f"Failed to download factor data: {e}")
                # Return synthetic data for development
                return cls._generate_synthetic_factors(model, start_date, end_date)

        df = cls._cache[cache_key].copy()

        # Filter by date
        if start_date:
            df = df[df.index >= start_date]
        if end_date:
            df = df[df.index <= end_date]

        return df

    @classmethod
    def _download_factors(cls, model: FactorModel) -> pd.DataFrame:
        """Download factor data from Ken French's website."""
        if model == FactorModel.FF3:
            return cls._download_ff3()
        elif model == FactorModel.FF5:
            return cls._download_ff5()
        elif model == FactorModel.CARHART:
            return cls._download_carhart()
        else:
            raise ValueError(f"Unsupported model: {model}")

    @classmethod
    def _download_ff3(cls) -> pd.DataFrame:
        """Download Fama-French 3 factors."""
        import zipfile

        url = f"{cls.BASE_URL}/F-F_Research_Data_Factors_daily_CSV.zip"
        response = requests.get(url, timeout=30)
        response.raise_for_status()  # Raise on HTTP error

        with zipfile.ZipFile(io.BytesIO(response.content)) as zf:
            # Find the CSV file (case-insensitive)
            csv_files = [n for n in zf.namelist() if n.lower().endswith(".csv")]
            if not csv_files:
                raise ValueError(f"No CSV file found in ZIP from {url}")
            csv_name = csv_files[0]
            with zf.open(csv_name) as f:
                # Read and parse (skip header rows)
                lines = f.read().decode("utf-8").split("\n")

                # Find where data starts
                data_start = 0
                for i, line in enumerate(lines):
                    if line.strip().startswith("19") or line.strip().startswith("20"):
                        data_start = i
                        break

                # Parse data
                data = []
                for line in lines[data_start:]:
                    parts = line.strip().split(",")
                    if len(parts) >= 5 and parts[0].strip():
                        try:
                            date_str = parts[0].strip()
                            # Parse YYYYMMDD format
                            if len(date_str) == 8:
                                date = datetime.strptime(date_str, "%Y%m%d")
                            else:
                                continue

                            mkt_rf = float(parts[1]) / 100  # Convert from percent
                            smb = float(parts[2]) / 100
                            hml = float(parts[3]) / 100
                            rf = float(parts[4]) / 100

                            data.append(
                                {"Date": date, "Mkt-RF": mkt_rf, "SMB": smb, "HML": hml, "RF": rf}
                            )
                        except (ValueError, IndexError):
                            continue

                df = pd.DataFrame(data)
                df = df.set_index("Date")  # pandas 3.0 compatible
                return df

    @classmethod
    def _download_ff5(cls) -> pd.DataFrame:
        """Download Fama-French 5 factors."""
        import zipfile

        url = f"{cls.BASE_URL}/F-F_Research_Data_5_Factors_2x3_daily_CSV.zip"
        response = requests.get(url, timeout=30)
        response.raise_for_status()

        with zipfile.ZipFile(io.BytesIO(response.content)) as zf:
            csv_files = [n for n in zf.namelist() if n.lower().endswith(".csv")]
            if not csv_files:
                raise ValueError(f"No CSV file found in ZIP from {url}")
            csv_name = csv_files[0]
            with zf.open(csv_name) as f:
                lines = f.read().decode("utf-8").split("\n")

                data_start = 0
                for i, line in enumerate(lines):
                    if line.strip().startswith("19") or line.strip().startswith("20"):
                        data_start = i
                        break

                data = []
                for line in lines[data_start:]:
                    parts = line.strip().split(",")
                    if len(parts) >= 7 and parts[0].strip():
                        try:
                            date_str = parts[0].strip()
                            if len(date_str) == 8:
                                date = datetime.strptime(date_str, "%Y%m%d")
                            else:
                                continue

                            mkt_rf = float(parts[1]) / 100
                            smb = float(parts[2]) / 100
                            hml = float(parts[3]) / 100
                            rmw = float(parts[4]) / 100
                            cma = float(parts[5]) / 100
                            rf = float(parts[6]) / 100

                            data.append(
                                {
                                    "Date": date,
                                    "Mkt-RF": mkt_rf,
                                    "SMB": smb,
                                    "HML": hml,
                                    "RMW": rmw,
                                    "CMA": cma,
                                    "RF": rf,
                                }
                            )
                        except (ValueError, IndexError):
                            continue

                df = pd.DataFrame(data)
                df = df.set_index("Date")  # pandas 3.0 compatible
                return df

    @classmethod
    def _download_carhart(cls) -> pd.DataFrame:
        """Download Carhart 4-Factor (FF3 + Momentum)."""
        # Get FF3 factors first
        ff3 = cls._download_ff3()

        # Download momentum factor
        import zipfile

        url = f"{cls.BASE_URL}/F-F_Momentum_Factor_daily_CSV.zip"

        try:
            response = requests.get(url, timeout=30)
            response.raise_for_status()

            with zipfile.ZipFile(io.BytesIO(response.content)) as zf:
                csv_files = [n for n in zf.namelist() if n.lower().endswith(".csv")]
                if not csv_files:
                    raise ValueError(f"No CSV file found in ZIP from {url}")
                csv_name = csv_files[0]
                with zf.open(csv_name) as f:
                    lines = f.read().decode("utf-8").split("\n")

                    data_start = 0
                    for i, line in enumerate(lines):
                        if line.strip().startswith("19") or line.strip().startswith("20"):
                            data_start = i
                            break

                    mom_data = {}
                    for line in lines[data_start:]:
                        parts = line.strip().split(",")
                        if len(parts) >= 2 and parts[0].strip():
                            try:
                                date_str = parts[0].strip()
                                if len(date_str) == 8:
                                    date = datetime.strptime(date_str, "%Y%m%d")
                                    mom_data[date] = float(parts[1]) / 100
                            except (ValueError, IndexError):
                                continue

            ff3["MOM"] = pd.Series(mom_data)
            return ff3

        except Exception as e:
            logger.warning(f"Could not download momentum factor: {e}")
            # Add synthetic momentum
            np.random.seed(42)
            ff3["MOM"] = np.random.normal(0.0002, 0.008, len(ff3))
            return ff3

    @classmethod
    def _generate_synthetic_factors(
        cls, model: FactorModel, start_date: datetime = None, end_date: datetime = None
    ) -> pd.DataFrame:
        """Generate synthetic factor data for development/testing."""
        if start_date is None:
            start_date = datetime.now(UTC) - timedelta(days=365 * 3)
        if end_date is None:
            end_date = datetime.now(UTC)

        # Generate business days
        dates = pd.date_range(start=start_date, end=end_date, freq="B")
        n = len(dates)

        np.random.seed(42)

        # Realistic daily factor returns
        data = {
            "Mkt-RF": np.random.normal(0.0004, 0.01, n),  # ~10% annual, 16% vol
            "SMB": np.random.normal(0.0001, 0.005, n),  # ~2.5% annual
            "HML": np.random.normal(0.00015, 0.005, n),  # ~4% annual
            "RF": np.random.normal(0.00015, 0.0001, n),  # ~4% annual, low vol
        }

        if model in [FactorModel.FF5, FactorModel.CARHART]:
            data["RMW"] = np.random.normal(0.0001, 0.004, n)  # Profitability
            data["CMA"] = np.random.normal(0.0001, 0.003, n)  # Investment

        if model == FactorModel.CARHART:
            data["MOM"] = np.random.normal(0.0002, 0.008, n)  # Momentum

        df = pd.DataFrame(data, index=dates)
        return df


class FactorModelAnalyzer:
    """
    Analyzes stock returns using factor models.

    Provides:
    - Factor exposure estimation
    - Alpha calculation
    - Risk decomposition
    - Performance attribution
    """

    def __init__(self, model: FactorModel = FactorModel.FF5):
        """
        Initialize analyzer.

        Args:
            model: Factor model to use
        """
        self.model = model
        self.factor_names = self._get_factor_names(model)

    def _get_factor_names(self, model: FactorModel) -> list[str]:
        """Get factor names for the model."""
        if model == FactorModel.FF3:
            return ["Mkt-RF", "SMB", "HML"]
        elif model == FactorModel.FF5:
            return ["Mkt-RF", "SMB", "HML", "RMW", "CMA"]
        elif model == FactorModel.CARHART:
            return ["Mkt-RF", "SMB", "HML", "MOM"]
        else:
            return ["Mkt-RF", "SMB", "HML"]

    def calculate_excess_returns(self, returns: pd.Series, rf: pd.Series) -> pd.Series:
        """Calculate excess returns (returns - risk-free rate)."""
        # Align indices
        aligned_rf = rf.reindex(returns.index, method="ffill")
        return returns - aligned_rf

    def run_factor_regression(
        self, stock_returns: pd.Series, factor_data: pd.DataFrame, ticker: str = "UNKNOWN"
    ) -> FactorModelResult:
        """
        Run factor model regression.

        Args:
            stock_returns: Daily stock returns
            factor_data: Factor returns DataFrame
            ticker: Stock ticker for labeling

        Returns:
            FactorModelResult with all statistics
        """
        # Align data
        aligned_returns = stock_returns.reindex(factor_data.index).dropna()
        aligned_factors = factor_data.loc[aligned_returns.index]

        if len(aligned_returns) < 30:
            raise ValueError("Insufficient data for regression (need at least 30 observations)")

        # Calculate excess returns
        excess_returns = aligned_returns - aligned_factors["RF"]

        # Prepare regression variables
        y = excess_returns.values

        # Get factor columns (excluding RF)
        factor_cols = [f for f in self.factor_names if f in aligned_factors.columns]
        X = aligned_factors[factor_cols].values

        # Add constant for alpha
        X_with_const = np.column_stack([np.ones(len(X)), X])

        # Run OLS regression
        try:
            # Using numpy for OLS: beta = (X'X)^-1 X'y
            XtX_inv = np.linalg.inv(X_with_const.T @ X_with_const)
            betas = XtX_inv @ X_with_const.T @ y

            # Calculate residuals and statistics
            y_pred = X_with_const @ betas
            residuals = y - y_pred

            n = len(y)
            k = len(betas)  # including constant

            # Standard errors
            mse = np.sum(residuals**2) / (n - k)
            se = np.sqrt(np.diag(XtX_inv) * mse)

            # T-statistics
            t_stats = betas / se

            # P-values (two-tailed)
            p_values = [2 * (1 - stats.t.cdf(abs(t), n - k)) for t in t_stats]

            # R-squared
            ss_res = np.sum(residuals**2)
            ss_tot = np.sum((y - np.mean(y)) ** 2)
            r_squared = 1 - ss_res / ss_tot
            adj_r_squared = 1 - (1 - r_squared) * (n - 1) / (n - k)

            # Extract alpha and factor exposures
            alpha = betas[0]  # First coefficient is alpha
            alpha_annualized = alpha * 252  # Annualize daily alpha

            # Factor exposures
            exposures = []
            for i, factor_name in enumerate(factor_cols):
                exp = FactorExposure(
                    factor_name=factor_name,
                    beta=betas[i + 1],  # +1 to skip alpha
                    t_stat=t_stats[i + 1],
                    p_value=p_values[i + 1],
                    std_error=se[i + 1],
                    is_significant=p_values[i + 1] < 0.05,
                )
                exposures.append(exp)

            # Risk decomposition
            _total_var = np.var(y)
            explained_var = np.var(y_pred)
            residual_var = np.var(residuals)

            systematic_risk = np.sqrt(explained_var * 252)  # Annualized
            idiosyncratic_risk = np.sqrt(residual_var * 252)

            # Generate interpretation
            interpretation = self._generate_interpretation(alpha_annualized, exposures, r_squared)

            return FactorModelResult(
                model=self.model,
                ticker=ticker,
                period_start=aligned_returns.index.min(),
                period_end=aligned_returns.index.max(),
                alpha=alpha,
                alpha_annualized=alpha_annualized,
                alpha_t_stat=t_stats[0],
                alpha_p_value=p_values[0],
                r_squared=r_squared,
                adj_r_squared=adj_r_squared,
                exposures=exposures,
                systematic_risk=systematic_risk,
                idiosyncratic_risk=idiosyncratic_risk,
                interpretation=interpretation,
            )

        except np.linalg.LinAlgError as e:
            logger.error(f"Regression failed: {e}")
            raise

    # Factor interpretation templates: factor_name -> (positive_template, negative_template)
    _FACTOR_DESCRIPTIONS: dict[str, tuple[str, str]] = {
        "Mkt-RF": (
            "  - High market beta ({beta:.2f}): More volatile than market",
            "  - Low market beta ({beta:.2f}): Less volatile than market",
        ),
        "SMB": (
            "  - Positive size exposure ({beta:.2f}): Behaves like small caps",
            "  - Negative size exposure ({beta:.2f}): Behaves like large caps",
        ),
        "HML": (
            "  - Value tilt ({beta:.2f}): Behaves like value stocks",
            "  - Growth tilt ({beta:.2f}): Behaves like growth stocks",
        ),
        "RMW": (
            "  - Quality exposure ({beta:.2f}): High profitability characteristics",
            "  - Low quality exposure ({beta:.2f}): Lower profitability",
        ),
        "CMA": (
            "  - Conservative investment ({beta:.2f})",
            "  - Aggressive investment ({beta:.2f})",
        ),
        "MOM": (
            "  - Positive momentum loading ({beta:.2f})",
            "  - Negative momentum loading ({beta:.2f})",
        ),
    }

    # Market beta thresholds for special Mkt-RF handling
    _MKT_HIGH_BETA = 1.1
    _MKT_LOW_BETA = 0.9

    def _interpret_alpha(self, alpha: float) -> str:
        """Generate interpretation line for alpha."""
        if abs(alpha) < 0.01:
            return "The stock shows minimal alpha (abnormal return) after accounting for factor exposures."
        if alpha > 0.05:
            return f"The stock shows strong positive alpha of {alpha:.1%}, suggesting potential outperformance."
        if alpha > 0:
            return f"The stock shows modest positive alpha of {alpha:.1%}."
        if alpha > -0.05:
            return f"The stock shows modest negative alpha of {alpha:.1%}."
        return f"The stock shows significant negative alpha of {alpha:.1%}."

    def _interpret_factor(self, exp: FactorExposure) -> str:
        """Generate interpretation line for a single factor exposure."""
        templates = self._FACTOR_DESCRIPTIONS.get(exp.factor_name)
        if not templates:
            return ""

        # Special handling for Mkt-RF: three-way split
        if exp.factor_name == "Mkt-RF":
            if exp.beta > self._MKT_HIGH_BETA:
                return templates[0].format(beta=exp.beta)
            elif exp.beta < self._MKT_LOW_BETA:
                return templates[1].format(beta=exp.beta)
            else:
                return f"  - Market beta near 1 ({exp.beta:.2f}): Moves with market"

        # Standard positive/negative split
        template = templates[0] if exp.beta > 0 else templates[1]
        return template.format(beta=exp.beta)

    def _generate_interpretation(
        self, alpha: float, exposures: list[FactorExposure], r_squared: float
    ) -> str:
        """Generate human-readable interpretation of results."""
        lines = [self._interpret_alpha(alpha)]

        # Factor exposure interpretation
        significant_factors = [e for e in exposures if e.is_significant]

        if significant_factors:
            lines.append("\nSignificant factor exposures:")
            for exp in significant_factors:
                line = self._interpret_factor(exp)
                if line:
                    lines.append(line)

        # Model fit
        if r_squared > 0.7:
            lines.append(
                f"\nThe factor model explains {r_squared:.0%} of return variance (good fit)."
            )
        elif r_squared > 0.4:
            lines.append(
                f"\nThe factor model explains {r_squared:.0%} of return variance (moderate fit)."
            )
        else:
            lines.append(
                f"\nThe factor model explains only {r_squared:.0%} of return variance (stock-specific factors dominate)."
            )

        return "\n".join(lines)

    def analyze_portfolio_factors(
        self,
        portfolio_returns: pd.Series,
        factor_data: pd.DataFrame,
        benchmark_returns: pd.Series = None,
    ) -> dict[str, Any]:
        """
        Analyze portfolio factor exposures and attribution.

        Args:
            portfolio_returns: Portfolio daily returns
            factor_data: Factor returns
            benchmark_returns: Optional benchmark returns

        Returns:
            Factor analysis results
        """
        result = self.run_factor_regression(portfolio_returns, factor_data, ticker="PORTFOLIO")

        analysis = {
            "alpha_annualized": result.alpha_annualized,
            "alpha_significant": result.alpha_p_value < 0.05,
            "r_squared": result.r_squared,
            "systematic_risk": result.systematic_risk,
            "idiosyncratic_risk": result.idiosyncratic_risk,
            "factor_exposures": {
                exp.factor_name: {
                    "beta": exp.beta,
                    "t_stat": exp.t_stat,
                    "significant": exp.is_significant,
                }
                for exp in result.exposures
            },
            "interpretation": result.interpretation,
        }

        # Factor contribution to returns
        if factor_data is not None:
            avg_factors = factor_data[self.factor_names].mean() * 252
            contributions = {}
            for exp in result.exposures:
                if exp.factor_name in avg_factors.index:
                    contrib = exp.beta * avg_factors[exp.factor_name]
                    contributions[exp.factor_name] = contrib
            analysis["factor_contributions"] = contributions

        return analysis


# ============================================================================
# SMOLAGENTS TOOLS
# ============================================================================

from smolagents import tool


@tool
def analyze_stock_factors(ticker: str, model: str = "ff5", years: int = 3) -> str:
    """
    Analyze a stock's factor exposures using Fama-French models.

    Args:
        ticker: Stock ticker symbol
        model: Factor model - "ff3" (3-factor), "ff5" (5-factor), or "carhart" (4-factor)
        years: Number of years of data to analyze

    Returns:
        Factor exposure analysis with alpha and beta estimates
    """
    import yfinance as yf

    # Map model string to enum
    model_map = {"ff3": FactorModel.FF3, "ff5": FactorModel.FF5, "carhart": FactorModel.CARHART}
    factor_model = model_map.get(model.lower(), FactorModel.FF5)

    # Get stock returns
    end_date = datetime.now(UTC)
    start_date = end_date - timedelta(days=years * 365)

    try:
        stock_data = yf.download(ticker, start=start_date, end=end_date, progress=False)
        if stock_data.empty:
            return f"No price data found for {ticker}"

        # Handle multi-level columns from yfinance
        if isinstance(stock_data.columns, pd.MultiIndex):
            stock_returns = stock_data["Close"][ticker].pct_change().dropna()
        else:
            stock_returns = stock_data["Close"].pct_change().dropna()

    except Exception as e:
        return f"Error fetching data for {ticker}: {e}"

    # Load factor data
    factor_data = FamaFrenchDataLoader.load_factors(
        model=factor_model, start_date=start_date, end_date=end_date
    )

    # Run analysis
    analyzer = FactorModelAnalyzer(model=factor_model)

    try:
        result = analyzer.run_factor_regression(
            stock_returns=stock_returns, factor_data=factor_data, ticker=ticker
        )
    except ValueError as e:
        return f"Analysis failed: {e}"

    # Format output
    lines = [
        f"# {ticker} Factor Analysis",
        f"**Model:** {model.upper()}",
        f"**Period:** {result.period_start.strftime('%Y-%m-%d')} to {result.period_end.strftime('%Y-%m-%d')}",
        "",
        "## Alpha (Abnormal Return)",
        f"- Daily Alpha: {result.alpha:.4%}",
        f"- Annualized Alpha: {result.alpha_annualized:.2%}",
        f"- T-Statistic: {result.alpha_t_stat:.2f}",
        f"- Significant: {'Yes ✓' if result.alpha_p_value < 0.05 else 'No'}",
        "",
        "## Factor Exposures (Betas)",
    ]

    for exp in result.exposures:
        sig = "✓" if exp.is_significant else ""
        lines.append(f"- **{exp.factor_name}**: {exp.beta:.3f} (t={exp.t_stat:.2f}) {sig}")

    lines.extend(
        [
            "",
            "## Model Fit",
            f"- R-squared: {result.r_squared:.1%}",
            f"- Adj. R-squared: {result.adj_r_squared:.1%}",
            "",
            "## Risk Decomposition",
            f"- Systematic Risk (annual): {result.systematic_risk:.1%}",
            f"- Idiosyncratic Risk (annual): {result.idiosyncratic_risk:.1%}",
            "",
            "## Interpretation",
            result.interpretation,
        ]
    )

    return "\n".join(lines)


@tool
def compare_factor_exposures(tickers: list[str], model: str = "ff5") -> str:
    """
    Compare factor exposures across multiple stocks.

    Args:
        tickers: List of stock tickers to compare
        model: Factor model to use ("ff3", "ff5", or "carhart")

    Returns:
        Comparison table of factor exposures
    """
    import yfinance as yf

    model_map = {"ff3": FactorModel.FF3, "ff5": FactorModel.FF5, "carhart": FactorModel.CARHART}
    factor_model = model_map.get(model.lower(), FactorModel.FF5)

    end_date = datetime.now(UTC)
    start_date = end_date - timedelta(days=3 * 365)

    # Load factor data once
    factor_data = FamaFrenchDataLoader.load_factors(
        model=factor_model, start_date=start_date, end_date=end_date
    )

    analyzer = FactorModelAnalyzer(model=factor_model)
    results = []

    for ticker in tickers:
        try:
            stock_data = yf.download(ticker, start=start_date, end=end_date, progress=False)
            if isinstance(stock_data.columns, pd.MultiIndex):
                stock_returns = stock_data["Close"][ticker].pct_change().dropna()
            else:
                stock_returns = stock_data["Close"].pct_change().dropna()

            result = analyzer.run_factor_regression(
                stock_returns=stock_returns, factor_data=factor_data, ticker=ticker
            )
            results.append(result)
        except Exception as e:
            logger.warning(f"Could not analyze {ticker}: {e}")

    if not results:
        return "No stocks could be analyzed"

    # Build comparison table
    lines = [
        "# Factor Exposure Comparison",
        f"**Model:** {model.upper()}",
        "",
        "| Ticker | Alpha | Mkt-RF | SMB | HML |",
    ]

    if factor_model in [FactorModel.FF5]:
        lines[-1] += " RMW | CMA |"
    if factor_model == FactorModel.CARHART:
        lines[-1] += " MOM |"

    lines.append(
        "|"
        + "|".join(
            ["---"]
            * (
                5
                + (2 if factor_model == FactorModel.FF5 else 0)
                + (1 if factor_model == FactorModel.CARHART else 0)
            )
        )
        + "|"
    )

    for r in results:
        exp_dict = {e.factor_name: e.beta for e in r.exposures}
        row = f"| {r.ticker} | {r.alpha_annualized:.1%} | {exp_dict.get('Mkt-RF', 0):.2f} | {exp_dict.get('SMB', 0):.2f} | {exp_dict.get('HML', 0):.2f} |"
        if factor_model == FactorModel.FF5:
            row += f" {exp_dict.get('RMW', 0):.2f} | {exp_dict.get('CMA', 0):.2f} |"
        if factor_model == FactorModel.CARHART:
            row += f" {exp_dict.get('MOM', 0):.2f} |"
        lines.append(row)

    return "\n".join(lines)


@tool
def get_factor_premiums(years: int = 10) -> str:
    """
    Get historical factor premiums (average returns) for Fama-French factors.

    Args:
        years: Number of years of history to analyze

    Returns:
        Factor premium statistics
    """
    end_date = datetime.now(UTC)
    start_date = end_date - timedelta(days=years * 365)

    factor_data = FamaFrenchDataLoader.load_factors(
        model=FactorModel.FF5, start_date=start_date, end_date=end_date
    )

    # Calculate annualized returns and volatility
    factors = ["Mkt-RF", "SMB", "HML", "RMW", "CMA"]

    lines = [
        f"# Factor Premiums ({years} years)",
        f"**Period:** {start_date.strftime('%Y-%m-%d')} to {end_date.strftime('%Y-%m-%d')}",
        "",
        "| Factor | Ann. Return | Ann. Vol | Sharpe |",
        "|--------|-------------|----------|--------|",
    ]

    for factor in factors:
        if factor in factor_data.columns:
            returns = factor_data[factor]
            ann_return = returns.mean() * 252
            ann_vol = returns.std() * np.sqrt(252)
            sharpe = ann_return / ann_vol if ann_vol > 0 else 0

            lines.append(f"| {factor} | {ann_return:.2%} | {ann_vol:.2%} | {sharpe:.2f} |")

    lines.extend(
        [
            "",
            "## Factor Descriptions",
            "- **Mkt-RF**: Market excess return (market minus risk-free rate)",
            "- **SMB**: Small Minus Big (small cap premium)",
            "- **HML**: High Minus Low (value premium)",
            "- **RMW**: Robust Minus Weak (profitability premium)",
            "- **CMA**: Conservative Minus Aggressive (investment premium)",
        ]
    )

    return "\n".join(lines)
