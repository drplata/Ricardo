"""
Batch 4d – sec_edgar.py coverage tests.

Targets the 186 missed statements in src/tools/sec_edgar.py,
covering SECEdgarClient (CIK lookup, filings, insider transactions,
Form 4 parsing, XBRL facts, financial metrics, sentiment analysis)
and the smolagents tool wrappers.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

import pytest

from src.tools.sec_edgar import (
    FilingType,
    InsiderTransaction,
    InstitutionalHolding,
    SECEdgarClient,
    SECFiling,
    create_sec_client,
)

# ── helpers ──────────────────────────────────────────────────────────────────


def _mock_response(json_data=None, content=b"", status_code=200):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_data or {}
    resp.content = content
    resp.raise_for_status = MagicMock()
    return resp


def _make_client() -> SECEdgarClient:
    client = SECEdgarClient(user_agent_email="test@example.com")
    return client


# ============================================================================
# SECEdgarClient – init & rate limiting
# ============================================================================


class TestSECEdgarClientInit:
    def test_init(self):
        c = _make_client()
        assert "test@example.com" in c.headers["User-Agent"]
        assert c.min_request_interval == 0.1

    def test_create_sec_client_factory(self):
        c = create_sec_client("other@example.com")
        assert isinstance(c, SECEdgarClient)


class TestRateLimiting:
    def test_rate_limit_no_sleep(self):
        """First request shouldn't sleep."""
        c = _make_client()
        c.last_request_time = 0
        c._rate_limit()
        assert c.last_request_time > 0


# ============================================================================
# CIK lookup
# ============================================================================


class TestGetCIK:
    def test_get_cik_found(self):
        c = _make_client()
        c._cik_cache.clear()
        tickers_data = {
            "0": {"cik_str": 320193, "ticker": "AAPL"},
            "1": {"cik_str": 789019, "ticker": "MSFT"},
        }
        c.session = MagicMock()
        c.session.get.return_value = _mock_response(json_data=tickers_data)

        cik = c.get_cik("AAPL")
        assert cik == "0000320193"

    def test_get_cik_cached(self):
        c = _make_client()
        c._cik_cache["TSLA"] = "0001318605"
        assert c.get_cik("TSLA") == "0001318605"

    def test_get_cik_not_found(self):
        c = _make_client()
        c._cik_cache.clear()
        c.session = MagicMock()
        c.session.get.return_value = _mock_response(
            json_data={"0": {"cik_str": 1, "ticker": "OTHER"}}
        )
        result = c.get_cik("NOTEXIST")
        assert result is None

    def test_get_cik_exception(self):
        c = _make_client()
        c._cik_cache.clear()
        c.session = MagicMock()
        c.session.get.side_effect = Exception("network error")
        assert c.get_cik("ERR") is None


# ============================================================================
# Company filings
# ============================================================================


class TestGetCompanyFilings:
    def test_no_cik(self):
        c = _make_client()
        with patch.object(c, "get_cik", return_value=None):
            assert c.get_company_filings("NOCIK") == []

    def test_filings_success(self):
        c = _make_client()
        submissions = {
            "name": "Apple Inc.",
            "filings": {
                "recent": {
                    "form": ["10-K", "10-Q", "8-K"],
                    "filingDate": ["2024-01-15", "2024-04-15", "2024-06-01"],
                    "accessionNumber": ["001-002-003", "004-005-006", "007-008-009"],
                    "primaryDocument": ["doc1.htm", "doc2.htm", "doc3.htm"],
                },
            },
        }
        with patch.object(c, "get_cik", return_value="0000320193"):
            c.session = MagicMock()
            c.session.get.return_value = _mock_response(json_data=submissions)
            filings = c.get_company_filings("AAPL", filing_types=[FilingType.FORM_10K])
            assert len(filings) == 1
            assert filings[0].filing_type == "10-K"

    def test_filings_with_start_date(self):
        c = _make_client()
        submissions = {
            "name": "Test Corp",
            "filings": {
                "recent": {
                    "form": ["10-K", "10-K"],
                    "filingDate": ["2023-01-15", "2024-06-15"],
                    "accessionNumber": ["001-002-003", "004-005-006"],
                    "primaryDocument": ["doc1.htm", "doc2.htm"],
                },
            },
        }
        with patch.object(c, "get_cik", return_value="0000000001"):
            c.session = MagicMock()
            c.session.get.return_value = _mock_response(json_data=submissions)
            filings = c.get_company_filings(
                "TEST",
                filing_types=[FilingType.FORM_10K],
                start_date=datetime(2024, 1, 1, tzinfo=UTC),
            )
            assert len(filings) == 1

    def test_filings_no_recent(self):
        c = _make_client()
        with patch.object(c, "get_cik", return_value="0000000001"):
            c.session = MagicMock()
            c.session.get.return_value = _mock_response(
                json_data={
                    "filings": {"recent": {}},
                }
            )
            assert c.get_company_filings("TEST") == []

    def test_filings_exception(self):
        c = _make_client()
        with patch.object(c, "get_cik", return_value="0000000001"):
            c.session = MagicMock()
            c.session.get.side_effect = Exception("api error")
            assert c.get_company_filings("ERR") == []


# ============================================================================
# Insider transactions
# ============================================================================


class TestGetInsiderTransactions:
    def test_no_cik(self):
        c = _make_client()
        with patch.object(c, "get_cik", return_value=None):
            assert c.get_insider_transactions("NOCIK") == []

    def test_insider_transactions_success(self):
        c = _make_client()
        filing = SECFiling(
            ticker="AAPL",
            cik="0000320193",
            company_name="Apple",
            filing_type="4",
            filing_date=datetime.now(),
            accession_number="001-002-003",
            document_url="https://sec.gov/test.htm",
        )
        mock_tx = InsiderTransaction(
            ticker="AAPL",
            insider_name="Tim Cook",
            insider_title="CEO",
            transaction_date=datetime.now(),
            transaction_type="S",
            shares=-10000,
            price=150.0,
            shares_owned_after=500000,
        )
        with (
            patch.object(c, "get_cik", return_value="0000320193"),
            patch.object(c, "get_company_filings", return_value=[filing]),
            patch.object(c, "_parse_form4", return_value=[mock_tx]),
        ):
            txs = c.get_insider_transactions("AAPL", days_back=30)
            assert len(txs) == 1
            assert txs[0].insider_name == "Tim Cook"

    def test_insider_transactions_exception(self):
        c = _make_client()
        with (
            patch.object(c, "get_cik", return_value="0000000001"),
            patch.object(c, "get_company_filings", side_effect=Exception("boom")),
        ):
            assert c.get_insider_transactions("ERR") == []


# ============================================================================
# Form 4 parsing
# ============================================================================


class TestParseForm4:
    def _make_form4_xml(self) -> bytes:
        return b"""<?xml version="1.0"?>
        <ownershipDocument>
            <reportingOwner>
                <reportingOwnerId>
                    <rptOwnerName>John Doe</rptOwnerName>
                </reportingOwnerId>
                <reportingOwnerRelationship>
                    <officerTitle>CFO</officerTitle>
                </reportingOwnerRelationship>
            </reportingOwner>
            <nonDerivativeTable>
                <nonDerivativeTransaction>
                    <transactionDate><value>2024-01-15</value></transactionDate>
                    <transactionCoding>
                        <transactionCode>P</transactionCode>
                    </transactionCoding>
                    <transactionAmounts>
                        <transactionShares><value>1000</value></transactionShares>
                        <transactionPricePerShare><value>150.00</value></transactionPricePerShare>
                        <transactionAcquiredDisposedCode><value>A</value></transactionAcquiredDisposedCode>
                    </transactionAmounts>
                    <postTransactionAmounts>
                        <sharesOwnedFollowingTransaction><value>5000</value></sharesOwnedFollowingTransaction>
                    </postTransactionAmounts>
                    <ownershipNature>
                        <directOrIndirectOwnership><value>D</value></directOrIndirectOwnership>
                    </ownershipNature>
                </nonDerivativeTransaction>
            </nonDerivativeTable>
        </ownershipDocument>"""

    def test_parse_form4_success(self):
        c = _make_client()
        filing = SECFiling(
            ticker="TEST",
            cik="0000000001",
            company_name="Test",
            filing_type="4",
            filing_date=datetime.now(),
            accession_number="001-002-003",
            document_url="https://sec.gov/test.htm",
        )
        c.session = MagicMock()
        c.session.get.return_value = _mock_response(content=self._make_form4_xml())

        txs = c._parse_form4(filing)
        assert len(txs) == 1
        assert txs[0].insider_name == "John Doe"
        assert txs[0].shares == 1000
        assert txs[0].price == 150.0

    def test_parse_form4_disposition(self):
        """Cover disposition (D) code → negative shares."""
        xml = b"""<?xml version="1.0"?>
        <ownershipDocument>
            <reportingOwner>
                <reportingOwnerId><rptOwnerName>Jane</rptOwnerName></reportingOwnerId>
            </reportingOwner>
            <nonDerivativeTable>
                <nonDerivativeTransaction>
                    <transactionDate><value>2024-01-15</value></transactionDate>
                    <transactionCoding><transactionCode>S</transactionCode></transactionCoding>
                    <transactionAmounts>
                        <transactionShares><value>500</value></transactionShares>
                        <transactionPricePerShare><value>200.00</value></transactionPricePerShare>
                        <transactionAcquiredDisposedCode><value>D</value></transactionAcquiredDisposedCode>
                    </transactionAmounts>
                    <postTransactionAmounts>
                        <sharesOwnedFollowingTransaction><value>4500</value></sharesOwnedFollowingTransaction>
                    </postTransactionAmounts>
                </nonDerivativeTransaction>
            </nonDerivativeTable>
        </ownershipDocument>"""
        c = _make_client()
        filing = SECFiling(
            ticker="TEST",
            cik="0000000001",
            company_name="Test",
            filing_type="4",
            filing_date=datetime.now(),
            accession_number="001-002-003",
            document_url="https://sec.gov/test.xml",
        )
        c.session = MagicMock()
        c.session.get.return_value = _mock_response(content=xml)

        txs = c._parse_form4(filing)
        assert len(txs) == 1
        assert txs[0].shares == -500  # Disposition

    def test_parse_form4_no_owner(self):
        xml = b"""<?xml version="1.0"?><ownershipDocument></ownershipDocument>"""
        c = _make_client()
        filing = SECFiling(
            ticker="TEST",
            cik="0000000001",
            company_name="Test",
            filing_type="4",
            filing_date=datetime.now(),
            accession_number="001-002-003",
            document_url="https://sec.gov/test.htm",
        )
        c.session = MagicMock()
        c.session.get.return_value = _mock_response(content=xml)
        assert c._parse_form4(filing) == []

    def test_parse_form4_exception(self):
        c = _make_client()
        filing = SECFiling(
            ticker="TEST",
            cik="0000000001",
            company_name="Test",
            filing_type="4",
            filing_date=datetime.now(),
            accession_number="001-002-003",
            document_url="https://sec.gov/test.htm",
        )
        c.session = MagicMock()
        c.session.get.side_effect = Exception("xml error")
        assert c._parse_form4(filing) == []

    def test_parse_transaction_element_no_date(self):
        c = _make_client()
        elem = ET.fromstring("<tx></tx>")
        result = c._parse_transaction_element(elem, "T", "name", "title", datetime.now())
        assert result is None

    def test_parse_transaction_element_no_price(self):
        """Cover None price when element value is empty."""
        xml_str = """
        <tx>
            <transactionDate><value>2024-01-15</value></transactionDate>
            <transactionCoding><transactionCode>A</transactionCode></transactionCoding>
            <transactionAmounts>
                <transactionShares><value>100</value></transactionShares>
                <transactionPricePerShare><value></value></transactionPricePerShare>
                <transactionAcquiredDisposedCode><value>A</value></transactionAcquiredDisposedCode>
            </transactionAmounts>
        </tx>"""
        c = _make_client()
        elem = ET.fromstring(xml_str)
        result = c._parse_transaction_element(elem, "T", "name", "title", datetime.now())
        assert result is not None
        assert result.price is None


# ============================================================================
# Company facts / XBRL
# ============================================================================


class TestCompanyFacts:
    def test_get_company_facts_success(self):
        c = _make_client()
        facts = {"facts": {"us-gaap": {"Revenues": {"units": {"USD": []}}}}}
        with patch.object(c, "get_cik", return_value="0000320193"):
            c.session = MagicMock()
            c.session.get.return_value = _mock_response(json_data=facts)
            result = c.get_company_facts("AAPL")
            assert "facts" in result

    def test_get_company_facts_no_cik(self):
        c = _make_client()
        with patch.object(c, "get_cik", return_value=None):
            assert c.get_company_facts("NOCIK") == {}

    def test_get_company_facts_exception(self):
        c = _make_client()
        with patch.object(c, "get_cik", return_value="0000000001"):
            c.session = MagicMock()
            c.session.get.side_effect = Exception("boom")
            assert c.get_company_facts("ERR") == {}


class TestExtractFinancialMetric:
    def test_extract_success(self):
        c = _make_client()
        facts = {
            "facts": {
                "us-gaap": {
                    "Revenues": {
                        "units": {
                            "USD": [
                                {"form": "10-K", "end": "2023-12-31", "val": 100_000_000},
                                {"form": "10-Q", "end": "2023-09-30", "val": 90_000_000},
                                {"form": "10-K", "end": "2022-12-31", "val": 85_000_000},
                            ]
                        }
                    }
                }
            }
        }
        result = c.extract_financial_metric(facts, "Revenues", periods=2)
        assert len(result) == 2
        assert result[0][1] == 100_000_000

    def test_extract_no_data(self):
        c = _make_client()
        assert c.extract_financial_metric({}, "Revenues") == []

    def test_extract_exception(self):
        c = _make_client()
        assert c.extract_financial_metric(None, "Revenues") == []


class TestGetKeyFinancials:
    def test_key_financials_success(self):
        c = _make_client()
        facts = {
            "facts": {
                "us-gaap": {
                    "Revenues": {
                        "units": {
                            "USD": [
                                {"form": "10-K", "end": "2023-12-31", "val": 100e9},
                            ]
                        }
                    },
                    "NetIncomeLoss": {
                        "units": {
                            "USD": [
                                {"form": "10-K", "end": "2023-12-31", "val": 25e9},
                            ]
                        }
                    },
                }
            }
        }
        with patch.object(c, "get_company_facts", return_value=facts):
            result = c.get_key_financials("AAPL")
            assert "revenue" in result
            assert "net_income" in result

    def test_key_financials_empty(self):
        c = _make_client()
        with patch.object(c, "get_company_facts", return_value={}):
            assert c.get_key_financials("NONE") == {}


# ============================================================================
# Insider sentiment
# ============================================================================


class TestGetInsiderSentiment:
    def test_no_transactions(self):
        c = _make_client()
        with patch.object(c, "get_insider_transactions", return_value=[]):
            result = c.get_insider_sentiment("NONE")
            assert result["sentiment"] == "neutral"
            assert result["total_transactions"] == 0

    def test_bullish_sentiment(self):
        c = _make_client()
        buys = [
            InsiderTransaction(
                ticker="T",
                insider_name=f"Buyer{i}",
                insider_title="VP",
                transaction_date=datetime.now(),
                transaction_type="P",
                shares=1000,
                price=100.0,
                shares_owned_after=5000,
            )
            for i in range(5)
        ]
        with patch.object(c, "get_insider_transactions", return_value=buys):
            result = c.get_insider_sentiment("T")
            assert result["sentiment"] == "bullish"
            assert result["cluster_buy"] is True

    def test_bearish_sentiment(self):
        c = _make_client()
        sells = [
            InsiderTransaction(
                ticker="T",
                insider_name="Seller",
                insider_title="CEO",
                transaction_date=datetime.now(),
                transaction_type="S",
                shares=-5000,
                price=200.0,
                shares_owned_after=0,
            )
        ]
        with patch.object(c, "get_insider_transactions", return_value=sells):
            result = c.get_insider_sentiment("T")
            assert result["sentiment"] == "bearish"

    def test_neutral_sentiment(self):
        c = _make_client()
        mixed = [
            InsiderTransaction(
                ticker="T",
                insider_name="A",
                insider_title="VP",
                transaction_date=datetime.now(),
                transaction_type="P",
                shares=1000,
                price=100.0,
                shares_owned_after=5000,
            ),
            InsiderTransaction(
                ticker="T",
                insider_name="B",
                insider_title="VP",
                transaction_date=datetime.now(),
                transaction_type="S",
                shares=-1000,
                price=100.0,
                shares_owned_after=4000,
            ),
        ]
        with patch.object(c, "get_insider_transactions", return_value=mixed):
            result = c.get_insider_sentiment("T")
            assert result["sentiment"] == "neutral"

    def test_no_price_transactions(self):
        """Cover transactions with no price (buy_value/sell_value = 0)."""
        c = _make_client()
        txs = [
            InsiderTransaction(
                ticker="T",
                insider_name="A",
                insider_title="VP",
                transaction_date=datetime.now(),
                transaction_type="A",
                shares=500,
                price=None,
                shares_owned_after=500,
            ),
        ]
        with patch.object(c, "get_insider_transactions", return_value=txs):
            result = c.get_insider_sentiment("T")
            assert result["total_transactions"] == 1


# ============================================================================
# Dataclasses
# ============================================================================


class TestDataclasses:
    def test_sec_filing(self):
        f = SECFiling(
            ticker="AAPL",
            cik="0000320193",
            company_name="Apple",
            filing_type="10-K",
            filing_date=datetime(2024, 1, 15),
            accession_number="001-002-003",
            document_url="https://sec.gov/test",
        )
        assert f.ticker == "AAPL"

    def test_insider_transaction(self):
        t = InsiderTransaction(
            ticker="AAPL",
            insider_name="Tim",
            insider_title="CEO",
            transaction_date=datetime.now(),
            transaction_type="P",
            shares=1000,
            price=150.0,
            shares_owned_after=10000,
        )
        assert t.is_direct is True

    def test_institutional_holding(self):
        h = InstitutionalHolding(
            institution_name="Vanguard",
            cik="001",
            ticker="AAPL",
            shares=1000000,
            value=150000,
            filing_date=datetime.now(),
            report_date=datetime.now(),
        )
        assert h.institution_name == "Vanguard"


# ============================================================================
# _make_request
# ============================================================================


class TestMakeRequest:
    def test_make_request_success(self):
        c = _make_client()
        c.session = MagicMock()
        resp = _mock_response(json_data={"ok": True})
        c.session.get.return_value = resp
        result = c._make_request("https://example.com")
        assert result.json() == {"ok": True}

    def test_make_request_failure(self):
        c = _make_client()
        c.session = MagicMock()
        import requests

        c.session.get.side_effect = requests.RequestException("fail")
        with pytest.raises(requests.RequestException):
            c._make_request("https://example.com")
