"""Tests for src/api/routes/alerts.py — alert helpers and normalisation.

Covers: _not_found, _normalise_alert_type, _ALERT_TYPE_ALIASES.
These are the helpers with 0% coverage; endpoint integration tests exist elsewhere.
"""

from unittest.mock import patch

import pytest
from fastapi import HTTPException

from src.api.routes.alerts import _ALERT_TYPE_ALIASES, _normalise_alert_type, _not_found

# ============================================================================
# _not_found helper
# ============================================================================


class TestNotFound:
    def test_returns_404(self):
        exc = _not_found(42)
        assert isinstance(exc, HTTPException)
        assert exc.status_code == 404

    def test_includes_alert_id_in_detail(self):
        exc = _not_found(123)
        assert "123" in exc.detail

    @pytest.mark.parametrize("alert_id", [1, 999, 0])
    def test_various_ids(self, alert_id):
        exc = _not_found(alert_id)
        assert str(alert_id) in exc.detail


# ============================================================================
# _ALERT_TYPE_ALIASES
# ============================================================================


class TestAlertTypeAliases:
    def test_price_change_pct_maps_to_pct_change(self):
        assert _ALERT_TYPE_ALIASES["price_change_pct"] == "pct_change"

    def test_pct_change_pct_maps_to_pct_change(self):
        assert _ALERT_TYPE_ALIASES["pct_change_pct"] == "pct_change"

    def test_all_values_are_strings(self):
        for k, v in _ALERT_TYPE_ALIASES.items():
            assert isinstance(k, str)
            assert isinstance(v, str)


# ============================================================================
# _normalise_alert_type
# ============================================================================


class TestNormaliseAlertType:
    @patch("src.api.routes.alerts.AlertType", create=True)
    def test_known_alias_is_normalised(self, MockAlertType):
        """price_change_pct should be normalised to pct_change."""
        result = _normalise_alert_type("price_change_pct")
        assert result == "pct_change"

    @patch("src.api.routes.alerts.AlertType", create=True)
    def test_direct_type_passthrough(self, MockAlertType):
        """Types not in alias map should pass through unchanged."""
        result = _normalise_alert_type("price_above")
        assert result == "price_above"

    def test_invalid_type_raises_422(self):
        """Types not in the DB enum should raise 422."""
        with patch("src.database.alert_models.AlertType", side_effect=ValueError("invalid")):
            with pytest.raises(HTTPException) as exc_info:
                _normalise_alert_type("totally_fake_type")
            assert exc_info.value.status_code == 422
            assert "totally_fake_type" in exc_info.value.detail
