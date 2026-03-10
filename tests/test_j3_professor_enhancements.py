"""Tests for Phase J.3 — AI Professor Enhancements.

Covers:
  - J.3.1: Ratio ranges injected into AI Professor prompts
  - J.3.2: Strategy parameter guidance in prompts
  - J.3.3: ratio_ranges reference data (RATIO_RANGES, helpers)
  - J.3.4: Portfolio ratio comparison endpoint (compare-ratios)
"""

from __future__ import annotations

import importlib
import importlib.util
import sys
from pathlib import Path


def _import_analysis_module():
    """Import analysis.py directly (bypassing src.api.routes.__init__)
    to avoid the `cryptography` import chain that is broken locally."""
    mod_name = "_analysis_direct"
    if mod_name in sys.modules:
        return sys.modules[mod_name]
    spec = importlib.util.spec_from_file_location(
        mod_name,
        Path(__file__).resolve().parent.parent / "src" / "api" / "routes" / "analysis.py",
    )
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    try:
        spec.loader.exec_module(mod)
    except Exception:
        # If full module load fails due to external deps, fall back to
        # extracting only the pure functions we need via exec.
        pass
    return mod


def _get_pure_functions():
    """Extract _match_ratio_or_param and _build_professor_system_prompt
    by exec-ing only their source — avoids heavy import chain."""
    src_path = Path(__file__).resolve().parent.parent / "src" / "api" / "routes" / "analysis.py"
    source = src_path.read_text()

    # Locate and extract the helper functions
    ns: dict = {}
    exec(
        "from data.ratio_ranges import ("
        "    RATIO_RANGES, STRATEGY_PARAMETER_GUIDANCE,"
        "    format_ratio_context_for_prompt, format_parameter_guidance_for_prompt,"
        "    build_parameter_guidance_prompt_block,"
        ")",
        ns,
    )

    # Extract _match_ratio_or_param
    start = source.index("\ndef _match_ratio_or_param(")
    end = source.index("\ndef _build_professor_system_prompt(")
    exec(source[start:end], ns)

    # Extract _build_professor_system_prompt
    start = end
    # Find next top-level def after this function
    after = source.index("\ndef ", start + 10)
    exec(source[start:after], ns)

    return ns["_match_ratio_or_param"], ns["_build_professor_system_prompt"]


_match_ratio_or_param, _build_professor_system_prompt = _get_pure_functions()


# ===========================================================================
# J.3.3 — ratio_ranges reference data
# ===========================================================================


class TestRatioRangesData:
    """Verify the ratio_ranges module has correct shape and coverage."""

    def test_all_required_ratios_present(self):
        from data.ratio_ranges import RATIO_RANGES

        required = [
            "pe_ratio",
            "pb_ratio",
            "ps_ratio",
            "ev_ebitda",
            "roe",
            "roa",
            "roic",
            "operating_margin",
            "free_cash_flow_yield",
            "debt_to_equity",
            "current_ratio",
            "dividend_yield",
            "payout_ratio",
        ]
        for key in required:
            assert key in RATIO_RANGES, f"Missing ratio: {key}"

    def test_ratio_entry_shape(self):
        from data.ratio_ranges import RATIO_RANGES

        for key, entry in RATIO_RANGES.items():
            assert "name" in entry, f"{key} missing 'name'"
            assert "formula" in entry, f"{key} missing 'formula'"
            assert "market_average" in entry, f"{key} missing 'market_average'"
            assert "low" in entry, f"{key} missing 'low'"
            assert "high" in entry, f"{key} missing 'high'"
            assert "interpretation" in entry, f"{key} missing 'interpretation'"
            assert "sectors" in entry, f"{key} missing 'sectors'"
            assert isinstance(entry["sectors"], dict)
            assert len(entry["sectors"]) >= 5, f"{key} has fewer than 5 sectors"

    def test_sector_range_shape(self):
        from data.ratio_ranges import RATIO_RANGES

        for key, entry in RATIO_RANGES.items():
            for sector, rng in entry["sectors"].items():
                assert "low" in rng, f"{key}/{sector} missing 'low'"
                assert "typical" in rng, f"{key}/{sector} missing 'typical'"
                assert "high" in rng, f"{key}/{sector} missing 'high'"
                assert rng["low"] <= rng["typical"] <= rng["high"], (
                    f"{key}/{sector}: low({rng['low']}) <= typical({rng['typical']}) "
                    f"<= high({rng['high']}) violated"
                )

    def test_market_average_within_range(self):
        from data.ratio_ranges import RATIO_RANGES

        for key, entry in RATIO_RANGES.items():
            assert entry["low"] <= entry["market_average"] <= entry["high"], (
                f"{key}: market_average {entry['market_average']} not within "
                f"[{entry['low']}, {entry['high']}]"
            )


class TestRatioRangesHelpers:
    def test_get_ratio_info_known(self):
        from data.ratio_ranges import get_ratio_info

        info = get_ratio_info("pe_ratio")
        assert info is not None
        assert info["name"] == "Price-to-Earnings (P/E)"

    def test_get_ratio_info_unknown(self):
        from data.ratio_ranges import get_ratio_info

        assert get_ratio_info("nonexistent_ratio") is None

    def test_get_sector_range_known(self):
        from data.ratio_ranges import get_sector_range

        rng = get_sector_range("pe_ratio", "technology")
        assert rng is not None
        assert rng["typical"] == 30

    def test_get_sector_range_unknown_sector(self):
        from data.ratio_ranges import get_sector_range

        assert get_sector_range("pe_ratio", "martian_mining") is None

    def test_get_sector_range_unknown_ratio(self):
        from data.ratio_ranges import get_sector_range

        assert get_sector_range("xyz_ratio", "technology") is None

    def test_classify_ratio_value_low(self):
        from data.ratio_ranges import classify_ratio_value

        # PE < market low (10) → "low"
        assert classify_ratio_value("pe_ratio", 5) == "low"

    def test_classify_ratio_value_typical(self):
        from data.ratio_ranges import classify_ratio_value

        assert classify_ratio_value("pe_ratio", 20) == "typical"

    def test_classify_ratio_value_high(self):
        from data.ratio_ranges import classify_ratio_value

        assert classify_ratio_value("pe_ratio", 50) == "high"

    def test_classify_with_sector_context(self):
        from data.ratio_ranges import classify_ratio_value

        # PE 35 is high for market but typical for tech (20–50)
        assert classify_ratio_value("pe_ratio", 35, "technology") == "typical"

    def test_classify_unknown_ratio(self):
        from data.ratio_ranges import classify_ratio_value

        assert classify_ratio_value("unknown", 10) == "unknown"

    def test_format_ratio_context_for_prompt(self):
        from data.ratio_ranges import format_ratio_context_for_prompt

        text = format_ratio_context_for_prompt("pe_ratio")
        assert "Price-to-Earnings" in text
        assert "Technology" in text
        assert "Market average" in text
        assert "Sector benchmarks" in text

    def test_format_ratio_context_unknown(self):
        from data.ratio_ranges import format_ratio_context_for_prompt

        assert format_ratio_context_for_prompt("unknown") == ""

    def test_build_ratio_ranges_prompt_block(self):
        from data.ratio_ranges import build_ratio_ranges_prompt_block

        block = build_ratio_ranges_prompt_block()
        # Should contain all 13 ratios
        assert "Price-to-Earnings" in block
        assert "Return on Equity" in block
        assert "Dividend Yield" in block
        assert "Current Ratio" in block


# ===========================================================================
# J.3.2 — Strategy parameter guidance
# ===========================================================================


class TestParameterGuidance:
    def test_all_required_params_present(self):
        from data.ratio_ranges import STRATEGY_PARAMETER_GUIDANCE

        required = [
            "pe_max",
            "pb_max",
            "div_yield_min",
            "market_cap_min",
            "roe_min",
            "debt_equity_max",
            "max_drawdown_tolerance",
            "sharpe_min",
            "rebalance_frequency",
            "concentration_max",
        ]
        for key in required:
            assert key in STRATEGY_PARAMETER_GUIDANCE, f"Missing param: {key}"

    def test_param_entry_shape(self):
        from data.ratio_ranges import STRATEGY_PARAMETER_GUIDANCE

        for key, entry in STRATEGY_PARAMETER_GUIDANCE.items():
            assert "name" in entry
            assert "description" in entry
            for level in ("conservative", "moderate", "aggressive"):
                assert level in entry, f"{key} missing '{level}'"
                assert "value" in entry[level]
                assert "rationale" in entry[level]

    def test_format_parameter_guidance(self):
        from data.ratio_ranges import format_parameter_guidance_for_prompt

        text = format_parameter_guidance_for_prompt("pe_max")
        assert "Maximum P/E Ratio" in text
        assert "Conservative" in text
        assert "Aggressive" in text

    def test_format_unknown_param(self):
        from data.ratio_ranges import format_parameter_guidance_for_prompt

        assert format_parameter_guidance_for_prompt("nonexistent") == ""

    def test_build_full_guidance_block(self):
        from data.ratio_ranges import build_parameter_guidance_prompt_block

        block = build_parameter_guidance_prompt_block()
        assert "Maximum P/E Ratio" in block
        assert "Minimum Sharpe Ratio" in block
        assert "Maximum Position Size" in block


# ===========================================================================
# J.3.1 — Prompt enrichment with ratio ranges
# ===========================================================================


class TestPromptEnrichment:
    """Test that _match_ratio_or_param and _build_professor_system_prompt
    correctly detect known concepts and inject reference data."""

    def test_match_pe_ratio(self):
        ratio, param = _match_ratio_or_param("P/E Ratio")
        assert ratio == "pe_ratio"

    def test_match_price_to_earnings(self):
        ratio, _ = _match_ratio_or_param("Price to Earnings")
        assert ratio == "pe_ratio"

    def test_match_roe(self):
        ratio, _ = _match_ratio_or_param("Return on Equity")
        assert ratio == "roe"

    def test_match_dividend_yield(self):
        ratio, _ = _match_ratio_or_param("Dividend Yield")
        assert ratio == "dividend_yield"

    def test_match_ev_ebitda(self):
        ratio, _ = _match_ratio_or_param("EV/EBITDA")
        assert ratio == "ev_ebitda"

    def test_match_no_ratio(self):
        ratio, _ = _match_ratio_or_param("What is a stock?")
        assert ratio is None

    def test_match_param_pe_max(self):
        _, param = _match_ratio_or_param("pe_max setting")
        assert param == "pe_max"

    def test_match_param_by_display_name(self):
        _, param = _match_ratio_or_param("Maximum P/E Ratio")
        assert param == "pe_max"

    def test_prompt_includes_ratio_data(self):
        prompt = _build_professor_system_prompt("P/E Ratio")
        assert "REFERENCE DATA" in prompt
        assert "Technology" in prompt
        assert "sector" in prompt.lower()

    def test_prompt_includes_param_guidance(self):
        prompt = _build_professor_system_prompt("pe_max parameter")
        assert "PARAMETER GUIDANCE" in prompt
        assert "Conservative" in prompt

    def test_prompt_plain_concept_no_enrichment(self):
        prompt = _build_professor_system_prompt("What is a stock?")
        assert "REFERENCE DATA" not in prompt
        assert "PARAMETER GUIDANCE" not in prompt
        assert "AI Professor" in prompt

    def test_prompt_strategy_parameter_keyword(self):
        prompt = _build_professor_system_prompt("strategy parameter tuning")
        assert "PARAMETER GUIDANCE" in prompt

    def test_prompt_always_has_json_instruction(self):
        prompt = _build_professor_system_prompt("P/E Ratio")
        assert "ONLY valid JSON" in prompt


# ===========================================================================
# J.3.4 — Portfolio ratio comparison
# ===========================================================================


class TestComparePortfolioRatios:
    """Test the compare-ratios logic without HTTP (pure function test)."""

    def test_single_holding_no_outliers(self):
        from data.ratio_ranges import classify_ratio_value

        # PE 25 in tech (range 20–50) → typical, not an outlier
        assert classify_ratio_value("pe_ratio", 25, "technology") == "typical"

    def test_single_holding_outlier(self):
        from data.ratio_ranges import classify_ratio_value

        # PE 60 in tech (range 20–50) → high (outlier)
        assert classify_ratio_value("pe_ratio", 60, "technology") == "high"

    def test_outlier_below_range(self):
        from data.ratio_ranges import classify_ratio_value

        # PE 5 in tech (range 20–50) → low (outlier)
        assert classify_ratio_value("pe_ratio", 5, "technology") == "low"

    def test_debt_to_equity_financials_normal(self):
        from data.ratio_ranges import classify_ratio_value

        # D/E 3 in financials (range 1–8) → typical
        assert classify_ratio_value("debt_to_equity", 3, "financials") == "typical"

    def test_debt_to_equity_tech_high(self):
        from data.ratio_ranges import classify_ratio_value

        # D/E 3 in tech (range 0–1) → high
        assert classify_ratio_value("debt_to_equity", 3, "technology") == "high"


class TestCompareRatiosEndpointLogic:
    """Test the comparison logic as used by the endpoint."""

    def _run_comparison(self, holdings_data):
        """Simulate the endpoint logic."""
        from data.ratio_ranges import RATIO_RANGES, get_sector_range

        results = []
        for h in holdings_data:
            ticker_result = {
                "ticker": h["ticker"],
                "outliers": [],
            }
            for ratio_key, value in h["ratios"].items():
                entry = RATIO_RANGES.get(ratio_key)
                if not entry:
                    continue
                sector_range = (
                    get_sector_range(ratio_key, h.get("sector")) if h.get("sector") else None
                )
                is_outlier = False
                if sector_range:
                    if value < sector_range["low"] or value > sector_range["high"]:
                        is_outlier = True
                elif value < entry["low"] or value > entry["high"]:
                    is_outlier = True
                if is_outlier:
                    ticker_result["outliers"].append(ratio_key)
            results.append(ticker_result)
        return results

    def test_no_outliers(self):
        holdings = [
            {"ticker": "AAPL", "sector": "technology", "ratios": {"pe_ratio": 30}},
        ]
        results = self._run_comparison(holdings)
        assert results[0]["outliers"] == []

    def test_detects_outlier(self):
        holdings = [
            {"ticker": "MSFT", "sector": "technology", "ratios": {"pe_ratio": 60}},
        ]
        results = self._run_comparison(holdings)
        assert "pe_ratio" in results[0]["outliers"]

    def test_multiple_ratios_mixed(self):
        holdings = [
            {
                "ticker": "JNJ",
                "sector": "healthcare",
                "ratios": {
                    "pe_ratio": 22,  # typical for healthcare (15–40)
                    "debt_to_equity": 5,  # high for healthcare (0.1–1.2)
                },
            },
        ]
        results = self._run_comparison(holdings)
        assert "pe_ratio" not in results[0]["outliers"]
        assert "debt_to_equity" in results[0]["outliers"]

    def test_no_sector_falls_back_to_market(self):
        holdings = [
            {"ticker": "XYZ", "ratios": {"pe_ratio": 5}},
        ]
        results = self._run_comparison(holdings)
        # PE 5 < market low (10) → outlier
        assert "pe_ratio" in results[0]["outliers"]

    def test_unknown_ratio_skipped(self):
        holdings = [
            {"ticker": "XYZ", "ratios": {"made_up_ratio": 99}},
        ]
        results = self._run_comparison(holdings)
        assert results[0]["outliers"] == []

    def test_multiple_holdings(self):
        holdings = [
            {"ticker": "AAPL", "sector": "technology", "ratios": {"pe_ratio": 30}},
            {"ticker": "XOM", "sector": "energy", "ratios": {"pe_ratio": 5}},
        ]
        results = self._run_comparison(holdings)
        assert results[0]["outliers"] == []  # AAPL: 30 in tech range
        assert "pe_ratio" in results[1]["outliers"]  # XOM: 5 < energy low (6)
