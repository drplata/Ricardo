"""Tests for src/api/routes/i18n.py — pure helpers, schemas, constants.

Covers: _flatten, _unflatten, _load_static_json, _get_db_translations,
_get_cached_or_fresh, _invalidate_cache, _require_admin, SUPPORTED_LOCALES,
LocaleInfo, TranslationUpdate, CoverageReport schemas.
"""

from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from src.api.routes.i18n import (
    SUPPORTED_LOCALES,
    _flatten,
    _get_cached_or_fresh,
    _get_db_translations,
    _invalidate_cache,
    _load_static_json,
    _require_admin,
    _unflatten,
)
from src.api.schemas.misc_schemas import CoverageReport, LocaleInfo, TranslationUpdate

# ============================================================================
# SUPPORTED_LOCALES
# ============================================================================


class TestSupportedLocales:
    def test_contains_en(self):
        assert "en" in SUPPORTED_LOCALES

    def test_contains_es(self):
        assert "es" in SUPPORTED_LOCALES

    def test_contains_fr(self):
        assert "fr" in SUPPORTED_LOCALES

    def test_contains_de(self):
        assert "de" in SUPPORTED_LOCALES

    def test_contains_pt(self):
        assert "pt" in SUPPORTED_LOCALES

    def test_is_tuple(self):
        assert isinstance(SUPPORTED_LOCALES, tuple)

    def test_length(self):
        assert len(SUPPORTED_LOCALES) == 5


# ============================================================================
# _flatten
# ============================================================================


class TestFlatten:
    def test_flat_dict_unchanged(self):
        assert _flatten({"a": "1", "b": "2"}) == {"a": "1", "b": "2"}

    def test_nested_dict(self):
        result = _flatten({"a": {"b": "val"}})
        assert result == {"a.b": "val"}

    def test_deeply_nested(self):
        result = _flatten({"a": {"b": {"c": "deep"}}})
        assert result == {"a.b.c": "deep"}

    def test_mixed_nesting(self):
        result = _flatten({"top": "1", "nested": {"child": "2"}})
        assert result == {"top": "1", "nested.child": "2"}

    def test_empty_dict(self):
        assert _flatten({}) == {}

    def test_non_string_values_converted(self):
        result = _flatten({"num": 42, "bool": True})
        assert result == {"num": "42", "bool": "True"}

    def test_multiple_siblings(self):
        result = _flatten({"parent": {"a": "1", "b": "2"}})
        assert result == {"parent.a": "1", "parent.b": "2"}


# ============================================================================
# _unflatten
# ============================================================================


class TestUnflatten:
    def test_simple_keys(self):
        result = _unflatten({"a": "1", "b": "2"})
        assert result == {"a": "1", "b": "2"}

    def test_dot_notation_keys(self):
        result = _unflatten({"a.b": "val"})
        assert result == {"a": {"b": "val"}}

    def test_deeply_nested(self):
        result = _unflatten({"a.b.c": "deep"})
        assert result == {"a": {"b": {"c": "deep"}}}

    def test_sibling_keys(self):
        result = _unflatten({"a.b": "1", "a.c": "2"})
        assert result == {"a": {"b": "1", "c": "2"}}

    def test_empty_dict(self):
        assert _unflatten({}) == {}

    def test_roundtrip_flatten_unflatten(self):
        original = {"nav": {"home": "Home", "about": "About"}, "title": "App"}
        flat = _flatten(original)
        restored = _unflatten(flat)
        assert restored == {"nav": {"home": "Home", "about": "About"}, "title": "App"}


# ============================================================================
# _load_static_json
# ============================================================================


class TestLoadStaticJson:
    @patch("src.api.routes.i18n._I18N_DIR")
    def test_returns_empty_for_missing_file(self, mock_dir):
        mock_path = MagicMock()
        mock_path.exists.return_value = False
        mock_dir.__truediv__ = MagicMock(return_value=mock_path)
        result = _load_static_json("xx")
        assert result == {}

    @patch("src.api.routes.i18n._I18N_DIR")
    def test_returns_empty_on_json_error(self, mock_dir):
        import tempfile
        from pathlib import Path

        # Create a temp file with invalid JSON
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            f.write("not valid json!!!")
            f.flush()
            mock_dir.__truediv__ = MagicMock(return_value=Path(f.name))
            result = _load_static_json("bad")
            assert result == {}


# ============================================================================
# _get_db_translations
# ============================================================================


class TestGetDbTranslations:
    def test_returns_dict_from_db_rows(self):
        db = MagicMock()
        row1 = MagicMock()
        row1.key = "nav.home"
        row1.value = "Inicio"
        row2 = MagicMock()
        row2.key = "nav.about"
        row2.value = "Acerca"
        db.query.return_value.filter.return_value.all.return_value = [row1, row2]

        result = _get_db_translations(db, "es")
        assert result == {"nav.home": "Inicio", "nav.about": "Acerca"}

    def test_returns_empty_when_no_rows(self):
        db = MagicMock()
        db.query.return_value.filter.return_value.all.return_value = []
        result = _get_db_translations(db, "fr")
        assert result == {}


# ============================================================================
# _get_cached_or_fresh
# ============================================================================


class TestGetCachedOrFresh:
    @patch("src.api.routes.i18n._get_db_translations", return_value={"key": "db_val"})
    @patch(
        "src.api.routes.i18n._load_static_json", return_value={"key": "static_val", "other": "x"}
    )
    def test_db_overrides_static(self, mock_static, mock_db):
        # Patch Redis to be unavailable
        with patch("src.core.redis_pool.get_redis", side_effect=ImportError):
            db = MagicMock()
            result = _get_cached_or_fresh(db, "es")
            assert result["key"] == "db_val"
            assert result["other"] == "x"

    @patch("src.api.routes.i18n._get_db_translations", return_value={})
    @patch("src.api.routes.i18n._load_static_json", return_value={"a": "1"})
    def test_returns_static_when_no_db(self, mock_static, mock_db):
        with patch("src.core.redis_pool.get_redis", side_effect=ImportError):
            db = MagicMock()
            result = _get_cached_or_fresh(db, "en")
            assert result == {"a": "1"}


# ============================================================================
# _invalidate_cache
# ============================================================================


class TestInvalidateCache:
    @patch("src.core.redis_pool.get_redis")
    def test_deletes_cache_key(self, mock_get_redis):
        r = MagicMock()
        mock_get_redis.return_value = r
        _invalidate_cache("es")
        r.delete.assert_called_once_with("i18n:es")

    def test_no_error_when_redis_unavailable(self):
        with patch("src.core.redis_pool.get_redis", side_effect=Exception("no redis")):
            _invalidate_cache("en")  # Should not raise


# ============================================================================
# _require_admin
# ============================================================================


class TestRequireAdmin:
    def test_admin_passes(self):
        user = MagicMock()
        user.role = "admin"
        result = _require_admin(current_user=user)
        assert result == user

    def test_super_admin_passes(self):
        user = MagicMock()
        user.role = "super_admin"
        result = _require_admin(current_user=user)
        assert result == user

    def test_regular_user_raises_403(self):
        user = MagicMock()
        user.role = "user"
        with pytest.raises(HTTPException) as exc_info:
            _require_admin(current_user=user)
        assert exc_info.value.status_code == 403

    def test_no_role_raises_403(self):
        user = MagicMock(spec=[])
        with pytest.raises(HTTPException) as exc_info:
            _require_admin(current_user=user)
        assert exc_info.value.status_code == 403


# ============================================================================
# Schemas
# ============================================================================


class TestLocaleInfoSchema:
    def test_valid(self):
        info = LocaleInfo(
            code="en", label="English", total_keys=100, db_overrides=5, coverage_pct=95.5
        )
        assert info.code == "en"
        assert info.coverage_pct == 95.5

    def test_zero_coverage(self):
        info = LocaleInfo(code="xx", label="Test", total_keys=0, db_overrides=0, coverage_pct=0.0)
        assert info.total_keys == 0


class TestTranslationUpdateSchema:
    def test_valid(self):
        update = TranslationUpdate(translations={"key": "value"})
        assert update.translations == {"key": "value"}
        assert update.is_reviewed is True

    def test_is_reviewed_false(self):
        update = TranslationUpdate(translations={"k": "v"}, is_reviewed=False)
        assert update.is_reviewed is False


class TestCoverageReportSchema:
    def test_defaults(self):
        report = CoverageReport(locales=[], reference_key_count=100)
        assert report.reference_locale == "en"
        assert report.reference_key_count == 100
