"""
Machine Learning Prediction Pipeline

Advanced ML models for stock return prediction and alpha generation.
Includes feature engineering, model training, and ensemble methods.
"""

import warnings
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum

import numpy as np
import pandas as pd

from src.utils.logger import get_logger

logger = get_logger(__name__)

# Suppress sklearn warnings
warnings.filterwarnings("ignore", category=FutureWarning)
warnings.filterwarnings("ignore", category=UserWarning)


class ModelType(StrEnum):
    """Available ML model types."""

    XGBOOST = "xgboost"
    RANDOM_FOREST = "random_forest"
    GRADIENT_BOOSTING = "gradient_boosting"
    LINEAR = "linear"
    RIDGE = "ridge"
    LASSO = "lasso"
    ELASTIC_NET = "elastic_net"
    LSTM = "lstm"
    ENSEMBLE = "ensemble"


class PredictionTarget(StrEnum):
    """Prediction targets."""

    RETURN_1D = "return_1d"  # Next day return
    RETURN_5D = "return_5d"  # 5-day return
    RETURN_20D = "return_20d"  # 20-day (monthly) return
    DIRECTION = "direction"  # Up/Down classification
    VOLATILITY = "volatility"  # Future volatility


@dataclass
class FeatureConfig:
    """Feature engineering configuration."""

    # Price-based features
    use_returns: bool = True
    use_momentum: bool = True
    use_volatility: bool = True
    use_trend: bool = True

    # Technical indicators
    use_rsi: bool = True
    use_macd: bool = True
    use_bollinger: bool = True
    use_atr: bool = True

    # Volume features
    use_volume: bool = True
    use_obv: bool = True

    # Fundamental features (if available)
    use_fundamentals: bool = False

    # Lookback periods
    return_periods: list[int] = field(default_factory=lambda: [1, 5, 10, 20, 60])
    momentum_periods: list[int] = field(default_factory=lambda: [5, 10, 20, 60])
    volatility_periods: list[int] = field(default_factory=lambda: [5, 10, 20])


@dataclass
class ModelResult:
    """ML model training/prediction results."""

    model_type: ModelType
    target: PredictionTarget

    # Training metrics
    train_score: float
    test_score: float

    # Classification metrics (if applicable)
    accuracy: float = None
    precision: float = None
    recall: float = None
    f1_score: float = None

    # Regression metrics (if applicable)
    mse: float = None
    mae: float = None
    r_squared: float = None

    # Feature importance
    feature_importance: dict[str, float] = field(default_factory=dict)

    # Predictions
    predictions: pd.Series = None


class FeatureEngineer:
    """
    Creates ML features from market data.

    Generates technical, fundamental, and derived features
    for stock return prediction.
    """

    def __init__(self, config: FeatureConfig = None):
        self.config = config or FeatureConfig()

    def _add_return_features(
        self, features: pd.DataFrame, df: pd.DataFrame, price_col: str
    ) -> None:
        """Add return features for each configured period."""
        for period in self.config.return_periods:
            features[f"return_{period}d"] = df[price_col].pct_change(period)

    def _add_momentum_features(
        self, features: pd.DataFrame, df: pd.DataFrame, price_col: str
    ) -> None:
        """Add momentum and range position features."""
        for period in self.config.momentum_periods:
            features[f"momentum_{period}d"] = df[price_col].pct_change(period)
            rolling_max = df[price_col].rolling(period).max()
            rolling_min = df[price_col].rolling(period).min()
            range_pos = (df[price_col] - rolling_min) / (rolling_max - rolling_min + 1e-8)
            features[f"range_position_{period}d"] = range_pos

    def _add_volatility_features(
        self, features: pd.DataFrame, df: pd.DataFrame, price_col: str
    ) -> None:
        """Add volatility and volatility ratio features."""
        returns = df[price_col].pct_change()
        for period in self.config.volatility_periods:
            features[f"volatility_{period}d"] = returns.rolling(period).std()
            if period > 5:
                vol_short = returns.rolling(5).std()
                vol_long = returns.rolling(period).std()
                features[f"vol_ratio_5_{period}"] = vol_short / (vol_long + 1e-8)

    def _add_trend_features(self, features: pd.DataFrame, df: pd.DataFrame, price_col: str) -> None:
        """Add moving average, crossover, and trend slope features."""
        for period in [5, 10, 20, 50, 200]:
            if len(df) >= period:
                ma = df[price_col].rolling(period).mean()
                features[f"ma_{period}"] = df[price_col] / ma - 1

        if len(df) >= 50:
            ma_10 = df[price_col].rolling(10).mean()
            ma_50 = df[price_col].rolling(50).mean()
            features["ma_cross_10_50"] = (ma_10 > ma_50).astype(int)

        for period in [10, 20]:
            features[f"trend_slope_{period}d"] = self._rolling_slope(df[price_col], period)

    def _add_rsi_features(self, features: pd.DataFrame, df: pd.DataFrame, price_col: str) -> None:
        """Add RSI features for multiple periods."""
        for period in [7, 14, 21]:
            features[f"rsi_{period}"] = self._calculate_rsi(df[price_col], period)

    def _add_macd_features(self, features: pd.DataFrame, df: pd.DataFrame, price_col: str) -> None:
        """Add MACD features."""
        macd, signal, hist = self._calculate_macd(df[price_col])
        features["macd"] = macd
        features["macd_signal"] = signal
        features["macd_hist"] = hist

    def _add_bollinger_features(
        self, features: pd.DataFrame, df: pd.DataFrame, price_col: str
    ) -> None:
        """Add Bollinger Band features."""
        for period in [10, 20]:
            ma = df[price_col].rolling(period).mean()
            std = df[price_col].rolling(period).std()
            upper = ma + 2 * std
            lower = ma - 2 * std
            features[f"bb_position_{period}"] = (df[price_col] - lower) / (upper - lower + 1e-8)
            features[f"bb_width_{period}"] = (upper - lower) / (ma + 1e-8)

    def _add_atr_features(self, features: pd.DataFrame, df: pd.DataFrame) -> None:
        """Add ATR features if OHLC data is available."""
        if all(c in df.columns for c in ["High", "Low", "Close"]):
            for period in [7, 14]:
                features[f"atr_{period}"] = self._calculate_atr(df, period)

    def _add_volume_features(
        self, features: pd.DataFrame, df: pd.DataFrame, price_col: str
    ) -> None:
        """Add volume-based features."""
        if "Volume" not in df.columns:
            return
        features["volume_change_1d"] = df["Volume"].pct_change()
        features["volume_change_5d"] = df["Volume"].pct_change(5)
        for period in [10, 20]:
            vol_ma = df["Volume"].rolling(period).mean()
            features[f"volume_ratio_{period}d"] = df["Volume"] / (vol_ma + 1)
        features["price_volume_corr_20d"] = df[price_col].rolling(20).corr(df["Volume"])

    def _add_obv_features(self, features: pd.DataFrame, df: pd.DataFrame, price_col: str) -> None:
        """Add On-Balance Volume features."""
        if "Volume" not in df.columns:
            return
        features["obv"] = self._calculate_obv(df[price_col], df["Volume"])
        features["obv_change_5d"] = features["obv"].pct_change(5)

    def _add_calendar_features(self, features: pd.DataFrame, df: pd.DataFrame) -> None:
        """Add cyclical calendar features."""
        features["day_of_week"] = df.index.dayofweek
        features["month"] = df.index.month
        features["day_sin"] = np.sin(2 * np.pi * features["day_of_week"] / 7)
        features["day_cos"] = np.cos(2 * np.pi * features["day_of_week"] / 7)
        features["month_sin"] = np.sin(2 * np.pi * features["month"] / 12)
        features["month_cos"] = np.cos(2 * np.pi * features["month"] / 12)
        features = features.drop(["day_of_week", "month"], axis=1)  # pandas 3.0 compatible

    def _add_target(
        self, features: pd.DataFrame, df: pd.DataFrame, price_col: str, target: PredictionTarget
    ) -> None:
        """Add target variable with proper shift to prevent look-ahead bias."""
        if target == PredictionTarget.RETURN_1D:
            features["target"] = df[price_col].pct_change(1).shift(-1)
        elif target == PredictionTarget.RETURN_5D:
            features["target"] = df[price_col].pct_change(5).shift(-5)
        elif target == PredictionTarget.RETURN_20D:
            features["target"] = df[price_col].pct_change(20).shift(-20)
        elif target == PredictionTarget.DIRECTION:
            features["target"] = (df[price_col].pct_change(1).shift(-1) > 0).astype(int)
        elif target == PredictionTarget.VOLATILITY:
            returns = df[price_col].pct_change()
            features["target"] = returns.rolling(20).std().shift(-20)

    def create_features(
        self,
        data: pd.DataFrame,
        include_target: bool = True,
        target: PredictionTarget = PredictionTarget.RETURN_1D,
    ) -> pd.DataFrame:
        """
        Create feature matrix from price/volume data.

        Args:
            data: OHLCV DataFrame with DatetimeIndex
            include_target: Whether to include target variable
            target: Target variable type

        Returns:
            DataFrame with features (and target if requested)
        """
        df = data.copy()
        features = pd.DataFrame(index=df.index)

        # Handle multi-level columns (from yfinance)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)

        # Ensure we have required columns
        price_col = "Close" if "Close" in df.columns else df.columns[0]

        # Apply feature groups based on config flags
        if self.config.use_returns:
            self._add_return_features(features, df, price_col)
        if self.config.use_momentum:
            self._add_momentum_features(features, df, price_col)
        if self.config.use_volatility:
            self._add_volatility_features(features, df, price_col)
        if self.config.use_trend:
            self._add_trend_features(features, df, price_col)
        if self.config.use_rsi:
            self._add_rsi_features(features, df, price_col)
        if self.config.use_macd:
            self._add_macd_features(features, df, price_col)
        if self.config.use_bollinger:
            self._add_bollinger_features(features, df, price_col)
        if self.config.use_atr:
            self._add_atr_features(features, df)
        if self.config.use_volume:
            self._add_volume_features(features, df, price_col)
        if self.config.use_obv:
            self._add_obv_features(features, df, price_col)

        # Calendar features (always added)
        self._add_calendar_features(features, df)

        # Target variable
        if include_target:
            self._add_target(features, df, price_col, target)

        # Drop NaN rows (this also removes rows where we don't have future data)
        features = features.dropna()

        return features

    def _rolling_slope(self, series: pd.Series, window: int) -> pd.Series:
        """Calculate rolling linear regression slope."""

        def slope(y):
            if len(y) < window:
                return np.nan
            x = np.arange(len(y))
            return np.polyfit(x, y, 1)[0]

        return series.rolling(window).apply(slope, raw=True)

    def _calculate_rsi(self, prices: pd.Series, period: int = 14) -> pd.Series:
        """Calculate Relative Strength Index."""
        delta = prices.diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
        rs = gain / (loss + 1e-8)
        return 100 - (100 / (1 + rs))

    def _calculate_macd(
        self, prices: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9
    ) -> tuple[pd.Series, pd.Series, pd.Series]:
        """Calculate MACD indicator."""
        ema_fast = prices.ewm(span=fast, adjust=False).mean()
        ema_slow = prices.ewm(span=slow, adjust=False).mean()
        macd = ema_fast - ema_slow
        macd_signal = macd.ewm(span=signal, adjust=False).mean()
        macd_hist = macd - macd_signal
        return macd, macd_signal, macd_hist

    def _calculate_atr(self, data: pd.DataFrame, period: int = 14) -> pd.Series:
        """Calculate Average True Range."""
        high = data["High"]
        low = data["Low"]
        close = data["Close"]

        tr1 = high - low
        tr2 = abs(high - close.shift())
        tr3 = abs(low - close.shift())
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)

        return tr.rolling(period).mean()

    def _calculate_obv(self, prices: pd.Series, volume: pd.Series) -> pd.Series:
        """Calculate On-Balance Volume."""
        direction = np.sign(prices.diff())
        return (direction * volume).cumsum()


class MLPredictor:
    """
    Machine learning predictor for stock returns.

    Supports multiple model types and ensemble methods.
    """

    def __init__(
        self,
        model_type: ModelType = ModelType.XGBOOST,
        target: PredictionTarget = PredictionTarget.RETURN_1D,
    ):
        self.model_type = model_type
        self.target = target
        self.model = None
        self.feature_names: list[str] = []
        self.feature_engineer = FeatureEngineer()
        self._is_classifier = target == PredictionTarget.DIRECTION

    def _create_model(self):
        """Create ML model based on type."""
        if self.model_type == ModelType.XGBOOST:
            try:
                import xgboost as xgb

                if self._is_classifier:
                    return xgb.XGBClassifier(
                        n_estimators=100,
                        max_depth=6,
                        learning_rate=0.1,
                        subsample=0.8,
                        colsample_bytree=0.8,
                        random_state=42,
                        use_label_encoder=False,
                        eval_metric="logloss",
                    )
                else:
                    return xgb.XGBRegressor(
                        n_estimators=100,
                        max_depth=6,
                        learning_rate=0.1,
                        subsample=0.8,
                        colsample_bytree=0.8,
                        random_state=42,
                    )
            except ImportError:
                logger.warning("XGBoost not available, falling back to Random Forest")
                self.model_type = ModelType.RANDOM_FOREST

        if self.model_type == ModelType.RANDOM_FOREST:
            from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor

            if self._is_classifier:
                return RandomForestClassifier(
                    n_estimators=100, max_depth=10, random_state=42, n_jobs=-1
                )
            else:
                return RandomForestRegressor(
                    n_estimators=100, max_depth=10, random_state=42, n_jobs=-1
                )

        elif self.model_type == ModelType.GRADIENT_BOOSTING:
            from sklearn.ensemble import GradientBoostingClassifier, GradientBoostingRegressor

            if self._is_classifier:
                return GradientBoostingClassifier(
                    n_estimators=100, max_depth=5, learning_rate=0.1, random_state=42
                )
            else:
                return GradientBoostingRegressor(
                    n_estimators=100, max_depth=5, learning_rate=0.1, random_state=42
                )

        elif self.model_type == ModelType.RIDGE:
            from sklearn.linear_model import Ridge, RidgeClassifier

            if self._is_classifier:
                return RidgeClassifier(alpha=1.0)
            else:
                return Ridge(alpha=1.0)

        elif self.model_type == ModelType.LASSO:
            from sklearn.linear_model import Lasso, LogisticRegression

            if self._is_classifier:
                return LogisticRegression(penalty="l1", solver="saga", C=1.0)
            else:
                return Lasso(alpha=0.01)

        else:
            # Default to linear
            from sklearn.linear_model import LinearRegression, LogisticRegression

            if self._is_classifier:
                return LogisticRegression()
            else:
                return LinearRegression()

    def train(
        self,
        data: pd.DataFrame,
        test_size: float = 0.2,
        feature_config: FeatureConfig = None,
        purge_gap: int = 5,  # Gap between train and test to prevent leakage
    ) -> ModelResult:
        """
        Train the model on historical data with proper time-series handling.

        Args:
            data: OHLCV DataFrame
            test_size: Fraction of data for testing
            feature_config: Custom feature configuration
            purge_gap: Number of observations to skip between train/test (prevents leakage)

        Returns:
            ModelResult with training metrics
        """
        if feature_config:
            self.feature_engineer = FeatureEngineer(feature_config)

        # Create features
        features = self.feature_engineer.create_features(
            data, include_target=True, target=self.target
        )

        if len(features) < 50:
            raise ValueError("Insufficient data for training")

        # Split features and target
        X = features.drop("target", axis=1)
        y = features["target"]

        self.feature_names = list(X.columns)

        # Time-based split with purging gap (NOT random - critical for time series!)
        split_idx = int(len(X) * (1 - test_size))

        # Add purge gap to prevent information leakage
        X_train = X.iloc[: split_idx - purge_gap]
        y_train = y.iloc[: split_idx - purge_gap]
        X_test = X.iloc[split_idx:]
        y_test = y.iloc[split_idx:]

        # Scale features using RobustScaler (handles outliers better)
        from sklearn.preprocessing import RobustScaler

        self._scaler = RobustScaler()
        X_train_scaled = self._scaler.fit_transform(X_train)
        X_test_scaled = self._scaler.transform(X_test)

        # Create and train model
        self.model = self._create_model()
        self.model.fit(X_train_scaled, y_train)

        # Evaluate
        train_score = self.model.score(X_train_scaled, y_train)
        test_score = self.model.score(X_test_scaled, y_test)

        # Predictions
        predictions = self.model.predict(X_test_scaled)

        # Calculate metrics
        result = ModelResult(
            model_type=self.model_type,
            target=self.target,
            train_score=train_score,
            test_score=test_score,
            predictions=pd.Series(predictions, index=y_test.index),
        )

        if self._is_classifier:
            from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score

            result.accuracy = accuracy_score(y_test, predictions)
            result.precision = precision_score(y_test, predictions, zero_division=0)
            result.recall = recall_score(y_test, predictions, zero_division=0)
            result.f1_score = f1_score(y_test, predictions, zero_division=0)
        else:
            from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

            result.mse = mean_squared_error(y_test, predictions)
            result.mae = mean_absolute_error(y_test, predictions)
            result.r_squared = r2_score(y_test, predictions)

        # Feature importance
        if hasattr(self.model, "feature_importances_"):
            importance = dict(zip(self.feature_names, self.model.feature_importances_))
            result.feature_importance = dict(
                sorted(importance.items(), key=lambda x: x[1], reverse=True)[:20]
            )

        return result

    def predict(self, data: pd.DataFrame) -> pd.Series:
        """
        Make predictions on new data.

        Args:
            data: OHLCV DataFrame

        Returns:
            Series of predictions
        """
        if self.model is None:
            raise ValueError("Model not trained. Call train() first.")

        if not hasattr(self, "_scaler") or self._scaler is None:
            raise ValueError("Scaler not initialized. Call train() first.")

        features = self.feature_engineer.create_features(
            data, include_target=False, target=self.target
        )

        # Use the scaler fitted during training (critical for consistency)
        X_scaled = self._scaler.transform(features)

        predictions = self.model.predict(X_scaled)
        return pd.Series(predictions, index=features.index)


class EnsemblePredictor:
    """
    Ensemble of multiple ML models for robust predictions.
    """

    def __init__(
        self,
        models: list[ModelType] = None,
        target: PredictionTarget = PredictionTarget.RETURN_1D,
        voting: str = "mean",  # 'mean', 'median', 'weighted'
    ):
        if models is None:
            models = [ModelType.XGBOOST, ModelType.RANDOM_FOREST, ModelType.GRADIENT_BOOSTING]

        self.predictors = [MLPredictor(m, target) for m in models]
        self.target = target
        self.voting = voting
        self.weights: list[float] = []

    def train(self, data: pd.DataFrame, test_size: float = 0.2) -> dict[str, ModelResult]:
        """Train all models in the ensemble."""
        results = {}
        scores = []

        for predictor in self.predictors:
            try:
                result = predictor.train(data, test_size)
                results[predictor.model_type.value] = result
                scores.append(result.test_score)
            except Exception as e:
                logger.warning(f"Failed to train {predictor.model_type}: {e}")
                scores.append(0)

        # Set weights based on test scores
        total = sum(max(0, s) for s in scores) or 1
        self.weights = [max(0, s) / total for s in scores]

        return results

    def predict(self, data: pd.DataFrame) -> pd.Series:
        """Make ensemble predictions."""
        predictions = []

        for predictor in self.predictors:
            try:
                pred = predictor.predict(data)
                predictions.append(pred)
            except Exception as e:
                logger.warning(f"Prediction failed for {predictor.model_type}: {e}")

        if not predictions:
            raise ValueError("All predictors failed")

        # Align predictions
        aligned = pd.concat(predictions, axis=1).dropna()

        if self.voting == "mean":
            return aligned.mean(axis=1)
        elif self.voting == "median":
            return aligned.median(axis=1)
        elif self.voting == "weighted":
            weights = self.weights[: len(predictions)]
            weighted = aligned.mul(weights, axis=1)
            return weighted.sum(axis=1)
        else:
            return aligned.mean(axis=1)


# ============================================================================
# SMOLAGENTS TOOLS
# ============================================================================

from smolagents import tool


@tool
def train_stock_predictor(
    ticker: str, target: str = "return_1d", model: str = "xgboost", years: int = 3
) -> str:
    """
    Train an ML model to predict stock returns.

    Args:
        ticker: Stock ticker to train on
        target: Prediction target ("return_1d", "return_5d", "direction")
        model: Model type ("xgboost", "random_forest", "gradient_boosting")
        years: Years of training data

    Returns:
        Training results and feature importance
    """
    import yfinance as yf

    # Map strings to enums
    target_map = {
        "return_1d": PredictionTarget.RETURN_1D,
        "return_5d": PredictionTarget.RETURN_5D,
        "return_20d": PredictionTarget.RETURN_20D,
        "direction": PredictionTarget.DIRECTION,
        "volatility": PredictionTarget.VOLATILITY,
    }
    model_map = {
        "xgboost": ModelType.XGBOOST,
        "random_forest": ModelType.RANDOM_FOREST,
        "gradient_boosting": ModelType.GRADIENT_BOOSTING,
        "ridge": ModelType.RIDGE,
        "lasso": ModelType.LASSO,
    }

    pred_target = target_map.get(target, PredictionTarget.RETURN_1D)
    model_type = model_map.get(model.lower(), ModelType.XGBOOST)

    # Download data
    end_date = datetime.now(UTC)
    start_date = end_date - timedelta(days=years * 365)

    data = yf.download(ticker, start=start_date, end=end_date, progress=False)
    if data.empty:
        return f"No data found for {ticker}"

    # Train model
    predictor = MLPredictor(model_type=model_type, target=pred_target)

    try:
        result = predictor.train(data)
    except Exception as e:
        return f"Training failed: {e}"

    # Format output
    lines = [
        f"# ML Model Training: {ticker}",
        f"**Model:** {model_type.value}",
        f"**Target:** {pred_target.value}",
        "",
        "## Model Performance",
        f"- Training Score: {result.train_score:.4f}",
        f"- Test Score: {result.test_score:.4f}",
    ]

    if result.accuracy is not None:
        lines.extend(
            [
                "",
                "## Classification Metrics",
                f"- Accuracy: {result.accuracy:.2%}",
                f"- Precision: {result.precision:.2%}",
                f"- Recall: {result.recall:.2%}",
                f"- F1 Score: {result.f1_score:.2%}",
            ]
        )
    else:
        lines.extend(
            [
                "",
                "## Regression Metrics",
                f"- MSE: {result.mse:.6f}",
                f"- MAE: {result.mae:.4f}",
                f"- R²: {result.r_squared:.4f}",
            ]
        )

    if result.feature_importance:
        lines.extend(
            [
                "",
                "## Top 10 Important Features",
                "| Feature | Importance |",
                "|---------|------------|",
            ]
        )
        for feat, imp in list(result.feature_importance.items())[:10]:
            lines.append(f"| {feat} | {imp:.4f} |")

    return "\n".join(lines)


@tool
def train_ensemble_predictor(ticker: str, target: str = "return_1d", years: int = 3) -> str:
    """
    Train an ensemble of ML models for more robust predictions.

    Args:
        ticker: Stock ticker
        target: Prediction target ("return_1d", "return_5d", "direction")
        years: Years of training data

    Returns:
        Ensemble training results
    """
    import yfinance as yf

    target_map = {
        "return_1d": PredictionTarget.RETURN_1D,
        "return_5d": PredictionTarget.RETURN_5D,
        "direction": PredictionTarget.DIRECTION,
    }
    pred_target = target_map.get(target, PredictionTarget.RETURN_1D)

    end_date = datetime.now(UTC)
    start_date = end_date - timedelta(days=years * 365)

    data = yf.download(ticker, start=start_date, end=end_date, progress=False)
    if data.empty:
        return f"No data found for {ticker}"

    # Train ensemble
    ensemble = EnsemblePredictor(target=pred_target)

    try:
        results = ensemble.train(data)
    except Exception as e:
        return f"Training failed: {e}"

    # Format output
    lines = [
        f"# Ensemble Model Training: {ticker}",
        f"**Target:** {pred_target.value}",
        "",
        "## Individual Model Performance",
        "| Model | Train Score | Test Score | Weight |",
        "|-------|-------------|------------|--------|",
    ]

    for i, (name, result) in enumerate(results.items()):
        weight = ensemble.weights[i] if i < len(ensemble.weights) else 0
        lines.append(
            f"| {name} | {result.train_score:.4f} | {result.test_score:.4f} | {weight:.2%} |"
        )

    # Best model
    best_model = max(results.items(), key=lambda x: x[1].test_score)
    lines.extend(
        [
            "",
            f"**Best Individual Model:** {best_model[0]} (Score: {best_model[1].test_score:.4f})",
            "",
            "## Top Features (from best model)",
            "| Feature | Importance |",
            "|---------|------------|",
        ]
    )

    for feat, imp in list(best_model[1].feature_importance.items())[:5]:
        lines.append(f"| {feat} | {imp:.4f} |")

    return "\n".join(lines)


@tool
def get_ml_features_explanation() -> str:
    """
    Get explanation of ML features used in stock prediction.

    Returns:
        Detailed explanation of features
    """
    return """
# ML Features for Stock Prediction

## Price-Based Features
- **return_Xd**: X-day price returns
- **momentum_Xd**: Price momentum over X days
- **range_position_Xd**: Price position relative to X-day high-low range

## Technical Indicators
- **RSI (7, 14, 21)**: Relative Strength Index at various periods
- **MACD**: Moving Average Convergence Divergence
- **Bollinger Bands**: Price position and band width
- **ATR**: Average True Range for volatility

## Trend Features
- **MA distances**: Price relative to moving averages (5, 10, 20, 50, 200)
- **MA crossovers**: Golden/death cross signals
- **Trend slope**: Linear regression slope of prices

## Volatility Features
- **volatility_Xd**: Rolling standard deviation of returns
- **vol_ratio**: Short-term vs long-term volatility ratio

## Volume Features
- **volume_change**: Volume momentum
- **volume_ratio**: Volume relative to average
- **OBV**: On-Balance Volume

## Cyclical Features
- **day_sin/cos**: Day of week (encoded cyclically)
- **month_sin/cos**: Month (encoded cyclically)

## Tips for Better Predictions
1. More data = better model (aim for 3+ years)
2. XGBoost usually outperforms for tabular data
3. Ensemble methods reduce overfitting
4. Feature importance reveals what drives returns
5. Direction prediction often easier than magnitude
"""
