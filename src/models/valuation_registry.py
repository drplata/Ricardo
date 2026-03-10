"""
Valuation Model Registry

Maps asset classes to their applicable valuation models.  The analysis
pipeline queries the registry to auto-select models and **refuses** to
run inappropriate models (e.g. DCF on crypto).

Requirement references: I.2.7, I.2.8
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import StrEnum

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Asset class enum (mirrors DB `asset_classes.parent_class` groups)
# ---------------------------------------------------------------------------


class AssetClassCategory(StrEnum):
    """Top-level asset-class categories used for valuation routing."""

    EQUITY = "equity"
    ETF = "etf"
    CRYPTO = "crypto"
    FOREX = "forex"
    FIXED_INCOME = "fixed_income"
    COMMODITY = "commodity"
    OPTIONS = "options"


# ---------------------------------------------------------------------------
# Valuation model identifiers
# ---------------------------------------------------------------------------


class ValuationModelID(StrEnum):
    """Every valuation model known to the system."""

    # Equity (existing)
    DCF = "dcf"
    DDM = "ddm"
    COMPARABLE = "comparable"
    RESIDUAL_INCOME = "residual_income"
    EPV = "epv"

    # ETF (new — I.2.2)
    ETF_NAV = "etf_nav"
    ETF_EXPENSE_RATIO = "etf_expense_ratio"
    ETF_TRACKING_ERROR = "etf_tracking_error"
    ETF_PREMIUM_DISCOUNT = "etf_premium_discount"

    # Crypto (new — I.2.3)
    CRYPTO_NVT = "crypto_nvt"
    CRYPTO_STOCK_TO_FLOW = "crypto_stock_to_flow"
    CRYPTO_METCALFE = "crypto_metcalfe"
    CRYPTO_SUPPLY_ANALYSIS = "crypto_supply_analysis"

    # Forex (new — I.2.4)
    FOREX_PPP = "forex_ppp"
    FOREX_IRP = "forex_irp"
    FOREX_CARRY_TRADE = "forex_carry_trade"

    # Fixed Income (I.2.5 — placeholder)
    BOND_YTM = "bond_ytm"
    BOND_DURATION = "bond_duration"

    # Commodity (I.2.6 — placeholder)
    COMMODITY_CARRY = "commodity_carry"


# ---------------------------------------------------------------------------
# Model metadata
# ---------------------------------------------------------------------------


@dataclass
class ModelMeta:
    """Metadata about a single valuation model."""

    model_id: ValuationModelID
    name: str
    description: str
    weight: float = 0.0  # default contribution weight in composite
    requires: list[str] = field(default_factory=list)  # data fields needed


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

_REGISTRY: dict[AssetClassCategory, list[ModelMeta]] = {
    # ----- Equity -----
    AssetClassCategory.EQUITY: [
        ModelMeta(
            ValuationModelID.DCF,
            "Discounted Cash Flow",
            "Damodaran FCFF two-stage DCF",
            weight=0.30,
            requires=["free_cash_flow", "revenue", "wacc"],
        ),
        ModelMeta(
            ValuationModelID.DDM,
            "Dividend Discount Model",
            "Gordon Growth / multi-stage DDM",
            weight=0.15,
            requires=["dividend_per_share"],
        ),
        ModelMeta(
            ValuationModelID.COMPARABLE,
            "Comparable Analysis",
            "Peer-relative multiples",
            weight=0.25,
            requires=["pe_ratio", "sector"],
        ),
        ModelMeta(
            ValuationModelID.RESIDUAL_INCOME,
            "Residual Income",
            "Excess-return on book equity",
            weight=0.15,
            requires=["book_value", "roe"],
        ),
        ModelMeta(
            ValuationModelID.EPV,
            "Earnings Power Value",
            "Greenwald-style normalised earnings",
            weight=0.15,
            requires=["operating_income", "wacc"],
        ),
    ],
    # ----- ETF -----
    AssetClassCategory.ETF: [
        ModelMeta(
            ValuationModelID.ETF_NAV,
            "Net Asset Value Analysis",
            "Holdings-based NAV vs market price",
            weight=0.40,
            requires=["nav", "price"],
        ),
        ModelMeta(
            ValuationModelID.ETF_EXPENSE_RATIO,
            "Expense Ratio Comparison",
            "Relative cost analysis vs category peers",
            weight=0.20,
            requires=["expense_ratio"],
        ),
        ModelMeta(
            ValuationModelID.ETF_TRACKING_ERROR,
            "Tracking Error vs Benchmark",
            "Deviation from benchmark index",
            weight=0.20,
            requires=["returns", "benchmark_returns"],
        ),
        ModelMeta(
            ValuationModelID.ETF_PREMIUM_DISCOUNT,
            "Premium / Discount to NAV",
            "Historical premium/discount analysis",
            weight=0.20,
            requires=["nav", "price"],
        ),
    ],
    # ----- Crypto -----
    AssetClassCategory.CRYPTO: [
        ModelMeta(
            ValuationModelID.CRYPTO_NVT,
            "Network Value to Transactions",
            "NVT ratio — crypto analogue of P/E",
            weight=0.30,
            requires=["market_cap", "transaction_volume_24h"],
        ),
        ModelMeta(
            ValuationModelID.CRYPTO_STOCK_TO_FLOW,
            "Stock-to-Flow",
            "Scarcity model (PlanB) for supply-capped assets",
            weight=0.25,
            requires=["circulating_supply", "annual_issuance"],
        ),
        ModelMeta(
            ValuationModelID.CRYPTO_METCALFE,
            "Metcalfe's Law",
            "Network value proportional to active_addresses²",
            weight=0.25,
            requires=["active_addresses", "market_cap"],
        ),
        ModelMeta(
            ValuationModelID.CRYPTO_SUPPLY_ANALYSIS,
            "Supply Analysis",
            "Circulating vs max supply, fully diluted valuation",
            weight=0.20,
            requires=["circulating_supply", "max_supply", "price"],
        ),
    ],
    # ----- Forex -----
    AssetClassCategory.FOREX: [
        ModelMeta(
            ValuationModelID.FOREX_PPP,
            "Purchasing Power Parity",
            "Long-run exchange-rate equilibrium from price levels",
            weight=0.40,
            requires=["cpi_base", "cpi_quote"],
        ),
        ModelMeta(
            ValuationModelID.FOREX_IRP,
            "Interest Rate Parity",
            "Forward premium implied by interest-rate differential",
            weight=0.35,
            requires=["rate_base", "rate_quote"],
        ),
        ModelMeta(
            ValuationModelID.FOREX_CARRY_TRADE,
            "Carry Trade Yield",
            "Expected return from borrowing low-rate currency",
            weight=0.25,
            requires=["rate_base", "rate_quote", "spot_rate"],
        ),
    ],
    # ----- Fixed Income -----
    AssetClassCategory.FIXED_INCOME: [
        ModelMeta(
            ValuationModelID.BOND_YTM,
            "Yield to Maturity",
            "IRR of bond cash flows",
            weight=0.60,
            requires=["coupon", "face_value", "maturity", "price"],
        ),
        ModelMeta(
            ValuationModelID.BOND_DURATION,
            "Duration & Convexity",
            "Interest-rate sensitivity metrics",
            weight=0.40,
            requires=["coupon", "face_value", "maturity", "yield"],
        ),
    ],
    # ----- Commodity -----
    AssetClassCategory.COMMODITY: [
        ModelMeta(
            ValuationModelID.COMMODITY_CARRY,
            "Cost of Carry",
            "Futures vs spot relationship",
            weight=1.0,
            requires=["spot_price", "futures_price", "storage_cost"],
        ),
    ],
}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def get_models_for_asset_class(
    asset_class: str | AssetClassCategory,
) -> list[ModelMeta]:
    """Return all applicable valuation models for the given asset class.

    Parameters
    ----------
    asset_class : str | AssetClassCategory
        One of: equity, etf, crypto, forex, fixed_income, commodity.
        Also accepts DB ``parent_class`` values like "Equity", "Digital Assets"
        which are mapped automatically.

    Returns
    -------
    list[ModelMeta]
    """
    cat = _resolve_category(asset_class)
    return list(_REGISTRY.get(cat, []))


def get_default_weights(
    asset_class: str | AssetClassCategory,
) -> dict[str, float]:
    """Return ``{model_name: weight}`` for composite valuation."""
    models = get_models_for_asset_class(asset_class)
    return {m.model_id.value: m.weight for m in models}


def is_model_applicable(
    model_id: str | ValuationModelID,
    asset_class: str | AssetClassCategory,
) -> bool:
    """Check whether *model_id* is valid for *asset_class*."""
    cat = _resolve_category(asset_class)
    models = _REGISTRY.get(cat, [])
    mid = ValuationModelID(model_id) if isinstance(model_id, str) else model_id
    return any(m.model_id == mid for m in models)


def validate_model_for_asset(
    model_id: str | ValuationModelID,
    asset_class: str | AssetClassCategory,
) -> tuple[bool, str]:
    """Validate and return (ok, reason).

    Returns ``(False, reason)`` if the model should NOT be used on this
    asset class (e.g. DCF on crypto).
    """
    if is_model_applicable(model_id, asset_class):
        return True, ""

    mid = model_id if isinstance(model_id, str) else model_id.value
    cat = _resolve_category(asset_class)
    applicable = [m.model_id.value for m in _REGISTRY.get(cat, [])]
    return (
        False,
        f"Model '{mid}' is not applicable to asset class '{cat.value}'. "
        f"Applicable models: {applicable}",
    )


def _detect_crypto(t: str) -> AssetClassCategory | None:
    """Check crypto patterns: prefix, suffix, bare symbol, compound ticker."""
    if t.startswith("X:") or t.startswith("CRYPTO:"):
        return AssetClassCategory.CRYPTO
    if ("-USD" in t or "-USDT" in t) and len(t.split("-")[0]) <= 5:
        if t.split("-")[0] in _CRYPTO_SYMBOLS:
            return AssetClassCategory.CRYPTO
    if t in _CRYPTO_SYMBOLS:
        return AssetClassCategory.CRYPTO
    for suffix in ("USD", "USDT"):
        if t.endswith(suffix) and len(t) <= len(suffix) + 5:
            candidate = t[: -len(suffix)]
            if candidate and candidate in _CRYPTO_SYMBOLS:
                return AssetClassCategory.CRYPTO
    return None


# Module-level FX currency set (avoids re-creating on every call)
_FX_CURRENCIES = {
    "USD",
    "EUR",
    "GBP",
    "JPY",
    "CHF",
    "CAD",
    "AUD",
    "NZD",
    "CNY",
    "SEK",
    "NOK",
    "SGD",
    "HKD",
    "MXN",
    "BRL",
    "INR",
    "ZAR",
    "TRY",
    "DKK",
    "PLN",
    "CZK",
    "HUF",
    "THB",
    "TWD",
    "KRW",
    "PHP",
    "IDR",
    "MYR",
    "ILS",
    "CLP",
    "COP",
    "PEN",
}


def _detect_forex(t: str) -> AssetClassCategory | None:
    """Check forex patterns: prefix, slash-pair, bare 6-char pair."""
    if t.startswith("C:") or t.startswith("FOREX:"):
        return AssetClassCategory.FOREX
    if "/" in t and len(t) <= 8:
        parts = t.split("/")
        if len(parts) == 2 and all(len(p) == 3 for p in parts):
            return AssetClassCategory.FOREX
    if len(t) == 6 and t.isalpha():
        base, quote = t[:3], t[3:]
        if base in _FX_CURRENCIES and quote in _FX_CURRENCIES:
            return AssetClassCategory.FOREX
    return None


def _detect_commodity(t: str) -> AssetClassCategory | None:
    """Check commodity patterns: =F suffix, COMMODITY: prefix, well-known set."""
    if t.endswith("=F") and len(t) <= 6:
        return AssetClassCategory.COMMODITY
    if t.startswith("COMMODITY:") or t.startswith("CMDTY:"):
        return AssetClassCategory.COMMODITY
    if t in _COMMODITY_SYMBOLS:
        return AssetClassCategory.COMMODITY
    return None


def _detect_fixed_income(t: str) -> AssetClassCategory | None:
    """Check fixed income patterns: .BOND suffix, well-known set."""
    if t.endswith(".BOND") or t.endswith("-BOND"):
        return AssetClassCategory.FIXED_INCOME
    if t in _FIXED_INCOME_SYMBOLS:
        return AssetClassCategory.FIXED_INCOME
    return None


def detect_asset_class(ticker: str) -> AssetClassCategory:
    """Best-effort detection of asset class from a ticker symbol.

    Heuristics:
    - ``X:BTCUSD``, ``BTC-USD`` → crypto
    - ``C:EURUSD``, ``EUR/USD`` → forex
    - ``GC=F``, ``COMMODITY:GC``, ``GLD`` → commodity
    - ``TLT``, ``BND``, ``US10Y.BOND`` → fixed_income
    - ``SPY``, ``QQQ`` → etf
    - Otherwise → equity (default)

    The caller can always override with an explicit ``asset_class`` param.
    """
    t = ticker.upper().strip()

    result = _detect_crypto(t)
    if result:
        return result

    result = _detect_forex(t)
    if result:
        return result

    # Commodity/fixed-income ETPs classified by asset class, not wrapper
    result = _detect_commodity(t)
    if result:
        return result

    result = _detect_fixed_income(t)
    if result:
        return result

    # Well-known ETFs (pure equity/sector ETFs only — commodity/bond ETPs handled above)
    if t in _ETF_SYMBOLS:
        return AssetClassCategory.ETF

    return AssetClassCategory.EQUITY


# ---------------------------------------------------------------------------
# run_valuation — top-level dispatcher (I.2.8)
# ---------------------------------------------------------------------------


def run_valuation(
    ticker: str,
    asset_class: str | AssetClassCategory | None = None,
    model_name: str | None = None,
    fundamentals: dict | None = None,
) -> dict:
    """Run applicable valuation models for *ticker*.

    Parameters
    ----------
    ticker : str
        Asset ticker (e.g. ``"AAPL"``, ``"BTC"``, ``"EURUSD"``, ``"SPY"``).
    asset_class : str | AssetClassCategory | None
        Explicit asset-class hint.  Auto-detected when *None*.
    model_name : str | None
        Run **only** this model.  ``None`` → run all applicable models.
    fundamentals : dict | None
        Pre-fetched fundamentals dict to pass through (avoids extra API
        calls when the caller already has data).

    Returns
    -------
    dict
        Composite valuation result (keys vary by asset class).

    Raises
    ------
    ValueError
        If *model_name* is not applicable for the resolved asset class.
    """
    cat = _resolve_category(asset_class) if asset_class else detect_asset_class(ticker)

    # Validate single-model request
    if model_name:
        ok, reason = validate_model_for_asset(model_name, cat)
        if not ok:
            raise ValueError(reason)

    # Dispatch to asset-class composite functions
    if cat == AssetClassCategory.CRYPTO:
        from src.models.crypto_valuation import (
            composite_crypto_valuation,
        )

        symbol = ticker.replace("-USD", "").replace("USD", "")
        data = _build_crypto_data(symbol, fundamentals)
        return composite_crypto_valuation(data)

    if cat == AssetClassCategory.ETF:
        from src.models.etf_valuation import composite_etf_valuation

        data = _build_etf_data(ticker, fundamentals)
        return composite_etf_valuation(data)

    if cat == AssetClassCategory.FOREX:
        from src.models.forex_valuation import ForexPairData, composite_forex_valuation

        data = ForexPairData(
            pair=ticker,
            spot_rate=float((fundamentals or {}).get("price", 0) or 0),
        )
        return composite_forex_valuation(data)

    if cat == AssetClassCategory.FIXED_INCOME:
        from src.models.bond_valuation import composite_bond_valuation

        data = _build_bond_data(ticker, fundamentals)
        return composite_bond_valuation(data)

    if cat == AssetClassCategory.COMMODITY:
        from src.models.commodity_valuation import composite_commodity_valuation

        data = _build_commodity_data(ticker, fundamentals)
        return composite_commodity_valuation(data)

    # Equity / default — delegate to ValuationEngine
    from src.models.valuation import ValuationEngine

    engine = ValuationEngine()
    methods: list[str] | None = None
    if model_name:
        _MODEL_ID_TO_METHOD = {
            "dcf": "DCF",
            "ddm": "DDM",
            "comparable": "Comparable",
            "residual_income": "Residual Income",
            "epv": "EPV",
        }
        methods = [_MODEL_ID_TO_METHOD.get(model_name, model_name)]

    result = engine.value(ticker, methods=methods, asset_class=cat.value)
    return {
        "ticker": result.ticker,
        "asset_class": cat.value,
        "composite_value": round(result.composite_value, 2),
        "current_price": round(result.current_price, 2),
        "upside_potential": round(result.upside_potential, 4),
        "recommendation": result.recommendation,
        "confidence": round(result.confidence, 4),
        "weights_used": result.weights_used,
    }


def _build_crypto_data(symbol: str, fundamentals: dict | None) -> CryptoValuationData:  # noqa: F821
    """Construct a CryptoValuationData from a fundamentals dict."""
    from src.models.crypto_valuation import CryptoValuationData

    f = fundamentals or {}
    info = f.get("info", {})
    return CryptoValuationData(
        symbol=symbol,
        price_usd=float(f.get("current_price") or f.get("price", 0) or 0),
        market_cap=float(f.get("market_cap") or info.get("marketCap", 0) or 0),
        volume_24h=float(
            f.get("volume") or info.get("volume24Hr", 0) or info.get("volume", 0) or 0
        ),
        circulating_supply=float(info.get("circulatingSupply", 0) or 0),
        max_supply=float(info.get("maxSupply", 0) or 0) or None,
    )


def _build_etf_data(ticker: str, fundamentals: dict | None) -> ETFData:  # noqa: F821
    """Construct an ETFData from a fundamentals dict."""
    from src.models.etf_valuation import ETFData

    f = fundamentals or {}
    info = f.get("info", {})
    return ETFData(
        ticker=ticker,
        name=str(f.get("company_name") or f.get("name") or info.get("shortName", ticker)),
        market_price=float(f.get("current_price") or f.get("price", 0) or 0),
        nav_per_share=float(info.get("navPrice", 0) or 0),
        expense_ratio=float(info.get("annualReportExpenseRatio", 0) or 0),
        category=str(info.get("category", "") or ""),
        aum=float(info.get("totalAssets", 0) or 0),
    )


def _build_bond_data(ticker: str, fundamentals: dict | None):
    """Construct a BondData from a fundamentals dict."""
    from src.models.bond_valuation import BondData

    f = fundamentals or {}
    info = f.get("info", {})
    return BondData(
        ticker=ticker,
        coupon_rate=float(f.get("coupon_rate") or info.get("couponRate", 0) or 0),
        face_value=float(f.get("face_value") or info.get("faceValue", 1000) or 1000),
        market_price=float(f.get("current_price") or f.get("price", 0) or 0),
        years_to_maturity=float(f.get("years_to_maturity") or info.get("maturityYears", 10) or 10),
        frequency=int(f.get("coupon_frequency") or info.get("couponFrequency", 2) or 2),
        credit_rating=str(f.get("credit_rating") or info.get("creditRating", "") or ""),
        benchmark_yield=float(f.get("benchmark_yield") or info.get("benchmarkYield", 0) or 0),
        callable=bool(f.get("callable") or info.get("callable", False)),
        call_price=float(info.get("callPrice", 0) or 0) or None,
        call_date_years=float(info.get("callDateYears", 0) or 0) or None,
    )


def _build_commodity_data(ticker: str, fundamentals: dict | None):
    """Construct a CommodityData from a fundamentals dict."""
    import datetime

    from src.models.commodity_valuation import CommodityData

    f = fundamentals or {}
    info = f.get("info", {})
    current_month = datetime.date.today().month
    return CommodityData(
        ticker=ticker,
        name=str(f.get("company_name") or f.get("name") or info.get("shortName", ticker)),
        spot_price=float(f.get("current_price") or f.get("price", 0) or 0),
        futures_price=float(f.get("futures_price") or info.get("futuresPrice", 0) or 0),
        futures_expiry_days=int(
            f.get("futures_expiry_days") or info.get("futuresExpiryDays", 30) or 30
        ),
        storage_cost_annual=float(f.get("storage_cost") or info.get("storageCostAnnual", 0) or 0),
        convenience_yield=float(f.get("convenience_yield") or info.get("convenienceYield", 0) or 0),
        risk_free_rate=float(f.get("risk_free_rate") or info.get("riskFreeRate", 0.043) or 0.043),
        inventory_level=str(f.get("inventory_level") or info.get("inventoryLevel", "") or ""),
        demand_trend=str(f.get("demand_trend") or info.get("demandTrend", "") or ""),
        supply_trend=str(f.get("supply_trend") or info.get("supplyTrend", "") or ""),
        seasonal_month=current_month,
    )


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

_PARENT_CLASS_MAP: dict[str, AssetClassCategory] = {
    "equity": AssetClassCategory.EQUITY,
    "funds": AssetClassCategory.ETF,
    "etf": AssetClassCategory.ETF,
    "digital assets": AssetClassCategory.CRYPTO,
    "crypto": AssetClassCategory.CRYPTO,
    "cryptocurrency": AssetClassCategory.CRYPTO,
    "forex": AssetClassCategory.FOREX,
    "fixed income": AssetClassCategory.FIXED_INCOME,
    "bonds": AssetClassCategory.FIXED_INCOME,
    "real assets": AssetClassCategory.COMMODITY,
    "commodity": AssetClassCategory.COMMODITY,
    "commodities": AssetClassCategory.COMMODITY,
    "derivatives": AssetClassCategory.OPTIONS,
    "options": AssetClassCategory.OPTIONS,
    "cash": AssetClassCategory.EQUITY,  # money-market treated like equity for valuation
}

_CRYPTO_SYMBOLS: set[str] = {
    "BTC",
    "ETH",
    "SOL",
    "LINK",
    "AVAX",
    "MATIC",
    "UNI",
    "AAVE",
    "DOT",
    "ADA",
    "XRP",
    "DOGE",
    "SHIB",
    "ATOM",
    "NEAR",
    "ARB",
    "OP",
    "FTM",
    "ALGO",
    "ICP",
    "APT",
    "SUI",
    "SEI",
    "TIA",
    "BONK",
    "WIF",
    "JUP",
    "RENDER",
    "FET",
    "INJ",
    "TRX",
    "LTC",
    "BCH",
    "XLM",
    "HBAR",
    "VET",
    "FIL",
    "SAND",
    "MANA",
    "AXS",
    "CRV",
    "MKR",
    "COMP",
    "SNX",
    "SUSHI",
    "YFI",
    "BAL",
    "1INCH",
    "LDO",
    "RPL",
    "PEPE",
    "FLOKI",
    "WLD",
    "STRK",
    "BLUR",
    "IMX",
    "POL",
    "USDC",
    "USDT",
    "DAI",
    "BUSD",
}

_ETF_SYMBOLS: set[str] = {
    "SPY",
    "QQQ",
    "IWM",
    "DIA",
    "VTI",
    "VOO",
    "VEA",
    "VWO",
    "EFA",
    "EEM",
    "AGG",
    "BND",
    "LQD",
    "HYG",
    "TLT",
    "IEF",
    "GLD",
    "SLV",
    "USO",
    "XLF",
    "XLK",
    "XLE",
    "XLV",
    "XLY",
    "XLP",
    "XLI",
    "XLB",
    "XLU",
    "XLRE",
    "XLC",
    "ARKK",
    "ARKW",
    "ARKF",
    "ARKG",
    "ARKQ",
    "VIG",
    "VYM",
    "SCHD",
    "JEPI",
    "JEPQ",
    "VNQ",
    "VNQI",
    "VGT",
    "SOXX",
    "SMH",
    "ITB",
    "XHB",
    "KRE",
    "KWEB",
    "FXI",
    "INDA",
    "EWZ",
    "EWJ",
    "EWG",
    "EWU",
    "IBIT",
    "FBTC",
    "ETHA",
}

_COMMODITY_SYMBOLS: set[str] = {
    "GC",
    "SI",
    "CL",
    "NG",
    "HG",
    "PL",
    "PA",  # metals & energy
    "ZC",
    "ZW",
    "ZS",
    "KC",
    "CT",
    "SB",
    "CC",  # agriculture
    "GLD",
    "SLV",
    "USO",
    "UNG",
    "DBC",
    "PDBC",  # commodity ETPs
}

_FIXED_INCOME_SYMBOLS: set[str] = {
    "TLT",
    "IEF",
    "SHY",
    "BND",
    "AGG",
    "LQD",
    "HYG",
    "JNK",
    "TIP",
    "VTIP",
    "GOVT",
    "MUB",
    "MBB",
    "BNDX",
    "EMB",
    "VGSH",
    "VGIT",
    "VGLT",
    "VCSH",
    "VCIT",
    "VCLT",
    "SCHO",
    "SCHR",
    "SCHZ",
    "IAGG",
    "BWX",
    "IGOV",
    "PCY",
}


def _resolve_category(raw: str | AssetClassCategory) -> AssetClassCategory:
    """Normalise any input to an ``AssetClassCategory``."""
    if isinstance(raw, AssetClassCategory):
        return raw
    key = raw.strip().lower()
    if key in AssetClassCategory.__members__.values():
        return AssetClassCategory(key)
    return _PARENT_CLASS_MAP.get(key, AssetClassCategory.EQUITY)
