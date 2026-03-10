"""Tests for ValuationModelRegistry — src/models/valuation_registry.py

Covers:
- AssetClassCategory & ValuationModelID enums
- ModelMeta dataclass
- Registry lookup: get_models_for_asset_class, get_default_weights
- Validation: is_model_applicable, validate_model_for_asset
- Auto-detection: detect_asset_class
"""

from src.models.valuation_registry import (
    AssetClassCategory,
    ModelMeta,
    ValuationModelID,
    detect_asset_class,
    get_default_weights,
    get_models_for_asset_class,
    is_model_applicable,
    validate_model_for_asset,
)

# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class TestAssetClassCategory:
    def test_has_expected_members(self):
        assert "equity" in [e.value for e in AssetClassCategory]
        assert "etf" in [e.value for e in AssetClassCategory]
        assert "crypto" in [e.value for e in AssetClassCategory]
        assert "forex" in [e.value for e in AssetClassCategory]

    def test_string_enum(self):
        assert AssetClassCategory.EQUITY == "equity"
        assert str(AssetClassCategory.CRYPTO) == "crypto"


class TestValuationModelID:
    def test_equity_models_present(self):
        ids = [e.value for e in ValuationModelID]
        assert "dcf" in ids
        assert "ddm" in ids
        assert "comparable" in ids
        assert "residual_income" in ids
        assert "epv" in ids

    def test_crypto_models_present(self):
        ids = [e.value for e in ValuationModelID]
        assert "crypto_nvt" in ids
        assert "crypto_stock_to_flow" in ids

    def test_etf_models_present(self):
        ids = [e.value for e in ValuationModelID]
        assert "etf_nav" in ids
        assert "etf_expense_ratio" in ids

    def test_forex_models_present(self):
        ids = [e.value for e in ValuationModelID]
        assert "forex_ppp" in ids
        assert "forex_irp" in ids


# ---------------------------------------------------------------------------
# Registry lookups
# ---------------------------------------------------------------------------


class TestGetModelsForAssetClass:
    def test_equity_returns_models(self):
        models = get_models_for_asset_class("equity")
        assert len(models) >= 4
        assert all(isinstance(m, ModelMeta) for m in models)

    def test_crypto_returns_models(self):
        models = get_models_for_asset_class("crypto")
        assert len(models) >= 3
        model_ids = [m.model_id.value for m in models]
        assert "crypto_nvt" in model_ids
        assert "crypto_stock_to_flow" in model_ids

    def test_etf_returns_models(self):
        models = get_models_for_asset_class("etf")
        assert len(models) >= 3

    def test_forex_returns_models(self):
        models = get_models_for_asset_class("forex")
        assert len(models) >= 2

    def test_unknown_asset_class_falls_back(self):
        # Unknown classes resolve to equity via _PARENT_CLASS_MAP fallback
        models = get_models_for_asset_class("unicorn")
        # Should return equity models (fallback) or empty
        assert isinstance(models, list)

    def test_case_insensitive(self):
        upper = get_models_for_asset_class("EQUITY")
        lower = get_models_for_asset_class("equity")
        assert len(upper) == len(lower)


class TestGetDefaultWeights:
    def test_equity_weights_sum_to_one(self):
        w = get_default_weights("equity")
        assert abs(sum(w.values()) - 1.0) < 0.01

    def test_crypto_weights_sum_to_one(self):
        w = get_default_weights("crypto")
        assert abs(sum(w.values()) - 1.0) < 0.01

    def test_unknown_falls_back(self):
        w = get_default_weights("alien")
        # Unknown classes fall back to equity
        assert isinstance(w, dict)


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


class TestIsModelApplicable:
    def test_dcf_applicable_to_equity(self):
        assert is_model_applicable("dcf", "equity") is True

    def test_dcf_not_applicable_to_crypto(self):
        assert is_model_applicable("dcf", "crypto") is False

    def test_crypto_nvt_applicable_to_crypto(self):
        assert is_model_applicable("crypto_nvt", "crypto") is True

    def test_crypto_nvt_not_applicable_to_equity(self):
        assert is_model_applicable("crypto_nvt", "equity") is False

    def test_etf_nav_applicable_to_etf(self):
        assert is_model_applicable("etf_nav", "etf") is True

    def test_forex_ppp_applicable_to_forex(self):
        assert is_model_applicable("forex_ppp", "forex") is True


class TestValidateModelForAsset:
    def test_valid_combination(self):
        ok, reason = validate_model_for_asset("dcf", "equity")
        assert ok is True
        assert reason == ""

    def test_invalid_combination(self):
        ok, reason = validate_model_for_asset("dcf", "crypto")
        assert ok is False
        assert "not applicable" in reason.lower()

    def test_returns_applicable_models_in_reason(self):
        ok, reason = validate_model_for_asset("dcf", "crypto")
        assert "crypto_nvt" in reason


# ---------------------------------------------------------------------------
# Auto-detection
# ---------------------------------------------------------------------------


class TestDetectAssetClass:
    def test_btc_is_crypto(self):
        assert detect_asset_class("BTC") == "crypto"

    def test_btc_usd_is_crypto(self):
        assert detect_asset_class("BTC-USD") == "crypto"

    def test_eth_is_crypto(self):
        assert detect_asset_class("ETH") == "crypto"

    def test_spy_is_etf(self):
        assert detect_asset_class("SPY") == "etf"

    def test_qqq_is_etf(self):
        assert detect_asset_class("QQQ") == "etf"

    def test_voo_is_etf(self):
        assert detect_asset_class("VOO") == "etf"

    def test_eurusd_is_forex(self):
        assert detect_asset_class("EURUSD") == "forex"

    def test_usdjpy_is_forex(self):
        assert detect_asset_class("USDJPY") == "forex"

    def test_aapl_is_equity(self):
        assert detect_asset_class("AAPL") == "equity"

    def test_msft_is_equity(self):
        assert detect_asset_class("MSFT") == "equity"

    # ── Commodity detection (Batch 3) ────────────────────────────────

    def test_gold_futures_suffix(self):
        assert detect_asset_class("GC=F") == "commodity"

    def test_crude_oil_futures_suffix(self):
        assert detect_asset_class("CL=F") == "commodity"

    def test_commodity_prefix(self):
        assert detect_asset_class("COMMODITY:GC") == "commodity"

    def test_cmdty_prefix(self):
        assert detect_asset_class("CMDTY:CL") == "commodity"

    def test_well_known_commodity_gld(self):
        assert detect_asset_class("GLD") == "commodity"

    def test_well_known_commodity_slv(self):
        assert detect_asset_class("SLV") == "commodity"

    def test_well_known_commodity_uso(self):
        assert detect_asset_class("USO") == "commodity"

    def test_well_known_commodity_dbc(self):
        assert detect_asset_class("DBC") == "commodity"

    # ── Fixed income detection (Batch 3) ─────────────────────────────

    def test_tlt_is_fixed_income(self):
        assert detect_asset_class("TLT") == "fixed_income"

    def test_bnd_is_fixed_income(self):
        assert detect_asset_class("BND") == "fixed_income"

    def test_agg_is_fixed_income(self):
        assert detect_asset_class("AGG") == "fixed_income"

    def test_hyg_is_fixed_income(self):
        assert detect_asset_class("HYG") == "fixed_income"

    def test_tip_is_fixed_income(self):
        assert detect_asset_class("TIP") == "fixed_income"

    def test_bond_suffix(self):
        assert detect_asset_class("US10Y.BOND") == "fixed_income"
