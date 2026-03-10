"""Tests for src/models/ml_pipeline.py – FeatureEngineer, MLPredictor, EnsemblePredictor."""

import numpy as np
import pandas as pd
import pytest

from src.models.ml_pipeline import (
    EnsemblePredictor,
    FeatureConfig,
    FeatureEngineer,
    MLPredictor,
    ModelResult,
    ModelType,
    PredictionTarget,
)


@pytest.fixture
def ohlcv():
    """Synthetic OHLCV data (300 trading days)."""
    np.random.seed(42)
    dates = pd.date_range("2022-01-03", periods=300, freq="B")
    close = 100 + np.cumsum(np.random.randn(300) * 1.5)
    close = np.maximum(close, 10)  # keep positive
    return pd.DataFrame(
        {
            "Open": close - np.abs(np.random.randn(300) * 0.5),
            "High": close + np.abs(np.random.randn(300) * 1.0),
            "Low": close - np.abs(np.random.randn(300) * 1.0),
            "Close": close,
            "Volume": np.random.randint(1_000_000, 10_000_000, 300),
        },
        index=dates,
    )


# ── Enums & Dataclasses ─────────────────────────────────────────────────────


class TestEnums:
    def test_model_types(self):
        assert ModelType.XGBOOST.value == "xgboost"
        assert ModelType.RANDOM_FOREST.value == "random_forest"

    def test_prediction_targets(self):
        assert PredictionTarget.RETURN_1D.value == "return_1d"
        assert PredictionTarget.DIRECTION.value == "direction"


class TestFeatureConfig:
    def test_defaults(self):
        c = FeatureConfig()
        assert c.use_returns is True
        assert c.use_rsi is True
        assert 1 in c.return_periods


# ── FeatureEngineer ──────────────────────────────────────────────────────────


class TestFeatureEngineer:
    def test_create_features_shape(self, ohlcv):
        fe = FeatureEngineer()
        features = fe.create_features(ohlcv, include_target=True)
        assert "target" in features.columns
        assert len(features) > 50  # Should have many rows after NaN drop

    def test_create_features_no_target(self, ohlcv):
        fe = FeatureEngineer()
        features = fe.create_features(ohlcv, include_target=False)
        assert "target" not in features.columns

    def test_create_features_direction_target(self, ohlcv):
        fe = FeatureEngineer()
        features = fe.create_features(ohlcv, include_target=True, target=PredictionTarget.DIRECTION)
        assert features["target"].isin([0, 1]).all()

    def test_return_features(self, ohlcv):
        fe = FeatureEngineer(
            FeatureConfig(
                use_returns=True,
                use_momentum=False,
                use_volatility=False,
                use_trend=False,
                use_rsi=False,
                use_macd=False,
                use_bollinger=False,
                use_atr=False,
                use_volume=False,
                use_obv=False,
            )
        )
        features = fe.create_features(ohlcv, include_target=False)
        assert any("return_" in c for c in features.columns)

    def test_rsi_feature(self, ohlcv):
        fe = FeatureEngineer()
        features = fe.create_features(ohlcv, include_target=False)
        assert any("rsi_" in c for c in features.columns)

    def test_macd_feature(self, ohlcv):
        fe = FeatureEngineer()
        features = fe.create_features(ohlcv, include_target=False)
        assert "macd" in features.columns

    def test_bollinger_feature(self, ohlcv):
        fe = FeatureEngineer()
        features = fe.create_features(ohlcv, include_target=False)
        assert any("bb_position" in c for c in features.columns)

    def test_volume_feature(self, ohlcv):
        fe = FeatureEngineer()
        features = fe.create_features(ohlcv, include_target=False)
        assert any("volume_" in c for c in features.columns)

    def test_cyclical_features(self, ohlcv):
        fe = FeatureEngineer()
        features = fe.create_features(ohlcv, include_target=False)
        assert "day_sin" in features.columns
        assert "month_cos" in features.columns

    def test_no_nan_in_output(self, ohlcv):
        fe = FeatureEngineer()
        features = fe.create_features(ohlcv, include_target=True)
        assert not features.isnull().any().any()

    # ── Helper methods ──

    def test_calculate_rsi(self, ohlcv):
        fe = FeatureEngineer()
        rsi = fe._calculate_rsi(ohlcv["Close"], 14)
        valid = rsi.dropna()
        assert (valid >= 0).all()
        assert (valid <= 100).all()

    def test_calculate_macd(self, ohlcv):
        fe = FeatureEngineer()
        macd, signal, hist = fe._calculate_macd(ohlcv["Close"])
        assert len(macd) == len(ohlcv)
        assert len(signal) == len(ohlcv)

    def test_calculate_atr(self, ohlcv):
        fe = FeatureEngineer()
        atr = fe._calculate_atr(ohlcv, 14)
        valid = atr.dropna()
        assert (valid >= 0).all()

    def test_calculate_obv(self, ohlcv):
        fe = FeatureEngineer()
        obv = fe._calculate_obv(ohlcv["Close"], ohlcv["Volume"])
        assert len(obv) == len(ohlcv)


# ── MLPredictor ──────────────────────────────────────────────────────────────


class TestMLPredictor:
    def test_init(self):
        p = MLPredictor(ModelType.RANDOM_FOREST, PredictionTarget.RETURN_1D)
        assert p.model is None

    def test_train_random_forest(self, ohlcv):
        p = MLPredictor(ModelType.RANDOM_FOREST, PredictionTarget.RETURN_1D)
        result = p.train(ohlcv, test_size=0.2)
        assert isinstance(result, ModelResult)
        assert result.test_score is not None
        assert result.mse is not None
        assert result.feature_importance  # Should have feature importance

    def test_train_direction(self, ohlcv):
        p = MLPredictor(ModelType.RANDOM_FOREST, PredictionTarget.DIRECTION)
        result = p.train(ohlcv, test_size=0.2)
        assert result.accuracy is not None
        assert 0 <= result.accuracy <= 1

    def test_predict_after_train(self, ohlcv):
        p = MLPredictor(ModelType.RANDOM_FOREST, PredictionTarget.RETURN_1D)
        p.train(ohlcv)
        preds = p.predict(ohlcv)
        assert len(preds) > 0

    def test_predict_without_train(self, ohlcv):
        p = MLPredictor()
        with pytest.raises(ValueError, match="not trained"):
            p.predict(ohlcv)

    def test_train_ridge(self, ohlcv):
        p = MLPredictor(ModelType.RIDGE, PredictionTarget.RETURN_1D)
        result = p.train(ohlcv)
        assert result.test_score is not None

    def test_train_gradient_boosting(self, ohlcv):
        p = MLPredictor(ModelType.GRADIENT_BOOSTING, PredictionTarget.RETURN_1D)
        result = p.train(ohlcv)
        assert result.test_score is not None


# ── EnsemblePredictor ────────────────────────────────────────────────────────


class TestEnsemblePredictor:
    def test_init_defaults(self):
        e = EnsemblePredictor()
        assert len(e.predictors) == 3  # xgboost, rf, gb

    def test_train_ensemble(self, ohlcv):
        e = EnsemblePredictor(
            models=[ModelType.RANDOM_FOREST, ModelType.RIDGE],
            target=PredictionTarget.RETURN_1D,
        )
        results = e.train(ohlcv)
        assert len(results) >= 1
        assert len(e.weights) >= 1
        assert abs(sum(e.weights) - 1.0) < 0.01

    def test_predict_ensemble(self, ohlcv):
        e = EnsemblePredictor(
            models=[ModelType.RANDOM_FOREST, ModelType.RIDGE],
            target=PredictionTarget.RETURN_1D,
        )
        e.train(ohlcv)
        preds = e.predict(ohlcv)
        assert len(preds) > 0

    def test_voting_median(self, ohlcv):
        e = EnsemblePredictor(
            models=[ModelType.RANDOM_FOREST, ModelType.RIDGE],
            voting="median",
        )
        e.train(ohlcv)
        preds = e.predict(ohlcv)
        assert len(preds) > 0
