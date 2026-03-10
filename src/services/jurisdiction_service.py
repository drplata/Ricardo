"""
Jurisdiction Service

Provides jurisdiction-based configuration, compliance rules, and feature flags
for the multi-jurisdictional robo-advisor platform.

Supported Jurisdictions:
- US: SEC/FINRA rules, PDT, wash sale, fractional shares
- UK: FCA rules, ISA allowances, bed & breakfast
- EU: MiFID II, no PDT, UCITS compliance
- CA: IIROC, TFSA/RRSP contributions
- AU: ASIC, franking credits, superannuation
- CH: FINMA, Swiss banking regulations
- SG: MAS, CPF investment scheme
- HK: SFC, MPF rules
"""

import logging
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from src.database.models import Jurisdiction

logger = logging.getLogger(__name__)


class FeatureFlag(StrEnum):
    """Feature flags that can be enabled/disabled per jurisdiction."""

    LIVE_TRADING = "live_trading"
    PAPER_TRADING = "paper_trading"
    FRACTIONAL_SHARES = "fractional_shares"
    OPTIONS_TRADING = "options_trading"
    MARGIN_TRADING = "margin_trading"
    CRYPTO_TRADING = "crypto_trading"
    TAX_LOT_OPTIMIZATION = "tax_lot_optimization"
    TAX_LOSS_HARVESTING = "tax_loss_harvesting"
    AI_RECOMMENDATIONS = "ai_recommendations"
    PORTFOLIO_OPTIMIZATION = "portfolio_optimization"
    RETIREMENT_PLANNING = "retirement_planning"
    ESG_SCREENING = "esg_screening"
    DIVIDEND_REINVESTMENT = "dividend_reinvestment"
    AUTO_REBALANCING = "auto_rebalancing"
    EXPORT_REPORTS = "export_reports"


class RegulatoryBody(StrEnum):
    """Regulatory bodies by jurisdiction."""

    SEC = "sec"  # US Securities and Exchange Commission
    FINRA = "finra"  # US Financial Industry Regulatory Authority
    FCA = "fca"  # UK Financial Conduct Authority
    ESMA = "esma"  # EU European Securities and Markets Authority
    BAFIN = "bafin"  # Germany Federal Financial Supervisory Authority
    AMF = "amf"  # France Financial Markets Authority
    IIROC = "iiroc"  # Canada Investment Industry Regulatory Organization
    ASIC = "asic"  # Australia Securities and Investments Commission
    FINMA = "finma"  # Switzerland Financial Market Supervisory Authority
    MAS = "mas"  # Singapore Monetary Authority of Singapore
    SFC = "sfc"  # Hong Kong Securities and Futures Commission


@dataclass
class TaxRule:
    """Tax rules for a jurisdiction."""

    capital_gains_short_term_rate: float | None = None  # Short-term rate (< 1 year)
    capital_gains_long_term_rate: float | None = None  # Long-term rate (>= 1 year)
    long_term_holding_days: int = 365  # Days to qualify for long-term
    dividend_tax_rate: float | None = None
    wash_sale_rule: bool = False  # US: 30-day wash sale rule
    wash_sale_days: int = 30
    bed_and_breakfast_rule: bool = False  # UK: 30-day bed & ISA rule
    superficial_loss_rule: bool = False  # Canada: 30-day rule
    tax_advantaged_accounts: list[str] = field(
        default_factory=list
    )  # e.g., ["IRA", "401k", "Roth"]
    notes: str = ""


@dataclass
class TradingRule:
    """Trading rules for a jurisdiction."""

    pattern_day_trader_rule: bool = False  # US PDT: $25k minimum for day trading
    pdt_minimum_equity: float = 25000.0
    settlement_days: int = 2  # T+2 standard
    fractional_shares_allowed: bool = True
    short_selling_allowed: bool = True
    margin_allowed: bool = True
    margin_minimum_equity: float = 2000.0
    options_allowed: bool = True
    crypto_allowed: bool = False  # Most jurisdictions restrict
    max_leverage: float = 2.0  # 2:1 margin
    trading_hours_utc: dict[str, str] = field(
        default_factory=lambda: {
            "market_open": "14:30",  # NYSE 9:30 AM ET
            "market_close": "21:00",  # NYSE 4:00 PM ET
        }
    )
    notes: str = ""


@dataclass
class ComplianceRequirement:
    """Compliance requirements for a jurisdiction."""

    regulatory_bodies: list[RegulatoryBody] = field(default_factory=list)
    kyc_required: bool = True
    kyc_level: str = "basic"  # basic, enhanced, full
    suitability_assessment_required: bool = True
    risk_disclosure_required: bool = True
    best_execution_required: bool = True  # MiFID II, Reg NMS
    order_routing_disclosure: bool = False
    trade_confirmation_required: bool = True
    annual_statement_required: bool = True
    record_retention_years: int = 7  # FINRA: 6 years, MiFID II: 5 years
    complaint_handling_required: bool = True
    data_residency_required: bool = False  # EU GDPR may require
    data_residency_region: str | None = None  # e.g., "EU", "US"
    notes: str = ""


@dataclass
class DisclaimerText:
    """Regulatory disclaimers for a jurisdiction."""

    general_risk: str = ""
    ai_disclaimer: str = ""
    investment_risk: str = ""
    tax_disclaimer: str = ""
    past_performance: str = ""
    not_financial_advice: str = ""
    regulatory_notice: str = ""


@dataclass
class JurisdictionConfig:
    """Complete configuration for a jurisdiction."""

    jurisdiction: Jurisdiction
    name: str
    currency: str
    currency_symbol: str
    enabled_features: set[FeatureFlag]
    disabled_features: set[FeatureFlag]
    tax_rules: TaxRule
    trading_rules: TradingRule
    compliance: ComplianceRequirement
    disclaimers: DisclaimerText
    supported_brokers: list[str] = field(default_factory=list)
    supported_markets: list[str] = field(default_factory=list)
    language_codes: list[str] = field(default_factory=lambda: ["en"])
    terms_version: str = "2026.02.01"
    privacy_policy_version: str = "2026.02.01"

    def is_feature_enabled(self, feature: FeatureFlag) -> bool:
        """Check if a feature is enabled for this jurisdiction."""
        if feature in self.disabled_features:
            return False
        return feature in self.enabled_features

    def get_required_disclaimers(self) -> list[str]:
        """Get all required disclaimers as a list."""
        disclaimers = []
        if self.disclaimers.general_risk:
            disclaimers.append(self.disclaimers.general_risk)
        if self.disclaimers.ai_disclaimer:
            disclaimers.append(self.disclaimers.ai_disclaimer)
        if self.disclaimers.investment_risk:
            disclaimers.append(self.disclaimers.investment_risk)
        if self.disclaimers.past_performance:
            disclaimers.append(self.disclaimers.past_performance)
        if self.disclaimers.not_financial_advice:
            disclaimers.append(self.disclaimers.not_financial_advice)
        if self.disclaimers.regulatory_notice:
            disclaimers.append(self.disclaimers.regulatory_notice)
        return disclaimers


# =============================================================================
# JURISDICTION CONFIGURATIONS
# =============================================================================

# US Configuration
US_CONFIG = JurisdictionConfig(
    jurisdiction=Jurisdiction.US,
    name="United States",
    currency="USD",
    currency_symbol="$",
    enabled_features={
        FeatureFlag.LIVE_TRADING,
        FeatureFlag.PAPER_TRADING,
        FeatureFlag.FRACTIONAL_SHARES,
        FeatureFlag.OPTIONS_TRADING,
        FeatureFlag.MARGIN_TRADING,
        FeatureFlag.TAX_LOT_OPTIMIZATION,
        FeatureFlag.TAX_LOSS_HARVESTING,
        FeatureFlag.AI_RECOMMENDATIONS,
        FeatureFlag.PORTFOLIO_OPTIMIZATION,
        FeatureFlag.RETIREMENT_PLANNING,
        FeatureFlag.ESG_SCREENING,
        FeatureFlag.DIVIDEND_REINVESTMENT,
        FeatureFlag.AUTO_REBALANCING,
        FeatureFlag.EXPORT_REPORTS,
    },
    disabled_features={FeatureFlag.CRYPTO_TRADING},  # Regulatory uncertainty
    tax_rules=TaxRule(
        capital_gains_short_term_rate=0.37,  # Ordinary income rate (max bracket)
        capital_gains_long_term_rate=0.20,  # Max long-term rate
        long_term_holding_days=366,  # > 1 year
        dividend_tax_rate=0.20,  # Qualified dividends
        wash_sale_rule=True,
        wash_sale_days=30,
        tax_advantaged_accounts=[
            "Traditional IRA",
            "Roth IRA",
            "401(k)",
            "403(b)",
            "SEP IRA",
            "HSA",
        ],
        notes="US tax code with wash sale rules. Consult a tax professional.",
    ),
    trading_rules=TradingRule(
        pattern_day_trader_rule=True,
        pdt_minimum_equity=25000.0,
        settlement_days=2,
        fractional_shares_allowed=True,
        short_selling_allowed=True,
        margin_allowed=True,
        margin_minimum_equity=2000.0,
        options_allowed=True,
        crypto_allowed=False,
        max_leverage=2.0,
        trading_hours_utc={"market_open": "14:30", "market_close": "21:00"},
        notes="Pattern Day Trader rule applies to accounts under $25,000.",
    ),
    compliance=ComplianceRequirement(
        regulatory_bodies=[RegulatoryBody.SEC, RegulatoryBody.FINRA],
        kyc_required=True,
        kyc_level="enhanced",
        suitability_assessment_required=True,
        risk_disclosure_required=True,
        best_execution_required=True,
        order_routing_disclosure=True,
        trade_confirmation_required=True,
        annual_statement_required=True,
        record_retention_years=7,
        complaint_handling_required=True,
        data_residency_required=False,
        notes="SEC Regulation Best Interest (Reg BI) applies.",
    ),
    disclaimers=DisclaimerText(
        general_risk="Investing involves risk, including possible loss of principal.",
        ai_disclaimer="AI-generated recommendations are for informational purposes only and do not constitute financial advice. Always consult with a qualified financial advisor.",
        investment_risk="The value of investments can go down as well as up. Past performance is not indicative of future results.",
        tax_disclaimer="Tax implications vary by individual circumstances. Consult a qualified tax professional.",
        past_performance="Past performance does not guarantee future results.",
        not_financial_advice="This platform provides information only and does not provide investment, legal, or tax advice.",
        regulatory_notice="Securities offered through registered broker-dealers. Member FINRA/SIPC.",
    ),
    supported_brokers=["SnapTrade", "Interactive Brokers", "TD Ameritrade"],
    supported_markets=["NYSE", "NASDAQ", "AMEX", "OTC"],
    language_codes=["en"],
)

# UK Configuration
UK_CONFIG = JurisdictionConfig(
    jurisdiction=Jurisdiction.UK,
    name="United Kingdom",
    currency="GBP",
    currency_symbol="£",
    enabled_features={
        FeatureFlag.LIVE_TRADING,
        FeatureFlag.PAPER_TRADING,
        FeatureFlag.FRACTIONAL_SHARES,
        FeatureFlag.TAX_LOT_OPTIMIZATION,
        FeatureFlag.AI_RECOMMENDATIONS,
        FeatureFlag.PORTFOLIO_OPTIMIZATION,
        FeatureFlag.RETIREMENT_PLANNING,
        FeatureFlag.ESG_SCREENING,
        FeatureFlag.DIVIDEND_REINVESTMENT,
        FeatureFlag.AUTO_REBALANCING,
        FeatureFlag.EXPORT_REPORTS,
    },
    disabled_features={
        FeatureFlag.OPTIONS_TRADING,  # Restricted for retail
        FeatureFlag.MARGIN_TRADING,  # FCA restrictions
        FeatureFlag.CRYPTO_TRADING,
    },
    tax_rules=TaxRule(
        capital_gains_short_term_rate=0.20,  # Higher rate
        capital_gains_long_term_rate=0.20,  # No long-term benefit
        long_term_holding_days=0,  # No holding period benefit
        dividend_tax_rate=0.3375,  # Higher rate dividend
        wash_sale_rule=False,
        bed_and_breakfast_rule=True,
        tax_advantaged_accounts=["ISA", "Stocks & Shares ISA", "SIPP", "LISA"],
        notes="UK CGT with bed & breakfast rules. ISA allowance £20,000/year.",
    ),
    trading_rules=TradingRule(
        pattern_day_trader_rule=False,
        settlement_days=2,
        fractional_shares_allowed=True,
        short_selling_allowed=True,
        margin_allowed=False,  # FCA retail restrictions
        options_allowed=False,
        crypto_allowed=False,
        max_leverage=1.0,
        trading_hours_utc={"market_open": "08:00", "market_close": "16:30"},
        notes="FCA restricts complex products for retail investors.",
    ),
    compliance=ComplianceRequirement(
        regulatory_bodies=[RegulatoryBody.FCA],
        kyc_required=True,
        kyc_level="enhanced",
        suitability_assessment_required=True,
        risk_disclosure_required=True,
        best_execution_required=True,
        order_routing_disclosure=True,
        trade_confirmation_required=True,
        annual_statement_required=True,
        record_retention_years=6,
        complaint_handling_required=True,
        data_residency_required=False,
        notes="FCA Consumer Duty rules apply.",
    ),
    disclaimers=DisclaimerText(
        general_risk="Capital at risk. The value of investments can fall as well as rise.",
        ai_disclaimer="AI recommendations are for information only. This is not financial advice.",
        investment_risk="You may get back less than you invest. Past performance is not a reliable indicator of future results.",
        tax_disclaimer="Tax treatment depends on individual circumstances and may change.",
        past_performance="Past performance is not a reliable indicator of future results.",
        not_financial_advice="This platform does not provide financial advice. If in doubt, seek independent advice.",
        regulatory_notice="Authorised and regulated by the Financial Conduct Authority (FCA).",
    ),
    supported_brokers=["Interactive Brokers UK", "Trading 212", "Hargreaves Lansdown"],
    supported_markets=["LSE", "AIM", "NYSE", "NASDAQ"],
    language_codes=["en"],
)

# EU Configuration (Generic - covers most EU countries)
EU_CONFIG = JurisdictionConfig(
    jurisdiction=Jurisdiction.EU,
    name="European Union",
    currency="EUR",
    currency_symbol="€",
    enabled_features={
        FeatureFlag.LIVE_TRADING,
        FeatureFlag.PAPER_TRADING,
        FeatureFlag.FRACTIONAL_SHARES,
        FeatureFlag.AI_RECOMMENDATIONS,
        FeatureFlag.PORTFOLIO_OPTIMIZATION,
        FeatureFlag.RETIREMENT_PLANNING,
        FeatureFlag.ESG_SCREENING,
        FeatureFlag.DIVIDEND_REINVESTMENT,
        FeatureFlag.AUTO_REBALANCING,
        FeatureFlag.EXPORT_REPORTS,
    },
    disabled_features={
        FeatureFlag.OPTIONS_TRADING,
        FeatureFlag.MARGIN_TRADING,
        FeatureFlag.CRYPTO_TRADING,
        FeatureFlag.TAX_LOSS_HARVESTING,  # Varies by country
    },
    tax_rules=TaxRule(
        capital_gains_short_term_rate=0.25,  # Varies by country
        capital_gains_long_term_rate=0.25,
        dividend_tax_rate=0.25,
        wash_sale_rule=False,
        tax_advantaged_accounts=[],  # Varies by country
        notes="Tax rules vary significantly by EU member state. Consult local advisor.",
    ),
    trading_rules=TradingRule(
        pattern_day_trader_rule=False,
        settlement_days=2,
        fractional_shares_allowed=True,
        short_selling_allowed=True,
        margin_allowed=False,  # MiFID II retail restrictions
        options_allowed=False,
        crypto_allowed=False,
        max_leverage=1.0,
        trading_hours_utc={"market_open": "07:00", "market_close": "15:30"},
        notes="MiFID II product governance applies.",
    ),
    compliance=ComplianceRequirement(
        regulatory_bodies=[RegulatoryBody.ESMA],
        kyc_required=True,
        kyc_level="enhanced",
        suitability_assessment_required=True,
        risk_disclosure_required=True,
        best_execution_required=True,
        order_routing_disclosure=True,
        trade_confirmation_required=True,
        annual_statement_required=True,
        record_retention_years=5,
        complaint_handling_required=True,
        data_residency_required=True,
        data_residency_region="EU",
        notes="GDPR and MiFID II compliance required.",
    ),
    disclaimers=DisclaimerText(
        general_risk="Investing carries risk. You may lose some or all of your investment.",
        ai_disclaimer="AI recommendations are informational only and not investment advice.",
        investment_risk="The value of investments may go down as well as up.",
        tax_disclaimer="Tax rules vary by country. Please consult a local tax advisor.",
        past_performance="Past performance is not indicative of future results.",
        not_financial_advice="This service does not constitute investment advice.",
        regulatory_notice="MiFID II compliant. See Key Information Documents (KIDs).",
    ),
    supported_brokers=["Interactive Brokers EU", "DEGIRO", "Trade Republic"],
    supported_markets=["Euronext", "XETRA", "NYSE", "NASDAQ"],
    language_codes=["en", "de", "fr", "es", "it", "nl"],
)

# Canada Configuration
CA_CONFIG = JurisdictionConfig(
    jurisdiction=Jurisdiction.CA,
    name="Canada",
    currency="CAD",
    currency_symbol="C$",
    enabled_features={
        FeatureFlag.LIVE_TRADING,
        FeatureFlag.PAPER_TRADING,
        FeatureFlag.FRACTIONAL_SHARES,
        FeatureFlag.TAX_LOT_OPTIMIZATION,
        FeatureFlag.TAX_LOSS_HARVESTING,
        FeatureFlag.AI_RECOMMENDATIONS,
        FeatureFlag.PORTFOLIO_OPTIMIZATION,
        FeatureFlag.RETIREMENT_PLANNING,
        FeatureFlag.ESG_SCREENING,
        FeatureFlag.DIVIDEND_REINVESTMENT,
        FeatureFlag.AUTO_REBALANCING,
        FeatureFlag.EXPORT_REPORTS,
    },
    disabled_features={
        FeatureFlag.OPTIONS_TRADING,
        FeatureFlag.MARGIN_TRADING,
        FeatureFlag.CRYPTO_TRADING,
    },
    tax_rules=TaxRule(
        capital_gains_short_term_rate=0.50,  # 50% inclusion rate
        capital_gains_long_term_rate=0.50,  # Same rate
        dividend_tax_rate=0.38,  # Eligible dividend gross-up
        wash_sale_rule=False,
        superficial_loss_rule=True,
        tax_advantaged_accounts=["TFSA", "RRSP", "RESP", "RDSP", "FHSA"],
        notes="Superficial loss rule applies. TFSA contribution room accumulates.",
    ),
    trading_rules=TradingRule(
        pattern_day_trader_rule=False,
        settlement_days=2,
        fractional_shares_allowed=True,
        short_selling_allowed=True,
        margin_allowed=False,
        options_allowed=False,
        crypto_allowed=False,
        max_leverage=1.0,
        trading_hours_utc={"market_open": "14:30", "market_close": "21:00"},
        notes="IIROC rules apply.",
    ),
    compliance=ComplianceRequirement(
        regulatory_bodies=[RegulatoryBody.IIROC],
        kyc_required=True,
        kyc_level="enhanced",
        suitability_assessment_required=True,
        risk_disclosure_required=True,
        best_execution_required=True,
        trade_confirmation_required=True,
        annual_statement_required=True,
        record_retention_years=7,
        complaint_handling_required=True,
        notes="IIROC suitability requirements apply.",
    ),
    disclaimers=DisclaimerText(
        general_risk="Investing involves risk. You may lose money.",
        ai_disclaimer="AI-generated recommendations are for informational purposes only.",
        investment_risk="Investment values can fluctuate. Past returns do not guarantee future results.",
        tax_disclaimer="Consult a qualified tax professional for advice specific to your situation.",
        past_performance="Past performance is not indicative of future results.",
        not_financial_advice="This is not investment advice. Consider your own circumstances.",
        regulatory_notice="Regulated by IIROC. Member of CIPF.",
    ),
    supported_brokers=["Interactive Brokers Canada", "Questrade", "Wealthsimple"],
    supported_markets=["TSX", "TSXV", "NYSE", "NASDAQ"],
    language_codes=["en", "fr"],
)

# Australia Configuration
AU_CONFIG = JurisdictionConfig(
    jurisdiction=Jurisdiction.AU,
    name="Australia",
    currency="AUD",
    currency_symbol="A$",
    enabled_features={
        FeatureFlag.LIVE_TRADING,
        FeatureFlag.PAPER_TRADING,
        FeatureFlag.AI_RECOMMENDATIONS,
        FeatureFlag.PORTFOLIO_OPTIMIZATION,
        FeatureFlag.RETIREMENT_PLANNING,
        FeatureFlag.ESG_SCREENING,
        FeatureFlag.DIVIDEND_REINVESTMENT,
        FeatureFlag.AUTO_REBALANCING,
        FeatureFlag.EXPORT_REPORTS,
    },
    disabled_features={
        FeatureFlag.FRACTIONAL_SHARES,  # Limited availability
        FeatureFlag.OPTIONS_TRADING,
        FeatureFlag.MARGIN_TRADING,
        FeatureFlag.CRYPTO_TRADING,
        FeatureFlag.TAX_LOSS_HARVESTING,
    },
    tax_rules=TaxRule(
        capital_gains_short_term_rate=0.45,  # Marginal rate
        capital_gains_long_term_rate=0.225,  # 50% CGT discount after 12 months
        long_term_holding_days=366,
        dividend_tax_rate=0.45,  # Plus franking credits
        wash_sale_rule=False,
        tax_advantaged_accounts=["Superannuation"],
        notes="Franking credits apply to dividends. CGT discount after 12 months.",
    ),
    trading_rules=TradingRule(
        pattern_day_trader_rule=False,
        settlement_days=2,
        fractional_shares_allowed=False,
        short_selling_allowed=True,
        margin_allowed=False,
        options_allowed=False,
        crypto_allowed=False,
        max_leverage=1.0,
        trading_hours_utc={"market_open": "00:00", "market_close": "06:00"},
        notes="ASX trading hours. CHESS sponsorship.",
    ),
    compliance=ComplianceRequirement(
        regulatory_bodies=[RegulatoryBody.ASIC],
        kyc_required=True,
        kyc_level="enhanced",
        suitability_assessment_required=True,
        risk_disclosure_required=True,
        best_execution_required=True,
        trade_confirmation_required=True,
        annual_statement_required=True,
        record_retention_years=7,
        complaint_handling_required=True,
        notes="ASIC DDO (Design and Distribution Obligations) applies.",
    ),
    disclaimers=DisclaimerText(
        general_risk="Investing involves risk. You may lose your capital.",
        ai_disclaimer="AI recommendations are general information only, not personal advice.",
        investment_risk="The value of investments may fall as well as rise.",
        tax_disclaimer="Tax implications depend on your personal circumstances. Seek professional advice.",
        past_performance="Past performance is not a reliable indicator of future performance.",
        not_financial_advice="General information only. Consider obtaining personal financial advice.",
        regulatory_notice="ASIC regulated. AFS Licence required for financial services.",
    ),
    supported_brokers=["Interactive Brokers Australia", "CommSec", "SelfWealth"],
    supported_markets=["ASX", "NYSE", "NASDAQ"],
    language_codes=["en"],
)

# Switzerland Configuration
CH_CONFIG = JurisdictionConfig(
    jurisdiction=Jurisdiction.CH,
    name="Switzerland",
    currency="CHF",
    currency_symbol="CHF",
    enabled_features={
        FeatureFlag.LIVE_TRADING,
        FeatureFlag.PAPER_TRADING,
        FeatureFlag.FRACTIONAL_SHARES,
        FeatureFlag.AI_RECOMMENDATIONS,
        FeatureFlag.PORTFOLIO_OPTIMIZATION,
        FeatureFlag.ESG_SCREENING,
        FeatureFlag.DIVIDEND_REINVESTMENT,
        FeatureFlag.AUTO_REBALANCING,
        FeatureFlag.EXPORT_REPORTS,
    },
    disabled_features={
        FeatureFlag.OPTIONS_TRADING,
        FeatureFlag.MARGIN_TRADING,
        FeatureFlag.CRYPTO_TRADING,
        FeatureFlag.TAX_LOSS_HARVESTING,
    },
    tax_rules=TaxRule(
        capital_gains_short_term_rate=0.0,  # No capital gains tax for private investors
        capital_gains_long_term_rate=0.0,
        dividend_tax_rate=0.35,  # Withholding tax (reclaimable)
        wash_sale_rule=False,
        tax_advantaged_accounts=["Pillar 3a"],
        notes="No capital gains tax for private investors. Wealth tax applies.",
    ),
    trading_rules=TradingRule(
        pattern_day_trader_rule=False,
        settlement_days=2,
        fractional_shares_allowed=True,
        short_selling_allowed=True,
        margin_allowed=False,
        options_allowed=False,
        crypto_allowed=False,
        max_leverage=1.0,
        trading_hours_utc={"market_open": "08:00", "market_close": "16:30"},
        notes="SIX Swiss Exchange trading hours.",
    ),
    compliance=ComplianceRequirement(
        regulatory_bodies=[RegulatoryBody.FINMA],
        kyc_required=True,
        kyc_level="full",
        suitability_assessment_required=True,
        risk_disclosure_required=True,
        best_execution_required=True,
        trade_confirmation_required=True,
        annual_statement_required=True,
        record_retention_years=10,
        complaint_handling_required=True,
        notes="FINMA FinSA/FinIA regulations apply.",
    ),
    disclaimers=DisclaimerText(
        general_risk="Investing involves risk. You could lose part or all of your investment.",
        ai_disclaimer="AI recommendations are for informational purposes and not investment advice.",
        investment_risk="The value of investments can decrease as well as increase.",
        tax_disclaimer="Tax consequences vary. Consult a Swiss tax advisor.",
        past_performance="Past performance is no guarantee of future results.",
        not_financial_advice="This does not constitute investment advice.",
        regulatory_notice="Subject to FINMA regulations.",
    ),
    supported_brokers=["Interactive Brokers Switzerland", "Swissquote", "PostFinance"],
    supported_markets=["SIX", "NYSE", "NASDAQ", "Euronext"],
    language_codes=["en", "de", "fr", "it"],
)

# Singapore Configuration
SG_CONFIG = JurisdictionConfig(
    jurisdiction=Jurisdiction.SG,
    name="Singapore",
    currency="SGD",
    currency_symbol="S$",
    enabled_features={
        FeatureFlag.LIVE_TRADING,
        FeatureFlag.PAPER_TRADING,
        FeatureFlag.FRACTIONAL_SHARES,
        FeatureFlag.AI_RECOMMENDATIONS,
        FeatureFlag.PORTFOLIO_OPTIMIZATION,
        FeatureFlag.RETIREMENT_PLANNING,
        FeatureFlag.ESG_SCREENING,
        FeatureFlag.DIVIDEND_REINVESTMENT,
        FeatureFlag.AUTO_REBALANCING,
        FeatureFlag.EXPORT_REPORTS,
    },
    disabled_features={
        FeatureFlag.OPTIONS_TRADING,
        FeatureFlag.MARGIN_TRADING,
        FeatureFlag.CRYPTO_TRADING,
        FeatureFlag.TAX_LOSS_HARVESTING,
    },
    tax_rules=TaxRule(
        capital_gains_short_term_rate=0.0,  # No capital gains tax
        capital_gains_long_term_rate=0.0,
        dividend_tax_rate=0.0,  # No dividend tax for individuals
        wash_sale_rule=False,
        tax_advantaged_accounts=["CPF Investment Scheme", "SRS"],
        notes="No capital gains tax. No dividend tax for individuals.",
    ),
    trading_rules=TradingRule(
        pattern_day_trader_rule=False,
        settlement_days=2,
        fractional_shares_allowed=True,
        short_selling_allowed=True,
        margin_allowed=False,
        options_allowed=False,
        crypto_allowed=False,
        max_leverage=1.0,
        trading_hours_utc={"market_open": "01:00", "market_close": "09:00"},
        notes="SGX trading hours.",
    ),
    compliance=ComplianceRequirement(
        regulatory_bodies=[RegulatoryBody.MAS],
        kyc_required=True,
        kyc_level="enhanced",
        suitability_assessment_required=True,
        risk_disclosure_required=True,
        best_execution_required=True,
        trade_confirmation_required=True,
        annual_statement_required=True,
        record_retention_years=5,
        complaint_handling_required=True,
        notes="MAS regulations apply. FAA/SFA licensed.",
    ),
    disclaimers=DisclaimerText(
        general_risk="Investments carry risk. You may lose your principal.",
        ai_disclaimer="AI recommendations are for information only and do not constitute advice.",
        investment_risk="The value of investments can go down as well as up.",
        tax_disclaimer="While Singapore has no CGT, your tax residency may differ.",
        past_performance="Past performance is not indicative of future performance.",
        not_financial_advice="This is not financial advice. Seek professional advice if needed.",
        regulatory_notice="Regulated by the Monetary Authority of Singapore (MAS).",
    ),
    supported_brokers=["Interactive Brokers Singapore", "Tiger Brokers", "Moomoo"],
    supported_markets=["SGX", "NYSE", "NASDAQ", "HKEX"],
    language_codes=["en", "zh"],
)

# Hong Kong Configuration
HK_CONFIG = JurisdictionConfig(
    jurisdiction=Jurisdiction.HK,
    name="Hong Kong",
    currency="HKD",
    currency_symbol="HK$",
    enabled_features={
        FeatureFlag.LIVE_TRADING,
        FeatureFlag.PAPER_TRADING,
        FeatureFlag.AI_RECOMMENDATIONS,
        FeatureFlag.PORTFOLIO_OPTIMIZATION,
        FeatureFlag.ESG_SCREENING,
        FeatureFlag.DIVIDEND_REINVESTMENT,
        FeatureFlag.AUTO_REBALANCING,
        FeatureFlag.EXPORT_REPORTS,
    },
    disabled_features={
        FeatureFlag.FRACTIONAL_SHARES,  # Limited
        FeatureFlag.OPTIONS_TRADING,
        FeatureFlag.MARGIN_TRADING,
        FeatureFlag.CRYPTO_TRADING,
        FeatureFlag.TAX_LOSS_HARVESTING,
    },
    tax_rules=TaxRule(
        capital_gains_short_term_rate=0.0,  # No capital gains tax
        capital_gains_long_term_rate=0.0,
        dividend_tax_rate=0.0,  # No dividend tax
        wash_sale_rule=False,
        tax_advantaged_accounts=["MPF"],
        notes="No capital gains or dividend tax for individuals.",
    ),
    trading_rules=TradingRule(
        pattern_day_trader_rule=False,
        settlement_days=2,
        fractional_shares_allowed=False,
        short_selling_allowed=True,
        margin_allowed=False,
        options_allowed=False,
        crypto_allowed=False,
        max_leverage=1.0,
        trading_hours_utc={"market_open": "01:30", "market_close": "08:00"},
        notes="HKEX trading hours with lunch break.",
    ),
    compliance=ComplianceRequirement(
        regulatory_bodies=[RegulatoryBody.SFC],
        kyc_required=True,
        kyc_level="enhanced",
        suitability_assessment_required=True,
        risk_disclosure_required=True,
        best_execution_required=True,
        trade_confirmation_required=True,
        annual_statement_required=True,
        record_retention_years=7,
        complaint_handling_required=True,
        notes="SFC regulations apply. Type 1 licence required.",
    ),
    disclaimers=DisclaimerText(
        general_risk="Investments carry risk. You may lose money.",
        ai_disclaimer="AI recommendations are informational only, not investment advice.",
        investment_risk="The value of investments may fluctuate.",
        tax_disclaimer="Hong Kong has no CGT. Your tax residency may have different rules.",
        past_performance="Past performance does not guarantee future results.",
        not_financial_advice="This is not investment advice. Consult a licensed advisor.",
        regulatory_notice="Regulated by the Securities and Futures Commission (SFC).",
    ),
    supported_brokers=["Interactive Brokers HK", "Futu", "Tiger Brokers"],
    supported_markets=["HKEX", "NYSE", "NASDAQ", "SSE", "SZSE"],
    language_codes=["en", "zh"],
)

# Other/Default Configuration
OTHER_CONFIG = JurisdictionConfig(
    jurisdiction=Jurisdiction.OTHER,
    name="Other",
    currency="USD",
    currency_symbol="$",
    enabled_features={
        FeatureFlag.PAPER_TRADING,
        FeatureFlag.AI_RECOMMENDATIONS,
        FeatureFlag.PORTFOLIO_OPTIMIZATION,
        FeatureFlag.ESG_SCREENING,
        FeatureFlag.EXPORT_REPORTS,
    },
    disabled_features={
        FeatureFlag.LIVE_TRADING,  # Disabled until jurisdiction verified
        FeatureFlag.FRACTIONAL_SHARES,
        FeatureFlag.OPTIONS_TRADING,
        FeatureFlag.MARGIN_TRADING,
        FeatureFlag.CRYPTO_TRADING,
        FeatureFlag.TAX_LOT_OPTIMIZATION,
        FeatureFlag.TAX_LOSS_HARVESTING,
        FeatureFlag.RETIREMENT_PLANNING,
        FeatureFlag.DIVIDEND_REINVESTMENT,
        FeatureFlag.AUTO_REBALANCING,
    },
    tax_rules=TaxRule(notes="Please verify tax rules with a local professional."),
    trading_rules=TradingRule(
        fractional_shares_allowed=False,
        short_selling_allowed=False,
        margin_allowed=False,
        options_allowed=False,
        crypto_allowed=False,
        notes="Paper trading only. Contact support to enable live trading.",
    ),
    compliance=ComplianceRequirement(
        kyc_required=True,
        kyc_level="full",
        suitability_assessment_required=True,
        risk_disclosure_required=True,
        notes="Full KYC required for unsupported jurisdictions.",
    ),
    disclaimers=DisclaimerText(
        general_risk="Investing involves risk. You may lose your investment.",
        ai_disclaimer="AI recommendations are for informational purposes only.",
        investment_risk="Investment values can fluctuate.",
        tax_disclaimer="Tax rules vary by jurisdiction. Consult a local tax advisor.",
        past_performance="Past performance does not guarantee future results.",
        not_financial_advice="This is not financial advice.",
        regulatory_notice="Please verify regulatory requirements in your jurisdiction.",
    ),
    supported_brokers=[],
    supported_markets=["NYSE", "NASDAQ"],
    language_codes=["en"],
)


# =============================================================================
# JURISDICTION SERVICE
# =============================================================================

# Mapping of jurisdictions to their configurations
JURISDICTION_CONFIGS: dict[Jurisdiction, JurisdictionConfig] = {
    Jurisdiction.US: US_CONFIG,
    Jurisdiction.UK: UK_CONFIG,
    Jurisdiction.EU: EU_CONFIG,
    Jurisdiction.CA: CA_CONFIG,
    Jurisdiction.AU: AU_CONFIG,
    Jurisdiction.CH: CH_CONFIG,
    Jurisdiction.SG: SG_CONFIG,
    Jurisdiction.HK: HK_CONFIG,
    Jurisdiction.OTHER: OTHER_CONFIG,
}


class JurisdictionService:
    """
    Service for managing jurisdiction-specific configurations and rules.
    """

    def __init__(self):
        """Initialize the jurisdiction service."""
        self._configs = JURISDICTION_CONFIGS

    def get_config(self, jurisdiction: Jurisdiction) -> JurisdictionConfig:
        """
        Get the configuration for a jurisdiction.

        Args:
            jurisdiction: The jurisdiction to get config for

        Returns:
            JurisdictionConfig for the jurisdiction
        """
        return self._configs.get(jurisdiction, OTHER_CONFIG)

    def get_all_jurisdictions(self) -> list[dict[str, Any]]:
        """
        Get summary of all supported jurisdictions.

        Returns:
            List of jurisdiction summaries
        """
        return [
            {
                "code": j.value,
                "name": config.name,
                "currency": config.currency,
                "currency_symbol": config.currency_symbol,
                "live_trading_enabled": config.is_feature_enabled(FeatureFlag.LIVE_TRADING),
                "languages": config.language_codes,
            }
            for j, config in self._configs.items()
        ]

    def is_feature_enabled(self, jurisdiction: Jurisdiction, feature: FeatureFlag) -> bool:
        """
        Check if a feature is enabled for a jurisdiction.

        Args:
            jurisdiction: The jurisdiction to check
            feature: The feature flag to check

        Returns:
            True if feature is enabled
        """
        config = self.get_config(jurisdiction)
        return config.is_feature_enabled(feature)

    def get_enabled_features(self, jurisdiction: Jurisdiction) -> list[str]:
        """
        Get list of enabled features for a jurisdiction.

        Args:
            jurisdiction: The jurisdiction

        Returns:
            List of enabled feature names
        """
        config = self.get_config(jurisdiction)
        return [f.value for f in config.enabled_features]

    def get_disabled_features(self, jurisdiction: Jurisdiction) -> list[str]:
        """
        Get list of disabled features for a jurisdiction.

        Args:
            jurisdiction: The jurisdiction

        Returns:
            List of disabled feature names
        """
        config = self.get_config(jurisdiction)
        return [f.value for f in config.disabled_features]

    def get_disclaimers(self, jurisdiction: Jurisdiction) -> list[str]:
        """
        Get all required disclaimers for a jurisdiction.

        Args:
            jurisdiction: The jurisdiction

        Returns:
            List of disclaimer texts
        """
        config = self.get_config(jurisdiction)
        return config.get_required_disclaimers()

    def get_tax_rules(self, jurisdiction: Jurisdiction) -> dict[str, Any]:
        """
        Get tax rules for a jurisdiction.

        Args:
            jurisdiction: The jurisdiction

        Returns:
            Tax rules as a dictionary
        """
        config = self.get_config(jurisdiction)
        rules = config.tax_rules
        return {
            "capital_gains_short_term_rate": rules.capital_gains_short_term_rate,
            "capital_gains_long_term_rate": rules.capital_gains_long_term_rate,
            "long_term_holding_days": rules.long_term_holding_days,
            "dividend_tax_rate": rules.dividend_tax_rate,
            "wash_sale_rule": rules.wash_sale_rule,
            "wash_sale_days": rules.wash_sale_days if rules.wash_sale_rule else None,
            "bed_and_breakfast_rule": rules.bed_and_breakfast_rule,
            "superficial_loss_rule": rules.superficial_loss_rule,
            "tax_advantaged_accounts": rules.tax_advantaged_accounts,
            "notes": rules.notes,
        }

    def get_trading_rules(self, jurisdiction: Jurisdiction) -> dict[str, Any]:
        """
        Get trading rules for a jurisdiction.

        Args:
            jurisdiction: The jurisdiction

        Returns:
            Trading rules as a dictionary
        """
        config = self.get_config(jurisdiction)
        rules = config.trading_rules
        return {
            "pattern_day_trader_rule": rules.pattern_day_trader_rule,
            "pdt_minimum_equity": rules.pdt_minimum_equity
            if rules.pattern_day_trader_rule
            else None,
            "settlement_days": rules.settlement_days,
            "fractional_shares_allowed": rules.fractional_shares_allowed,
            "short_selling_allowed": rules.short_selling_allowed,
            "margin_allowed": rules.margin_allowed,
            "margin_minimum_equity": rules.margin_minimum_equity if rules.margin_allowed else None,
            "options_allowed": rules.options_allowed,
            "crypto_allowed": rules.crypto_allowed,
            "max_leverage": rules.max_leverage,
            "trading_hours_utc": rules.trading_hours_utc,
            "notes": rules.notes,
        }

    def get_compliance_requirements(self, jurisdiction: Jurisdiction) -> dict[str, Any]:
        """
        Get compliance requirements for a jurisdiction.

        Args:
            jurisdiction: The jurisdiction

        Returns:
            Compliance requirements as a dictionary
        """
        config = self.get_config(jurisdiction)
        req = config.compliance
        return {
            "regulatory_bodies": [r.value for r in req.regulatory_bodies],
            "kyc_required": req.kyc_required,
            "kyc_level": req.kyc_level,
            "suitability_assessment_required": req.suitability_assessment_required,
            "risk_disclosure_required": req.risk_disclosure_required,
            "best_execution_required": req.best_execution_required,
            "order_routing_disclosure": req.order_routing_disclosure,
            "trade_confirmation_required": req.trade_confirmation_required,
            "annual_statement_required": req.annual_statement_required,
            "record_retention_years": req.record_retention_years,
            "complaint_handling_required": req.complaint_handling_required,
            "data_residency_required": req.data_residency_required,
            "data_residency_region": req.data_residency_region,
            "notes": req.notes,
        }

    def validate_user_jurisdiction(self, country_code: str, jurisdiction: Jurisdiction) -> bool:
        """
        Validate that a country code matches the claimed jurisdiction.

        Args:
            country_code: ISO 3166-1 alpha-2 country code
            jurisdiction: Claimed jurisdiction

        Returns:
            True if valid
        """
        # Map country codes to jurisdictions
        country_jurisdiction_map = {
            "US": Jurisdiction.US,
            "GB": Jurisdiction.UK,  # Great Britain
            "UK": Jurisdiction.UK,  # Alias
            # EU member states
            "DE": Jurisdiction.EU,
            "FR": Jurisdiction.EU,
            "IT": Jurisdiction.EU,
            "ES": Jurisdiction.EU,
            "NL": Jurisdiction.EU,
            "BE": Jurisdiction.EU,
            "AT": Jurisdiction.EU,
            "PT": Jurisdiction.EU,
            "GR": Jurisdiction.EU,
            "IE": Jurisdiction.EU,
            "FI": Jurisdiction.EU,
            "SE": Jurisdiction.EU,
            "DK": Jurisdiction.EU,
            "PL": Jurisdiction.EU,
            "CZ": Jurisdiction.EU,
            "HU": Jurisdiction.EU,
            "RO": Jurisdiction.EU,
            "BG": Jurisdiction.EU,
            "SK": Jurisdiction.EU,
            "SI": Jurisdiction.EU,
            "HR": Jurisdiction.EU,
            "LT": Jurisdiction.EU,
            "LV": Jurisdiction.EU,
            "EE": Jurisdiction.EU,
            "CY": Jurisdiction.EU,
            "MT": Jurisdiction.EU,
            "LU": Jurisdiction.EU,
            "CA": Jurisdiction.CA,
            "AU": Jurisdiction.AU,
            "CH": Jurisdiction.CH,
            "SG": Jurisdiction.SG,
            "HK": Jurisdiction.HK,
        }

        expected = country_jurisdiction_map.get(country_code.upper())
        if expected is None:
            # Unknown country -> OTHER is acceptable
            return jurisdiction == Jurisdiction.OTHER

        return expected == jurisdiction

    def get_supported_brokers(self, jurisdiction: Jurisdiction) -> list[str]:
        """Get list of supported brokers for a jurisdiction."""
        config = self.get_config(jurisdiction)
        return config.supported_brokers

    def get_supported_markets(self, jurisdiction: Jurisdiction) -> list[str]:
        """Get list of supported markets for a jurisdiction."""
        config = self.get_config(jurisdiction)
        return config.supported_markets

    def get_terms_version(self, jurisdiction: Jurisdiction) -> str:
        """Get current terms version for a jurisdiction."""
        config = self.get_config(jurisdiction)
        return config.terms_version

    def check_terms_accepted(
        self, jurisdiction: Jurisdiction, accepted_version: str | None
    ) -> bool:
        """
        Check if user has accepted current terms.

        Args:
            jurisdiction: User's jurisdiction
            accepted_version: Version user accepted

        Returns:
            True if current terms are accepted
        """
        if not accepted_version:
            return False

        config = self.get_config(jurisdiction)
        return accepted_version >= config.terms_version


# Singleton instance
_jurisdiction_service: JurisdictionService | None = None


def get_jurisdiction_service() -> JurisdictionService:
    """Get the jurisdiction service singleton."""
    global _jurisdiction_service
    if _jurisdiction_service is None:
        _jurisdiction_service = JurisdictionService()
    return _jurisdiction_service
