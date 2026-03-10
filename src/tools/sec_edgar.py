"""
SEC EDGAR Data Integration

Fetches and parses SEC filings for fundamental analysis,
insider trading signals, and institutional ownership changes.
"""

import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any

import requests

from src.utils.logger import get_logger

logger = get_logger(__name__)


class FilingType(StrEnum):
    """SEC filing types."""

    FORM_10K = "10-K"
    FORM_10Q = "10-Q"
    FORM_8K = "8-K"
    FORM_4 = "4"  # Insider transactions
    FORM_13F = "13F-HR"  # Institutional holdings
    FORM_13D = "SC 13D"  # Activist positions
    FORM_13G = "SC 13G"  # Passive holdings
    DEF_14A = "DEF 14A"  # Proxy statements


@dataclass
class SECFiling:
    """Represents an SEC filing."""

    ticker: str
    cik: str
    company_name: str
    filing_type: str
    filing_date: datetime
    accession_number: str
    document_url: str
    description: str | None = None


@dataclass
class InsiderTransaction:
    """Represents an insider transaction from Form 4."""

    ticker: str
    insider_name: str
    insider_title: str
    transaction_date: datetime
    transaction_type: str  # P (Purchase), S (Sale), A (Award), etc.
    shares: float
    price: float | None
    shares_owned_after: float
    is_direct: bool = True
    filing_date: datetime | None = None


@dataclass
class InstitutionalHolding:
    """Represents an institutional holding from 13F."""

    institution_name: str
    cik: str
    ticker: str
    shares: int
    value: float  # In thousands
    filing_date: datetime
    report_date: datetime
    change_shares: int | None = None
    change_pct: float | None = None


class SECEdgarClient:
    """
    Client for fetching data from SEC EDGAR.

    Provides access to:
    - Company filings (10-K, 10-Q, 8-K)
    - Insider transactions (Form 4)
    - Institutional holdings (13F)
    - Activist positions (13D/13G)
    """

    BASE_URL = "https://www.sec.gov"
    EDGAR_URL = f"{BASE_URL}/cgi-bin/browse-edgar"
    COMPANY_FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts"
    SUBMISSIONS_URL = "https://data.sec.gov/submissions"

    # Required headers for SEC API
    HEADERS = {
        "User-Agent": "RoboAdvisor/1.0 (contact@example.com)",
        "Accept-Encoding": "gzip, deflate",
        "Host": "www.sec.gov",
    }

    # CIK lookup cache
    _cik_cache: dict[str, str] = {}

    def __init__(self, user_agent_email: str = "contact@example.com"):
        """
        Initialize SEC EDGAR client.

        Args:
            user_agent_email: Email for SEC API user agent (required by SEC)
        """
        self.headers = {
            "User-Agent": f"RoboAdvisor/1.0 ({user_agent_email})",
            "Accept-Encoding": "gzip, deflate",
        }
        self.session = requests.Session()
        self.session.headers.update(self.headers)

        # Rate limiting
        self.last_request_time = 0
        self.min_request_interval = 0.1  # 10 requests per second max

    def _rate_limit(self):
        """Ensure we don't exceed SEC rate limits."""
        elapsed = time.time() - self.last_request_time
        if elapsed < self.min_request_interval:
            # Sync sleep: this method is called from sync context using blocking requests.Session
            time.sleep(self.min_request_interval - elapsed)
        self.last_request_time = time.time()

    def _make_request(
        self,
        url: str,
        params: dict = None,
        *,
        max_retries: int = 3,
    ) -> requests.Response:
        """Make rate-limited request to SEC with exponential backoff.

        Retries on 429 (rate limit) and 503 (service unavailable) responses
        with exponential backoff.  Other HTTP errors are raised immediately.
        """
        last_exc: requests.RequestException | None = None
        for attempt in range(max_retries):
            self._rate_limit()
            try:
                response = self.session.get(url, params=params, timeout=30)
                response.raise_for_status()
                return response
            except requests.RequestException as e:
                last_exc = e
                status = getattr(getattr(e, "response", None), "status_code", None)
                if status in (429, 503) and attempt < max_retries - 1:
                    wait = 2**attempt  # 1s, 2s, 4s
                    logger.warning(
                        "SEC API %s (attempt %d/%d) — retrying in %ds: %s",
                        status,
                        attempt + 1,
                        max_retries,
                        wait,
                        url,
                    )
                    time.sleep(wait)
                    continue
                logger.error("SEC API request failed: %s", e)
                raise
        # Should not reach here, but guard against it
        if last_exc:
            raise last_exc
        raise RuntimeError("SEC request failed after retries")

    def get_cik(self, ticker: str) -> str | None:
        """
        Get CIK (Central Index Key) for a ticker.

        Args:
            ticker: Stock ticker symbol

        Returns:
            10-digit CIK string or None
        """
        ticker = ticker.upper()

        # Check cache
        if ticker in self._cik_cache:
            return self._cik_cache[ticker]

        try:
            # Use SEC's company tickers JSON
            url = "https://www.sec.gov/files/company_tickers.json"
            response = self._make_request(url)
            data = response.json()

            for entry in data.values():
                if entry.get("ticker", "").upper() == ticker:
                    cik = str(entry["cik_str"]).zfill(10)
                    self._cik_cache[ticker] = cik
                    return cik

            logger.warning(f"CIK not found for ticker: {ticker}")
            return None

        except Exception as e:
            logger.error(f"Error fetching CIK for {ticker}: {e}")
            return None

    def get_company_filings(
        self,
        ticker: str,
        filing_types: list[FilingType] = None,
        start_date: datetime = None,
        limit: int = 40,
    ) -> list[SECFiling]:
        """
        Get recent SEC filings for a company.

        Args:
            ticker: Stock ticker
            filing_types: Types of filings to retrieve
            start_date: Filter filings after this date
            limit: Maximum number of filings

        Returns:
            List of SECFiling objects
        """
        cik = self.get_cik(ticker)
        if not cik:
            return []

        try:
            # Use submissions API
            url = f"{self.SUBMISSIONS_URL}/CIK{cik}.json"
            response = self._make_request(url)
            data = response.json()

            company_name = data.get("name", "")
            filings = []

            recent = data.get("filings", {}).get("recent", {})
            if not recent:
                return []

            forms = recent.get("form", [])
            dates = recent.get("filingDate", [])
            accessions = recent.get("accessionNumber", [])
            descriptions = recent.get("primaryDocument", [])

            for i in range(min(len(forms), limit)):
                form = forms[i]

                # Filter by filing type
                if filing_types:
                    type_strs = [ft.value for ft in filing_types]
                    if form not in type_strs:
                        continue

                filing_date = datetime.strptime(dates[i], "%Y-%m-%d").replace(tzinfo=UTC)

                # Filter by date
                if start_date and filing_date < start_date:
                    continue

                accession = accessions[i].replace("-", "")
                doc_url = f"{self.BASE_URL}/Archives/edgar/data/{cik}/{accession}/{descriptions[i]}"

                filings.append(
                    SECFiling(
                        ticker=ticker,
                        cik=cik,
                        company_name=company_name,
                        filing_type=form,
                        filing_date=filing_date,
                        accession_number=accessions[i],
                        document_url=doc_url,
                        description=descriptions[i],
                    )
                )

            return filings

        except Exception as e:
            logger.error(f"Error fetching filings for {ticker}: {e}")
            return []

    def get_insider_transactions(
        self, ticker: str, days_back: int = 90
    ) -> list[InsiderTransaction]:
        """
        Get insider transactions (Form 4 filings) for a company.

        Args:
            ticker: Stock ticker
            days_back: Number of days to look back

        Returns:
            List of InsiderTransaction objects
        """
        cik = self.get_cik(ticker)
        if not cik:
            return []

        transactions = []
        start_date = datetime.now(UTC) - timedelta(days=days_back)

        try:
            # Get Form 4 filings
            filings = self.get_company_filings(
                ticker=ticker, filing_types=[FilingType.FORM_4], start_date=start_date, limit=100
            )

            for filing in filings:
                # Parse Form 4 XML
                form4_transactions = self._parse_form4(filing)
                transactions.extend(form4_transactions)

            return transactions

        except Exception as e:
            logger.error(f"Error fetching insider transactions for {ticker}: {e}")
            return []

    def _parse_form4(self, filing: SECFiling) -> list[InsiderTransaction]:
        """Parse Form 4 XML filing."""
        transactions = []

        try:
            # Get the XML document
            # Form 4s have an XML version
            xml_url = filing.document_url.replace(".htm", ".xml").replace(".html", ".xml")
            if not xml_url.endswith(".xml"):
                # Try to find XML in the filing
                accession = filing.accession_number.replace("-", "")
                xml_url = (
                    f"{self.BASE_URL}/Archives/edgar/data/{filing.cik}/{accession}/primary_doc.xml"
                )

            response = self._make_request(xml_url)
            root = ET.fromstring(response.content)

            # Extract reporting owner info
            owner_elem = root.find(".//reportingOwner")
            if owner_elem is None:
                return transactions

            owner_name_elem = owner_elem.find(".//rptOwnerName")
            owner_name = owner_name_elem.text if owner_name_elem is not None else "Unknown"

            title_elem = owner_elem.find(".//officerTitle")
            owner_title = title_elem.text if title_elem is not None else ""

            # Parse non-derivative transactions
            for tx in root.findall(".//nonDerivativeTransaction"):
                tx_data = self._parse_transaction_element(
                    tx, filing.ticker, owner_name, owner_title, filing.filing_date
                )
                if tx_data:
                    transactions.append(tx_data)

            return transactions

        except Exception as e:
            logger.debug(f"Could not parse Form 4 {filing.accession_number}: {e}")
            return []

    def _parse_transaction_element(
        self,
        tx_elem: ET.Element,
        ticker: str,
        owner_name: str,
        owner_title: str,
        filing_date: datetime,
    ) -> InsiderTransaction | None:
        """Parse a transaction element from Form 4 XML."""
        try:
            # Transaction date
            date_elem = tx_elem.find(".//transactionDate/value")
            if date_elem is None:
                return None
            tx_date = datetime.strptime(date_elem.text, "%Y-%m-%d").replace(tzinfo=UTC)

            # Transaction code
            code_elem = tx_elem.find(".//transactionCoding/transactionCode")
            tx_code = code_elem.text if code_elem is not None else ""

            # Shares
            shares_elem = tx_elem.find(".//transactionAmounts/transactionShares/value")
            shares = float(shares_elem.text) if shares_elem is not None else 0

            # Price
            price_elem = tx_elem.find(".//transactionAmounts/transactionPricePerShare/value")
            price = float(price_elem.text) if price_elem is not None and price_elem.text else None

            # Shares owned after
            owned_elem = tx_elem.find(
                ".//postTransactionAmounts/sharesOwnedFollowingTransaction/value"
            )
            shares_after = float(owned_elem.text) if owned_elem is not None else 0

            # Direct/Indirect ownership
            ownership_elem = tx_elem.find(".//ownershipNature/directOrIndirectOwnership/value")
            is_direct = ownership_elem is None or ownership_elem.text == "D"

            # Acquisition or disposition
            ad_elem = tx_elem.find(".//transactionAmounts/transactionAcquiredDisposedCode/value")
            if ad_elem is not None and ad_elem.text == "D":
                shares = -shares  # Disposition

            return InsiderTransaction(
                ticker=ticker,
                insider_name=owner_name,
                insider_title=owner_title,
                transaction_date=tx_date,
                transaction_type=tx_code,
                shares=shares,
                price=price,
                shares_owned_after=shares_after,
                is_direct=is_direct,
                filing_date=filing_date,
            )

        except Exception as e:
            logger.debug(f"Error parsing transaction element: {e}")
            return None

    def get_company_facts(self, ticker: str) -> dict[str, Any]:
        """
        Get XBRL company facts (financial data) from SEC.

        Args:
            ticker: Stock ticker

        Returns:
            Dictionary of financial facts by concept
        """
        cik = self.get_cik(ticker)
        if not cik:
            return {}

        try:
            url = f"{self.COMPANY_FACTS_URL}/CIK{cik}.json"
            response = self._make_request(url)
            return response.json()
        except Exception as e:
            logger.error(f"Error fetching company facts for {ticker}: {e}")
            return {}

    def extract_financial_metric(
        self,
        facts: dict[str, Any],
        concept: str,
        taxonomy: str = "us-gaap",
        units: str = "USD",
        periods: int = 4,
    ) -> list[tuple[str, float]]:
        """
        Extract a specific financial metric from company facts.

        Args:
            facts: Company facts dictionary
            concept: XBRL concept name (e.g., "Revenues", "NetIncomeLoss")
            taxonomy: Taxonomy (usually "us-gaap")
            units: Units (usually "USD")
            periods: Number of periods to return

        Returns:
            List of (period_end_date, value) tuples
        """
        try:
            concept_data = facts.get("facts", {}).get(taxonomy, {}).get(concept, {})
            units_data = concept_data.get("units", {}).get(units, [])

            # Filter to 10-K and 10-Q filings, sort by date
            annual_data = [
                item
                for item in units_data
                if item.get("form") in ["10-K", "10-Q"] and "end" in item
            ]

            # Sort by end date descending
            annual_data.sort(key=lambda x: x["end"], reverse=True)

            results = []
            for item in annual_data[:periods]:
                results.append((item["end"], item["val"]))

            return results

        except Exception as e:
            logger.debug(f"Error extracting {concept}: {e}")
            return []

    def get_key_financials(self, ticker: str) -> dict[str, Any]:
        """
        Get key financial metrics for a company from SEC filings.

        Args:
            ticker: Stock ticker

        Returns:
            Dictionary of financial metrics
        """
        facts = self.get_company_facts(ticker)
        if not facts:
            return {}

        # Common XBRL concepts
        metrics = {
            "revenue": self.extract_financial_metric(facts, "Revenues")
            or self.extract_financial_metric(
                facts, "RevenueFromContractWithCustomerExcludingAssessedTax"
            ),
            "net_income": self.extract_financial_metric(facts, "NetIncomeLoss"),
            "total_assets": self.extract_financial_metric(facts, "Assets"),
            "total_liabilities": self.extract_financial_metric(facts, "Liabilities"),
            "stockholders_equity": self.extract_financial_metric(facts, "StockholdersEquity"),
            "operating_income": self.extract_financial_metric(facts, "OperatingIncomeLoss"),
            "gross_profit": self.extract_financial_metric(facts, "GrossProfit"),
            "eps_basic": self.extract_financial_metric(
                facts, "EarningsPerShareBasic", units="USD/shares"
            ),
            "eps_diluted": self.extract_financial_metric(
                facts, "EarningsPerShareDiluted", units="USD/shares"
            ),
            "shares_outstanding": self.extract_financial_metric(
                facts, "CommonStockSharesOutstanding", units="shares"
            ),
        }

        return {k: v for k, v in metrics.items() if v}

    def get_insider_sentiment(self, ticker: str, days: int = 90) -> dict[str, Any]:
        """
        Analyze insider trading sentiment for a stock.

        Args:
            ticker: Stock ticker
            days: Days to analyze

        Returns:
            Sentiment analysis dictionary
        """
        transactions = self.get_insider_transactions(ticker, days_back=days)

        if not transactions:
            return {
                "ticker": ticker,
                "period_days": days,
                "total_transactions": 0,
                "sentiment": "neutral",
                "signal_strength": 0,
            }

        # Analyze transactions
        buys = [t for t in transactions if t.transaction_type == "P" or t.shares > 0]
        sells = [t for t in transactions if t.transaction_type == "S" or t.shares < 0]

        buy_value = sum(abs(t.shares) * (t.price or 0) for t in buys if t.price)
        sell_value = sum(abs(t.shares) * (t.price or 0) for t in sells if t.price)

        # Calculate sentiment
        total_value = buy_value + sell_value
        if total_value > 0:
            buy_ratio = buy_value / total_value
        else:
            buy_ratio = 0.5

        if buy_ratio > 0.7:
            sentiment = "bullish"
            signal_strength = min(100, (buy_ratio - 0.5) * 200)
        elif buy_ratio < 0.3:
            sentiment = "bearish"
            signal_strength = min(100, (0.5 - buy_ratio) * 200)
        else:
            sentiment = "neutral"
            signal_strength = 0

        # Check for cluster buys (multiple insiders buying)
        unique_buyers = set(t.insider_name for t in buys)
        cluster_buy = len(unique_buyers) >= 3

        return {
            "ticker": ticker,
            "period_days": days,
            "total_transactions": len(transactions),
            "buys": len(buys),
            "sells": len(sells),
            "buy_value": buy_value,
            "sell_value": sell_value,
            "sentiment": sentiment,
            "signal_strength": signal_strength,
            "cluster_buy": cluster_buy,
            "unique_insiders_buying": len(unique_buyers),
            "notable_transactions": [
                {
                    "name": t.insider_name,
                    "title": t.insider_title,
                    "type": "BUY" if t.shares > 0 else "SELL",
                    "shares": abs(t.shares),
                    "value": abs(t.shares) * (t.price or 0) if t.price else None,
                    "date": t.transaction_date.isoformat(),
                }
                for t in sorted(transactions, key=lambda x: abs(x.shares), reverse=True)[:5]
            ],
        }


def create_sec_client(email: str = "contact@example.com") -> SECEdgarClient:
    """
    Create an SEC EDGAR client.

    Args:
        email: Contact email for SEC API (required by SEC)

    Returns:
        Configured SECEdgarClient
    """
    return SECEdgarClient(user_agent_email=email)


# ============================================================================
# SMOLAGENTS TOOLS FOR SEC DATA
# ============================================================================

from smolagents import tool


@tool
def get_sec_filings(ticker: str, filing_type: str = "10-K", limit: int = 5) -> str:
    """
    Get recent SEC filings for a company.

    Args:
        ticker: Stock ticker symbol (e.g., "AAPL")
        filing_type: Type of filing ("10-K", "10-Q", "8-K", "4")
        limit: Maximum number of filings to return

    Returns:
        Summary of recent filings with links
    """
    client = create_sec_client()

    # Map filing type string to enum
    filing_type_map = {
        "10-K": FilingType.FORM_10K,
        "10-Q": FilingType.FORM_10Q,
        "8-K": FilingType.FORM_8K,
        "4": FilingType.FORM_4,
        "13F": FilingType.FORM_13F,
    }

    ft = filing_type_map.get(filing_type.upper())
    if not ft:
        return f"Unknown filing type: {filing_type}. Use one of: 10-K, 10-Q, 8-K, 4, 13F"

    filings = client.get_company_filings(ticker=ticker, filing_types=[ft], limit=limit)

    if not filings:
        return f"No {filing_type} filings found for {ticker}"

    lines = [f"# {ticker} - Recent {filing_type} Filings\n"]
    for f in filings:
        lines.append(f"## {f.filing_date.strftime('%Y-%m-%d')}")
        lines.append(f"- **Company:** {f.company_name}")
        lines.append(f"- **Accession:** {f.accession_number}")
        lines.append(f"- **Document:** [{f.description}]({f.document_url})")
        lines.append("")

    return "\n".join(lines)


@tool
def get_insider_trading_activity(ticker: str, days: int = 90) -> str:
    """
    Get insider trading activity and sentiment analysis for a stock.

    Args:
        ticker: Stock ticker symbol
        days: Number of days to analyze (default 90)

    Returns:
        Analysis of insider buying/selling activity
    """
    client = create_sec_client()
    sentiment = client.get_insider_sentiment(ticker, days=days)

    lines = [f"# {ticker} - Insider Trading Analysis ({days} days)\n"]

    lines.append(f"## Sentiment: {sentiment['sentiment'].upper()}")
    lines.append(f"- Signal Strength: {sentiment['signal_strength']:.0f}/100")
    lines.append(f"- Total Transactions: {sentiment['total_transactions']}")
    lines.append(f"- Buys: {sentiment['buys']}")
    lines.append(f"- Sells: {sentiment['sells']}")

    if sentiment.get("buy_value") or sentiment.get("sell_value"):
        lines.append(f"- Buy Value: ${sentiment.get('buy_value', 0):,.0f}")
        lines.append(f"- Sell Value: ${sentiment.get('sell_value', 0):,.0f}")

    if sentiment.get("cluster_buy"):
        lines.append("\n⚠️ **CLUSTER BUY DETECTED** - Multiple insiders buying")
        lines.append(f"   Unique insiders buying: {sentiment.get('unique_insiders_buying', 0)}")

    if sentiment.get("notable_transactions"):
        lines.append("\n## Notable Transactions")
        for tx in sentiment["notable_transactions"]:
            value_str = f"${tx['value']:,.0f}" if tx["value"] else "N/A"
            lines.append(f"- **{tx['name']}** ({tx['title']})")
            lines.append(f"  - {tx['type']}: {tx['shares']:,.0f} shares ({value_str})")
            lines.append(f"  - Date: {tx['date']}")

    return "\n".join(lines)


@tool
def get_company_financials_sec(ticker: str) -> str:
    """
    Get key financial metrics from SEC filings (XBRL data).

    Args:
        ticker: Stock ticker symbol

    Returns:
        Key financial metrics extracted from SEC filings
    """
    client = create_sec_client()
    financials = client.get_key_financials(ticker)

    if not financials:
        return f"No financial data found for {ticker}"

    lines = [f"# {ticker} - SEC Financial Data\n"]

    metric_names = {
        "revenue": "Revenue",
        "net_income": "Net Income",
        "total_assets": "Total Assets",
        "total_liabilities": "Total Liabilities",
        "stockholders_equity": "Stockholders Equity",
        "operating_income": "Operating Income",
        "gross_profit": "Gross Profit",
        "eps_basic": "EPS (Basic)",
        "eps_diluted": "EPS (Diluted)",
        "shares_outstanding": "Shares Outstanding",
    }

    for key, name in metric_names.items():
        if key in financials and financials[key]:
            lines.append(f"\n## {name}")
            for period, value in financials[key]:
                if value > 1_000_000_000:
                    formatted = f"${value / 1_000_000_000:.2f}B"
                elif value > 1_000_000:
                    formatted = f"${value / 1_000_000:.2f}M"
                elif "eps" in key:
                    formatted = f"${value:.2f}"
                elif "shares" in key:
                    formatted = f"{value / 1_000_000:.1f}M"
                else:
                    formatted = f"${value:,.0f}"
                lines.append(f"- {period}: {formatted}")

    return "\n".join(lines)
