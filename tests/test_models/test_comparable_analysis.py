"""Tests for src/models/comparable_analysis.py"""

import pytest

from src.models.comparable_analysis import (
    ComparableCompanyAnalysis,
    ComparableResult,
    PeerMetrics,
)


class TestPeerMetrics:
    def test_to_dict(self):
        pm = PeerMetrics(
            ticker="MSFT", name="Microsoft", market_cap=2.8e12, pe_ratio=30.0, pb_ratio=12.0
        )
        d = pm.to_dict()
        assert d["ticker"] == "MSFT"
        assert d["pe_ratio"] == 30.0


class TestComparableResult:
    def test_to_dict(self):
        r = ComparableResult(ticker="AAPL", current_price=175.0)
        d = r.to_dict()
        assert d["ticker"] == "AAPL"
        assert d["fair_value_mid"] == 0.0  # default


class TestComparableCompanyAnalysis:
    def test_init(self):
        a = ComparableCompanyAnalysis("AAPL", ["MSFT", "GOOGL"])
        assert a.ticker == "AAPL"
        assert len(a.peer_tickers) == 2

    def test_init_no_peers(self):
        a = ComparableCompanyAnalysis("AAPL")
        assert a.peer_tickers == []

    # ── calculate_peer_statistics ──

    def test_peer_statistics_basic(self):
        peers = [
            PeerMetrics(
                ticker="MSFT",
                name="Microsoft",
                market_cap=2.8e12,
                pe_ratio=30.0,
                pb_ratio=10.0,
                ps_ratio=12.0,
            ),
            PeerMetrics(
                ticker="GOOGL",
                name="Alphabet",
                market_cap=1.8e12,
                pe_ratio=25.0,
                pb_ratio=6.0,
                ps_ratio=8.0,
            ),
            PeerMetrics(
                ticker="META",
                name="Meta",
                market_cap=1.2e12,
                pe_ratio=20.0,
                pb_ratio=5.0,
                ps_ratio=6.0,
            ),
        ]
        a = ComparableCompanyAnalysis("AAPL")
        means, medians = a.calculate_peer_statistics(peers)
        assert "pe_ratio" in means
        assert means["pe_ratio"] == pytest.approx(25.0, rel=0.01)
        assert medians["pe_ratio"] == 25.0  # median of [20, 25, 30]

    def test_peer_statistics_missing_values(self):
        peers = [
            PeerMetrics(ticker="MSFT", name="Microsoft", market_cap=2.8e12, pe_ratio=30.0),
            PeerMetrics(ticker="GOOGL", name="Alphabet", market_cap=1.8e12, pe_ratio=None),
        ]
        a = ComparableCompanyAnalysis("AAPL")
        means, medians = a.calculate_peer_statistics(peers)
        assert means["pe_ratio"] == 30.0  # Only one valid value

    # ── calculate_implied_values ──

    def test_implied_values_pe(self):
        a = ComparableCompanyAnalysis("AAPL")
        target_info = {"trailingEps": 6.0, "sharesOutstanding": 15e9}
        peer_medians = {"pe_ratio": 25.0, "forward_pe": 22.0}
        implied = a.calculate_implied_values(target_info, peer_medians)
        # Uses forward_pe first: 6.0 * 22.0 = 132
        assert "pe_value" in implied
        assert implied["pe_value"] == pytest.approx(6.0 * 22.0, rel=0.01)

    def test_implied_values_pb(self):
        a = ComparableCompanyAnalysis("AAPL")
        target_info = {"bookValue": 4.0, "sharesOutstanding": 15e9}
        peer_medians = {"pb_ratio": 10.0}
        implied = a.calculate_implied_values(target_info, peer_medians)
        assert "pb_value" in implied
        assert implied["pb_value"] == pytest.approx(40.0)

    def test_implied_values_ev_ebitda(self):
        a = ComparableCompanyAnalysis("AAPL")
        target_info = {
            "ebitda": 120e9,
            "totalDebt": 110e9,
            "totalCash": 60e9,
            "sharesOutstanding": 15e9,
        }
        peer_medians = {"ev_ebitda": 20.0}
        implied = a.calculate_implied_values(target_info, peer_medians)
        assert "ev_ebitda_value" in implied
        implied_ev = 120e9 * 20.0
        equity = implied_ev - 110e9 + 60e9
        expected = equity / 15e9
        assert implied["ev_ebitda_value"] == pytest.approx(expected, rel=0.01)

    def test_implied_values_no_shares(self):
        a = ComparableCompanyAnalysis("AAPL")
        target_info = {"trailingEps": 6.0, "sharesOutstanding": 0}
        peer_medians = {"pe_ratio": 25.0}
        implied = a.calculate_implied_values(target_info, peer_medians)
        assert implied == {}

    # ── calculate_premium_discount ──

    def test_premium_discount(self):
        a = ComparableCompanyAnalysis("AAPL")
        target = {"pe_ratio": 28.0, "pb_ratio": 45.0}
        peer_medians = {"pe_ratio": 25.0, "pb_ratio": 10.0}
        pd_dict = a.calculate_premium_discount(target, peer_medians)
        assert "pe_ratio" in pd_dict
        assert pd_dict["pe_ratio"] == pytest.approx((28 - 25) / 25)
        assert pd_dict["pb_ratio"] == pytest.approx((45 - 10) / 10)

    # ── _calculate_confidence ──

    def test_confidence_good(self):
        a = ComparableCompanyAnalysis("AAPL")
        peers = [PeerMetrics(ticker=f"T{i}", name=f"T{i}", market_cap=1e12) for i in range(5)]
        implied = {"pe_value": 180.0, "pb_value": 175.0, "ev_ebitda_value": 185.0}
        conf = a._calculate_confidence(peers, implied, [], [])
        assert conf > 60

    def test_confidence_few_peers(self):
        a = ComparableCompanyAnalysis("AAPL")
        peers = [PeerMetrics(ticker="T1", name="T1", market_cap=1e12)]
        implied = {"pe_value": 180.0}
        conf = a._calculate_confidence(peers, implied, [], [])
        assert conf < 80

    # ── error result ──

    def test_create_error_result(self):
        a = ComparableCompanyAnalysis("AAPL")
        r = a._create_error_result(["test error"], 175.0)
        assert r.confidence == 0
        assert r.errors == ["test error"]
