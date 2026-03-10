"""Tests for tools/sec_edgar.py – dataclasses, enums, and pure helpers."""

from datetime import datetime
from unittest.mock import MagicMock, patch

from src.tools.sec_edgar import (
    FilingType,
    InsiderTransaction,
    InstitutionalHolding,
    SECEdgarClient,
    SECFiling,
    create_sec_client,
)

# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class TestFilingType:
    def test_10k(self):
        assert FilingType.FORM_10K == "10-K"

    def test_10q(self):
        assert FilingType.FORM_10Q == "10-Q"

    def test_8k(self):
        assert FilingType.FORM_8K == "8-K"

    def test_form4(self):
        assert FilingType.FORM_4 == "4"

    def test_13f(self):
        assert FilingType.FORM_13F == "13F-HR"


# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------


class TestSECFiling:
    def test_create(self):
        f = SECFiling(
            ticker="AAPL",
            cik="0000320193",
            company_name="Apple Inc",
            filing_type="10-K",
            filing_date=datetime(2024, 11, 1),
            accession_number="0000320193-24-000123",
            document_url="https://www.sec.gov/test",
        )
        assert f.ticker == "AAPL"
        assert f.description is None

    def test_with_description(self):
        f = SECFiling(
            ticker="MSFT",
            cik="0000789019",
            company_name="Microsoft",
            filing_type="10-Q",
            filing_date=datetime(2024, 7, 1),
            accession_number="x",
            document_url="http://x.com",
            description="aapl10k.htm",
        )
        assert f.description == "aapl10k.htm"


class TestInsiderTransaction:
    def test_defaults(self):
        t = InsiderTransaction(
            ticker="AAPL",
            insider_name="Tim Cook",
            insider_title="CEO",
            transaction_date=datetime(2024, 6, 15),
            transaction_type="S",
            shares=-50000,
            price=180.0,
            shares_owned_after=100000,
        )
        assert t.is_direct is True
        assert t.filing_date is None

    def test_purchase(self):
        t = InsiderTransaction(
            ticker="AAPL",
            insider_name="John",
            insider_title="CFO",
            transaction_date=datetime(2024, 6, 1),
            transaction_type="P",
            shares=1000,
            price=175.0,
            shares_owned_after=5000,
        )
        assert t.shares > 0


class TestInstitutionalHolding:
    def test_create(self):
        h = InstitutionalHolding(
            institution_name="Vanguard",
            cik="0000102909",
            ticker="AAPL",
            shares=1000000,
            value=180000,
            filing_date=datetime(2024, 2, 14),
            report_date=datetime(2023, 12, 31),
        )
        assert h.change_shares is None
        assert h.change_pct is None


# ---------------------------------------------------------------------------
# SECEdgarClient
# ---------------------------------------------------------------------------


class TestSECEdgarClient:
    def test_init(self):
        c = SECEdgarClient()
        assert "RoboAdvisor" in c.headers["User-Agent"]

    def test_custom_email(self):
        c = SECEdgarClient(user_agent_email="test@test.com")
        assert "test@test.com" in c.headers["User-Agent"]

    def test_rate_limit_interval(self):
        c = SECEdgarClient()
        assert c.min_request_interval == 0.1

    def test_cik_cache_is_shared(self):
        """Class-level cache."""
        assert isinstance(SECEdgarClient._cik_cache, dict)

    @patch.object(SECEdgarClient, "_make_request")
    def test_get_cik_cached(self, mock_req):
        c = SECEdgarClient()
        c._cik_cache["TEST"] = "0000000001"
        result = c.get_cik("TEST")
        assert result == "0000000001"
        mock_req.assert_not_called()
        # Cleanup
        del c._cik_cache["TEST"]

    @patch.object(SECEdgarClient, "_make_request")
    def test_get_cik_not_found(self, mock_req):
        resp = MagicMock()
        resp.json.return_value = {"0": {"ticker": "OTHER", "cik_str": "1234"}}
        mock_req.return_value = resp
        c = SECEdgarClient()
        result = c.get_cik("NOTREAL123")
        assert result is None

    @patch.object(SECEdgarClient, "_make_request")
    def test_get_cik_found(self, mock_req):
        resp = MagicMock()
        resp.json.return_value = {"0": {"ticker": "AAPL", "cik_str": "320193"}}
        mock_req.return_value = resp
        c = SECEdgarClient()
        # Clear cache first
        c._cik_cache.pop("AAPL", None)
        result = c.get_cik("AAPL")
        assert result == "0000320193"
        # Cleanup
        c._cik_cache.pop("AAPL", None)

    def test_extract_financial_metric_empty_facts(self):
        c = SECEdgarClient()
        result = c.extract_financial_metric({}, "Revenues")
        assert result == []

    def test_extract_financial_metric_with_data(self):
        c = SECEdgarClient()
        facts = {
            "facts": {
                "us-gaap": {
                    "Revenues": {
                        "units": {
                            "USD": [
                                {"form": "10-K", "end": "2024-09-30", "val": 100000},
                                {"form": "10-K", "end": "2023-09-30", "val": 90000},
                            ]
                        }
                    }
                }
            }
        }
        result = c.extract_financial_metric(facts, "Revenues", periods=2)
        assert len(result) == 2
        assert result[0] == ("2024-09-30", 100000)

    def test_get_insider_sentiment_no_transactions(self):
        c = SECEdgarClient()
        with patch.object(c, "get_insider_transactions", return_value=[]):
            result = c.get_insider_sentiment("TEST")
        assert result["sentiment"] == "neutral"
        assert result["total_transactions"] == 0

    def test_get_insider_sentiment_bullish(self):
        c = SECEdgarClient()
        buys = [
            InsiderTransaction(
                "TEST", f"Insider{i}", "Dir", datetime(2024, 6, 1), "P", 10000, 100.0, 50000
            )
            for i in range(4)
        ]
        with patch.object(c, "get_insider_transactions", return_value=buys):
            result = c.get_insider_sentiment("TEST")
        assert result["sentiment"] == "bullish"
        assert result["buys"] == 4
        assert result["cluster_buy"] is True

    def test_get_insider_sentiment_bearish(self):
        c = SECEdgarClient()
        sells = [
            InsiderTransaction(
                "TEST", "Insider1", "CEO", datetime(2024, 6, 1), "S", -50000, 150.0, 10000
            ),
        ]
        with patch.object(c, "get_insider_transactions", return_value=sells):
            result = c.get_insider_sentiment("TEST")
        assert result["sentiment"] == "bearish"


# ---------------------------------------------------------------------------
# create_sec_client
# ---------------------------------------------------------------------------


class TestCreateSecClient:
    def test_returns_client(self):
        c = create_sec_client()
        assert isinstance(c, SECEdgarClient)

    def test_custom_email(self):
        c = create_sec_client("my@email.com")
        assert "my@email.com" in c.headers["User-Agent"]
