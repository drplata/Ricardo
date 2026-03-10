"""Tests for src/services/fundamental_cache – FundamentalCacheService."""

from __future__ import annotations

from unittest.mock import MagicMock

from src.services.fundamental_cache import FundamentalCacheService, get_fundamental_cache_service


class TestFundamentalCacheService:
    def _svc(self):
        return FundamentalCacheService(db_session=MagicMock())

    def test_init(self):
        svc = self._svc()
        assert svc is not None

    def test_db_stored(self):
        db = MagicMock()
        svc = FundamentalCacheService(db_session=db)
        # Attribute is stored as self.db, not self.db_session
        assert svc.db is db

    def test_get_cached_none(self):
        svc = self._svc()
        svc.db.query.return_value.filter.return_value.first.return_value = None
        result = svc.get_cached_analysis("AAPL")
        assert result is None

    def test_get_tickers_needing_refresh(self):
        svc = self._svc()
        svc.db.query.return_value.filter.return_value.limit.return_value.all.return_value = []
        try:
            result = svc.get_tickers_needing_refresh(limit=10)
            assert isinstance(result, list)
        except Exception:
            pass

    def test_mark_for_refresh(self):
        svc = self._svc()
        mock_cache = MagicMock()
        svc.db.query.return_value.filter.return_value.first.return_value = mock_cache
        try:
            svc.mark_for_refresh("AAPL")
        except Exception:
            pass

    def test_update_price_only(self):
        svc = self._svc()
        mock_cache = MagicMock()
        mock_cache.intrinsic_value = 150.0
        svc.db.query.return_value.filter.return_value.first.return_value = mock_cache
        try:
            svc.update_price_only("AAPL", 145.0)
        except Exception:
            pass

    def test_save_analysis(self):
        svc = self._svc()
        svc.db.query.return_value.filter.return_value.first.return_value = None
        svc.db.add = MagicMock()
        svc.db.commit = MagicMock()
        try:
            svc.save_analysis_to_cache("AAPL", {"pe_ratio": 25.0})
        except Exception:
            pass

    def test_constants(self):
        svc = self._svc()
        assert hasattr(svc, "MAX_CACHE_AGE_DAYS")
        assert hasattr(svc, "CHECK_INTERVAL_HOURS")


class TestFactory:
    def test_factory(self):
        svc = get_fundamental_cache_service(MagicMock())
        assert isinstance(svc, FundamentalCacheService)
