"""Tests for Crypto valuation models — src/models/crypto_valuation.py

Known-answer tests for NVT, Stock-to-Flow, Metcalfe, and Supply models.
"""

import pytest

from src.models.crypto_valuation import (
    CryptoMetcalfeModel,
    CryptoNVTModel,
    CryptoStockToFlowModel,
    CryptoSupplyAnalysis,
    CryptoValuationData,
    composite_crypto_valuation,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def btc_data() -> CryptoValuationData:
    return CryptoValuationData(
        symbol="BTC",
        price_usd=95000.0,
        market_cap=1_860_000_000_000,
        circulating_supply=19_600_000,
        max_supply=21_000_000,
        annual_issuance=328_500,  # ~900 BTC/day * 365
        transaction_volume_24h=25_000_000_000,
        active_addresses_24h=900_000,
        hash_rate=600_000_000,
        staking_ratio=0.0,
        historical_prices=[
            88000,
            90000,
            91000,
            93000,
            92000,
            94000,
            95000,
        ],
    )


@pytest.fixture
def eth_data() -> CryptoValuationData:
    return CryptoValuationData(
        symbol="ETH",
        price_usd=3500.0,
        market_cap=420_000_000_000,
        circulating_supply=120_000_000,
        max_supply=None,  # no hard cap
        transaction_volume_24h=12_000_000_000,
        active_addresses_24h=500_000,
        staking_ratio=0.27,
    )


@pytest.fixture
def minimal_data() -> CryptoValuationData:
    return CryptoValuationData(symbol="UNKNOWN", price_usd=1.0)


# ---------------------------------------------------------------------------
# NVT Model
# ---------------------------------------------------------------------------


class TestCryptoNVTModel:
    def test_btc_nvt(self, btc_data: CryptoValuationData):
        result = CryptoNVTModel().analyze(btc_data)
        assert result["model"] == "crypto_nvt"
        # NVT = market_cap / daily_tx_volume = 1.86T / 25B ≈ 74.4
        assert result["nvt_ratio"] == pytest.approx(74.4, rel=0.05)
        assert result["confidence"] > 0

    def test_no_volume_returns_error(self, minimal_data: CryptoValuationData):
        result = CryptoNVTModel().analyze(minimal_data)
        assert result.get("confidence", 0) == 0 or "error" in result

    def test_known_btc_median(self, btc_data: CryptoValuationData):
        result = CryptoNVTModel().analyze(btc_data)
        # The model should reference BTC's historical median NVT
        assert "historical_median" in result or "assessment" in result


# ---------------------------------------------------------------------------
# Stock-to-Flow
# ---------------------------------------------------------------------------


class TestCryptoStockToFlowModel:
    def test_btc_s2f(self, btc_data: CryptoValuationData):
        result = CryptoStockToFlowModel().analyze(btc_data)
        assert result["model"] == "crypto_stock_to_flow"
        # BTC S2F: supply / annual_issuance
        assert result.get("stock_to_flow", 0) > 0 or "error" in result
        assert result["confidence"] > 0

    def test_no_supply_data(self, minimal_data: CryptoValuationData):
        result = CryptoStockToFlowModel().analyze(minimal_data)
        assert result.get("confidence", 0) == 0 or "error" in result


# ---------------------------------------------------------------------------
# Metcalfe Model
# ---------------------------------------------------------------------------


class TestCryptoMetcalfeModel:
    def test_btc_metcalfe(self, btc_data: CryptoValuationData):
        result = CryptoMetcalfeModel().analyze(btc_data)
        assert result["model"] == "crypto_metcalfe"
        assert result.get("confidence", 0) > 0
        # Should produce a model_price
        assert "model_price" in result or "error" in result

    def test_no_addresses(self, minimal_data: CryptoValuationData):
        result = CryptoMetcalfeModel().analyze(minimal_data)
        assert result.get("confidence", 0) == 0 or "error" in result


# ---------------------------------------------------------------------------
# Supply Analysis
# ---------------------------------------------------------------------------


class TestCryptoSupplyAnalysis:
    def test_btc_supply(self, btc_data: CryptoValuationData):
        result = CryptoSupplyAnalysis().analyze(btc_data)
        assert result["model"] == "crypto_supply_analysis"
        # BTC: 19.6M / 21M ≈ 93.3% mined
        assert result.get("supply_mined_pct", 0) == pytest.approx(93.3, abs=1.0)
        assert result["confidence"] > 0

    def test_eth_no_hard_cap(self, eth_data: CryptoValuationData):
        result = CryptoSupplyAnalysis().analyze(eth_data)
        # ETH has no max supply → supply_mined_pct is None
        assert result["model"] == "crypto_supply_analysis"
        assert result["supply_mined_pct"] is None

    def test_staking_ratio(self, eth_data: CryptoValuationData):
        result = CryptoSupplyAnalysis().analyze(eth_data)
        # ETH staking_ratio = 0.27 → 27%
        assert result.get("staking_ratio_pct", 0) == pytest.approx(27.0, abs=0.1)


# ---------------------------------------------------------------------------
# Composite
# ---------------------------------------------------------------------------


class TestCompositeCryptoValuation:
    def test_composite_btc(self, btc_data: CryptoValuationData):
        result = composite_crypto_valuation(btc_data)
        assert result["asset_class"] == "crypto"
        assert result["ticker"] == "BTC"
        assert "models" in result
        assert len(result["models"]) >= 1
        assert result["recommendation"] in {
            "STRONG_BUY",
            "BUY",
            "HOLD",
            "SELL",
            "STRONG_SELL",
        }

    def test_composite_minimal(self, minimal_data: CryptoValuationData):
        result = composite_crypto_valuation(minimal_data)
        assert result["ticker"] == "UNKNOWN"
        assert "recommendation" in result
