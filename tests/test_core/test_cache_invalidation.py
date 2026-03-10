"""Tests for src/core/cache_invalidation.py — cache key management.

All Redis calls are mocked so no live Redis is needed.
"""

from unittest.mock import MagicMock, patch

import pytest

from src.core.cache_invalidation import (
    CACHE_KEY_SEPARATOR,
    invalidate_for,
    invalidate_for_portfolio,
    invalidate_for_ticker,
    invalidate_for_user,
    invalidate_key,
    invalidate_namespace,
    make_cache_key,
)

# ============================================================================
# make_cache_key()
# ============================================================================


class TestMakeCacheKey:
    def test_basic_key(self):
        assert make_cache_key("quote", "AAPL") == "quote:AAPL"

    def test_with_suffix(self):
        assert make_cache_key("quote", "AAPL", "latest") == "quote:AAPL:latest"

    def test_empty_suffix_omitted(self):
        assert make_cache_key("portfolio", "42", "") == "portfolio:42"

    def test_numeric_identifier(self):
        assert make_cache_key("user", "7", "settings") == "user:7:settings"

    @pytest.mark.parametrize(
        "ns,ident,suffix,expected",
        [
            ("quote", "AAPL", "latest", "quote:AAPL:latest"),
            ("portfolio", "42", "positions", "portfolio:42:positions"),
            ("analysis", "MSFT", "fundamental", "analysis:MSFT:fundamental"),
            ("user", "7", "settings", "user:7:settings"),
            ("cache", "test", "", "cache:test"),
        ],
    )
    def test_various_keys(self, ns, ident, suffix, expected):
        assert make_cache_key(ns, ident, suffix) == expected

    def test_separator_constant(self):
        assert CACHE_KEY_SEPARATOR == ":"


# ============================================================================
# invalidate_key()
# ============================================================================


class TestInvalidateKey:
    @patch("src.core.cache_invalidation.get_redis")
    def test_deletes_key(self, mock_get_redis):
        mock_client = MagicMock()
        mock_client.delete.return_value = 1
        mock_get_redis.return_value = mock_client

        result = invalidate_key("quote:AAPL:latest")
        assert result == 1
        mock_client.delete.assert_called_once_with("quote:AAPL:latest")

    @patch("src.core.cache_invalidation.get_redis")
    def test_key_not_found(self, mock_get_redis):
        mock_client = MagicMock()
        mock_client.delete.return_value = 0
        mock_get_redis.return_value = mock_client

        result = invalidate_key("nonexistent")
        assert result == 0

    @patch("src.core.cache_invalidation.get_redis")
    def test_redis_unavailable(self, mock_get_redis):
        mock_get_redis.return_value = None
        assert invalidate_key("any:key") == 0

    @patch("src.core.cache_invalidation.get_redis")
    def test_redis_exception(self, mock_get_redis):
        mock_client = MagicMock()
        mock_client.delete.side_effect = ConnectionError("redis down")
        mock_get_redis.return_value = mock_client

        assert invalidate_key("any:key") == 0


# ============================================================================
# invalidate_for()
# ============================================================================


class TestInvalidateFor:
    @patch("src.core.cache_invalidation._delete_by_pattern")
    def test_builds_correct_pattern(self, mock_delete):
        mock_delete.return_value = 3
        result = invalidate_for("quote", "AAPL")
        mock_delete.assert_called_once_with("quote:AAPL:*")
        assert result == 3


# ============================================================================
# invalidate_namespace()
# ============================================================================


class TestInvalidateNamespace:
    @patch("src.core.cache_invalidation._delete_by_pattern")
    def test_builds_correct_pattern(self, mock_delete):
        mock_delete.return_value = 10
        result = invalidate_namespace("quote")
        mock_delete.assert_called_once_with("quote:*")
        assert result == 10


# ============================================================================
# Convenience functions
# ============================================================================


class TestInvalidateForPortfolio:
    @patch("src.core.cache_invalidation.invalidate_for")
    def test_calls_invalidate_for(self, mock_inv):
        mock_inv.return_value = 5
        result = invalidate_for_portfolio(42)
        mock_inv.assert_called_once_with("portfolio", "42")
        assert result == 5

    @pytest.mark.parametrize("pid", [1, 42, 100, 999])
    @patch("src.core.cache_invalidation.invalidate_for")
    def test_various_portfolio_ids(self, mock_inv, pid):
        mock_inv.return_value = 0
        invalidate_for_portfolio(pid)
        mock_inv.assert_called_once_with("portfolio", str(pid))


class TestInvalidateForTicker:
    @patch("src.core.cache_invalidation.invalidate_for")
    def test_clears_all_namespaces(self, mock_inv):
        mock_inv.return_value = 2
        result = invalidate_for_ticker("AAPL")
        expected_namespaces = ["quote", "analysis", "fundamentals", "valuation", "technical"]
        assert mock_inv.call_count == len(expected_namespaces)
        assert result == 2 * len(expected_namespaces)

    @patch("src.core.cache_invalidation.invalidate_for")
    def test_normalizes_to_uppercase(self, mock_inv):
        mock_inv.return_value = 0
        invalidate_for_ticker("aapl")
        calls = [c[0] for c in mock_inv.call_args_list]
        for ns, ticker in calls:
            assert ticker == "AAPL"

    @pytest.mark.parametrize("ticker", ["AAPL", "MSFT", "GOOGL", "BRK.B"])
    @patch("src.core.cache_invalidation.invalidate_for")
    def test_various_tickers(self, mock_inv, ticker):
        mock_inv.return_value = 1
        invalidate_for_ticker(ticker)
        assert mock_inv.call_count == 5


class TestInvalidateForUser:
    @patch("src.core.cache_invalidation.invalidate_for")
    def test_calls_invalidate_for(self, mock_inv):
        mock_inv.return_value = 3
        result = invalidate_for_user(7)
        mock_inv.assert_called_once_with("user", "7")
        assert result == 3


# ============================================================================
# _delete_by_pattern() via integration with invalidate_for
# ============================================================================


class TestDeleteByPattern:
    @patch("src.core.cache_invalidation.get_redis")
    def test_scans_and_deletes(self, mock_get_redis):
        mock_client = MagicMock()
        mock_client.scan_iter.return_value = iter(["k1", "k2", "k3"])
        mock_client.delete.return_value = 3
        mock_get_redis.return_value = mock_client

        result = invalidate_for("quote", "AAPL")
        assert result == 3

    @patch("src.core.cache_invalidation.get_redis")
    def test_no_matching_keys(self, mock_get_redis):
        mock_client = MagicMock()
        mock_client.scan_iter.return_value = iter([])
        mock_get_redis.return_value = mock_client

        result = invalidate_for("quote", "NONE")
        assert result == 0

    @patch("src.core.cache_invalidation.get_redis")
    def test_redis_unavailable_returns_zero(self, mock_get_redis):
        mock_get_redis.return_value = None
        assert invalidate_for("quote", "AAPL") == 0

    @patch("src.core.cache_invalidation.get_redis")
    def test_redis_exception_returns_zero(self, mock_get_redis):
        mock_client = MagicMock()
        mock_client.scan_iter.side_effect = ConnectionError("redis down")
        mock_get_redis.return_value = mock_client

        assert invalidate_namespace("quote") == 0

    @patch("src.core.cache_invalidation.get_redis")
    def test_batched_deletion(self, mock_get_redis):
        """Keys are deleted in batches of 100."""
        mock_client = MagicMock()
        # Return 150 keys to trigger batching
        keys = [f"key_{i}" for i in range(150)]
        mock_client.scan_iter.return_value = iter(keys)
        mock_client.delete.return_value = 100
        mock_get_redis.return_value = mock_client

        invalidate_namespace("test")
        # Should have called delete twice (100 + 50)
        assert mock_client.delete.call_count == 2
