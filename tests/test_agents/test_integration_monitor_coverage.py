"""
Coverage tests for src/agents/integration_monitor.py

Targets uncovered lines: 144->149, 163->169, 195->193, 205, 213-253,
267-283, 295-332, 338-371, 377-410, 416-449, 455-479, 485-500,
504-548, 559, 604-606.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

from src.agents.integration_monitor import (
    PYPI_CACHE_TTL,
    IntegrationHealth,
    IntegrationMonitor,
    IntegrationReport,
    IntegrationStatus,
    UpgradeRisk,
    VersionInfo,
    get_integration_monitor,
)

# ── helpers ──────────────────────────────────────────────────


def _make_monitor() -> IntegrationMonitor:
    return IntegrationMonitor()


def _make_settings(**overrides):
    """Return a mock Settings object."""
    s = MagicMock()
    s.stripe_api_key = overrides.get("stripe_api_key", "sk_test_xxx")
    s.polygon_api_key = overrides.get("polygon_api_key", "pk_xxx")
    s.tiingo_api_token = overrides.get("tiingo_api_token", "tk_xxx")
    s.anthropic_api_key = overrides.get("anthropic_api_key", "ak_xxx")
    return s


# ── _assess_upgrade_risk (minor with breaking changes) ──────


class TestAssessUpgradeRiskExtra:
    """Covers line 205 and minor-with-breaking path."""

    def test_minor_with_breaking_changes_returns_medium(self):
        m = _make_monitor()
        risk, changes = m._assess_upgrade_risk("stripe", "11.0.0", "12.1.0")
        assert risk == UpgradeRisk.MEDIUM or risk == UpgradeRisk.HIGH
        assert len(changes) > 0

    def test_patch_upgrade_no_breaking(self):
        m = _make_monitor()
        risk, changes = m._assess_upgrade_risk("numpy", "1.25.0", "1.25.1")
        assert risk == UpgradeRisk.LOW
        assert changes == []

    def test_major_upgrade_pandas(self):
        m = _make_monitor()
        risk, changes = m._assess_upgrade_risk("pandas", "1.5.0", "3.0.0")
        assert risk == UpgradeRisk.HIGH
        assert any("Copy-on-Write" in c or "inplace" in c for c in changes)

    def test_sqlalchemy_major(self):
        m = _make_monitor()
        risk, changes = m._assess_upgrade_risk("sqlalchemy", "1.4.0", "2.1.0")
        assert risk == UpgradeRisk.HIGH
        assert any("Session.execute" in c or "1.4" in c for c in changes)


# ── check_package ───────────────────────────────────────────


class TestCheckPackage:
    """Covers lines 213-253."""

    @patch.object(IntegrationMonitor, "get_latest_version", return_value=None)
    @patch.object(IntegrationMonitor, "get_installed_version", return_value="1.0.0")
    def test_check_package_no_pypi(self, mock_inst, mock_latest):
        m = _make_monitor()
        result = m.check_package("somepkg")
        assert result is not None
        assert result.latest_version == "unknown"
        assert result.is_outdated is False

    @patch.object(IntegrationMonitor, "get_installed_version", return_value=None)
    def test_check_package_not_installed(self, mock_inst):
        m = _make_monitor()
        assert m.check_package("notinstalled") is None

    @patch.object(IntegrationMonitor, "get_latest_version")
    @patch.object(IntegrationMonitor, "get_installed_version", return_value="1.0.0")
    def test_check_package_outdated(self, mock_inst, mock_latest):
        mock_latest.return_value = {
            "info": {"version": "2.0.0", "project_urls": {"Changelog": "https://cl"}},
            "releases": {
                "1.0.0": [{"upload_time_iso_8601": "2024-01-01T00:00:00Z"}],
                "2.0.0": [{"upload_time_iso_8601": "2025-06-01T00:00:00Z"}],
            },
        }
        m = _make_monitor()
        result = m.check_package("somepkg")
        assert result is not None
        assert result.is_outdated is True
        assert result.latest_version == "2.0.0"
        assert result.changelog_url == "https://cl"
        assert result.release_date is not None

    @patch.object(IntegrationMonitor, "get_latest_version")
    @patch.object(IntegrationMonitor, "get_installed_version", return_value="2.0.0")
    def test_check_package_up_to_date(self, mock_inst, mock_latest):
        mock_latest.return_value = {
            "info": {"version": "2.0.0", "project_urls": {}},
            "releases": {"2.0.0": [{"upload_time_iso_8601": "2025-01-01T00:00:00Z"}]},
        }
        m = _make_monitor()
        result = m.check_package("somepkg")
        assert result is not None
        assert result.is_outdated is False
        assert result.versions_behind == 0

    @patch.object(IntegrationMonitor, "get_latest_version")
    @patch.object(IntegrationMonitor, "get_installed_version", return_value="1.0.0")
    def test_check_package_installed_not_in_releases(self, mock_inst, mock_latest):
        """installed version not found in releases list."""
        mock_latest.return_value = {
            "info": {"version": "2.0.0", "project_urls": {}},
            "releases": {"2.0.0": []},  # Empty release info
        }
        m = _make_monitor()
        result = m.check_package("somepkg")
        assert result is not None
        assert result.is_outdated is True
        assert result.versions_behind >= 1

    @patch.object(IntegrationMonitor, "get_latest_version")
    @patch.object(IntegrationMonitor, "get_installed_version", return_value="1.0.0")
    def test_check_package_no_release_date(self, mock_inst, mock_latest):
        """Latest version has no upload time."""
        mock_latest.return_value = {
            "info": {"version": "2.0.0", "project_urls": {}},
            "releases": {"2.0.0": [{}]},
        }
        m = _make_monitor()
        result = m.check_package("somepkg")
        assert result is not None
        assert result.release_date is None

    @patch.object(IntegrationMonitor, "get_latest_version")
    @patch.object(IntegrationMonitor, "get_installed_version", return_value="1.0.0")
    def test_check_package_empty_release_list(self, mock_inst, mock_latest):
        mock_latest.return_value = {
            "info": {"version": "2.0.0", "project_urls": {}},
            "releases": {},
        }
        m = _make_monitor()
        result = m.check_package("somepkg")
        assert result is not None


# ── check_all_packages ──────────────────────────────────────


class TestCheckAllPackages:
    """Covers lines 267-283."""

    @patch.object(IntegrationMonitor, "check_package")
    def test_check_all_packages_success(self, mock_check):
        vi = VersionInfo(
            package_name="stripe",
            installed_version="14.0.0",
            latest_version="14.0.0",
            is_outdated=False,
            versions_behind=0,
            upgrade_risk=UpgradeRisk.LOW,
        )
        mock_check.return_value = vi

        m = _make_monitor()
        results = m.check_all_packages()
        assert len(results) == len(m.MONITORED_PACKAGES)
        assert all(isinstance(r, VersionInfo) for r in results)

    @patch.object(IntegrationMonitor, "check_package")
    def test_check_all_packages_some_none(self, mock_check):
        """Packages returning None are excluded."""
        mock_check.side_effect = [
            None,
            None,
            VersionInfo(
                package_name="fastapi",
                installed_version="0.100.0",
                latest_version="0.110.0",
                is_outdated=True,
                versions_behind=10,
                upgrade_risk=UpgradeRisk.LOW,
            ),
        ] + [None] * 6
        m = _make_monitor()
        results = m.check_all_packages()
        assert len(results) == 1

    @patch.object(IntegrationMonitor, "check_package")
    def test_check_all_packages_exception(self, mock_check):
        """Exceptions in check_package are handled."""
        mock_check.side_effect = Exception("boom")
        m = _make_monitor()
        results = m.check_all_packages()
        assert results == []

    @patch.object(IntegrationMonitor, "check_package")
    def test_check_all_packages_sorting(self, mock_check):
        """Results are sorted: critical first, then high, then outdated."""
        critical = VersionInfo(
            package_name="z_critical",
            installed_version="1.0.0",
            latest_version="2.0.0",
            is_outdated=True,
            versions_behind=5,
            upgrade_risk=UpgradeRisk.CRITICAL,
        )
        low = VersionInfo(
            package_name="a_low",
            installed_version="1.0.0",
            latest_version="1.0.1",
            is_outdated=True,
            versions_behind=1,
            upgrade_risk=UpgradeRisk.LOW,
        )
        mock_check.side_effect = [low, critical] + [None] * 7
        m = _make_monitor()
        results = m.check_all_packages()
        assert results[0].package_name == "z_critical"


# ── check_stripe_health ─────────────────────────────────────


class TestCheckStripeHealth:
    """Covers lines 295-332."""

    @patch("src.config.settings.get_settings")
    def test_stripe_not_configured(self, mock_settings):
        mock_settings.return_value = _make_settings(stripe_api_key="")
        m = _make_monitor()
        result = m.check_stripe_health()
        assert result.status == IntegrationStatus.NOT_CONFIGURED

    @patch("src.config.settings.get_settings")
    def test_stripe_healthy(self, mock_settings):
        mock_settings.return_value = _make_settings()

        mock_stripe = MagicMock()
        mock_stripe.api_version = "2024-01-01"
        mock_stripe.Balance.retrieve.return_value = {}
        mock_stripe.error = MagicMock()

        with patch.dict("sys.modules", {"stripe": mock_stripe}):
            m = _make_monitor()
            result = m.check_stripe_health()
        assert result.status == IntegrationStatus.HEALTHY
        assert result.response_time_ms is not None

    @patch("src.config.settings.get_settings")
    def test_stripe_auth_error(self, mock_settings):
        mock_settings.return_value = _make_settings()

        mock_stripe = MagicMock()
        auth_err = type("AuthenticationError", (Exception,), {})
        mock_stripe.error.AuthenticationError = auth_err
        mock_stripe.error.StripeError = type("StripeError", (Exception,), {})
        mock_stripe.Balance.retrieve.side_effect = auth_err("bad key")

        with patch.dict("sys.modules", {"stripe": mock_stripe}):
            m = _make_monitor()
            result = m.check_stripe_health()
        assert result.status == IntegrationStatus.UNAVAILABLE

    @patch("src.config.settings.get_settings")
    def test_stripe_stripe_error(self, mock_settings):
        mock_settings.return_value = _make_settings()

        mock_stripe = MagicMock()
        stripe_err = type("StripeError", (Exception,), {})
        auth_err = type("AuthenticationError", (stripe_err,), {})
        mock_stripe.error.AuthenticationError = auth_err
        mock_stripe.error.StripeError = stripe_err
        mock_stripe.Balance.retrieve.side_effect = stripe_err("rate limited")

        with patch.dict("sys.modules", {"stripe": mock_stripe}):
            m = _make_monitor()
            result = m.check_stripe_health()
        assert result.status == IntegrationStatus.DEGRADED

    @patch("src.config.settings.get_settings")
    def test_stripe_generic_error(self, mock_settings):
        mock_settings.return_value = _make_settings()

        mock_stripe = MagicMock()
        mock_stripe.error.AuthenticationError = type("A", (Exception,), {})
        mock_stripe.error.StripeError = type("S", (Exception,), {})
        mock_stripe.Balance.retrieve.side_effect = RuntimeError("network")

        with patch.dict("sys.modules", {"stripe": mock_stripe}):
            m = _make_monitor()
            result = m.check_stripe_health()
        assert result.status == IntegrationStatus.UNAVAILABLE


# ── check_polygon_health ────────────────────────────────────


class TestCheckPolygonHealth:
    """Covers lines 338-371."""

    @patch("src.config.settings.get_settings")
    def test_polygon_not_configured(self, mock_settings):
        mock_settings.return_value = _make_settings(polygon_api_key="")
        m = _make_monitor()
        result = m.check_polygon_health()
        assert result.status == IntegrationStatus.NOT_CONFIGURED

    @patch("src.config.settings.get_settings")
    def test_polygon_healthy(self, mock_settings):
        mock_settings.return_value = _make_settings()

        mock_client = MagicMock()
        mock_client.get_ticker_overview.return_value = {"name": "Apple Inc."}

        with patch(
            "src.services.polygon_client.get_polygon_client",
            return_value=mock_client,
        ):
            m = _make_monitor()
            result = m.check_polygon_health()
        assert result.status == IntegrationStatus.HEALTHY
        assert "Apple" in result.message

    @patch("src.config.settings.get_settings")
    def test_polygon_degraded_no_data(self, mock_settings):
        mock_settings.return_value = _make_settings()

        mock_client = MagicMock()
        mock_client.get_ticker_overview.return_value = {}

        with patch(
            "src.services.polygon_client.get_polygon_client",
            return_value=mock_client,
        ):
            m = _make_monitor()
            result = m.check_polygon_health()
        assert result.status == IntegrationStatus.DEGRADED

    @patch("src.config.settings.get_settings")
    def test_polygon_unavailable(self, mock_settings):
        mock_settings.return_value = _make_settings()

        with patch(
            "src.services.polygon_client.get_polygon_client",
            side_effect=Exception("timeout"),
        ):
            m = _make_monitor()
            result = m.check_polygon_health()
        assert result.status == IntegrationStatus.UNAVAILABLE


# ── check_tiingo_health ─────────────────────────────────────


class TestCheckTiingoHealth:
    """Covers lines 377-410."""

    @patch("src.config.settings.get_settings")
    def test_tiingo_not_configured(self, mock_settings):
        mock_settings.return_value = _make_settings(tiingo_api_token="")
        m = _make_monitor()
        result = m.check_tiingo_health()
        assert result.status == IntegrationStatus.NOT_CONFIGURED

    @patch("src.config.settings.get_settings")
    def test_tiingo_healthy(self, mock_settings):
        mock_settings.return_value = _make_settings()

        mock_client = MagicMock()
        mock_client.get_ticker_meta.return_value = {"name": "Apple Inc."}

        with patch(
            "src.services.tiingo_client.get_tiingo_client",
            return_value=mock_client,
        ):
            m = _make_monitor()
            result = m.check_tiingo_health()
        assert result.status == IntegrationStatus.HEALTHY

    @patch("src.config.settings.get_settings")
    def test_tiingo_degraded(self, mock_settings):
        mock_settings.return_value = _make_settings()

        mock_client = MagicMock()
        mock_client.get_ticker_meta.return_value = {}

        with patch(
            "src.services.tiingo_client.get_tiingo_client",
            return_value=mock_client,
        ):
            m = _make_monitor()
            result = m.check_tiingo_health()
        assert result.status == IntegrationStatus.DEGRADED

    @patch("src.config.settings.get_settings")
    def test_tiingo_unavailable(self, mock_settings):
        mock_settings.return_value = _make_settings()

        with patch(
            "src.services.tiingo_client.get_tiingo_client",
            side_effect=Exception("fail"),
        ):
            m = _make_monitor()
            result = m.check_tiingo_health()
        assert result.status == IntegrationStatus.UNAVAILABLE


# ── check_anthropic_health ──────────────────────────────────


class TestCheckAnthropicHealth:
    """Covers lines 416-449."""

    @patch("src.config.settings.get_settings")
    def test_anthropic_not_configured(self, mock_settings):
        mock_settings.return_value = _make_settings(anthropic_api_key="")
        m = _make_monitor()
        result = m.check_anthropic_health()
        assert result.status == IntegrationStatus.NOT_CONFIGURED

    @patch("src.config.settings.get_settings")
    def test_anthropic_healthy(self, mock_settings):
        mock_settings.return_value = _make_settings()

        mock_anthropic_mod = MagicMock()
        mock_client = MagicMock()
        mock_anthropic_mod.Anthropic.return_value = mock_client
        mock_anthropic_mod.AuthenticationError = type("AuthErr", (Exception,), {})

        with patch.dict("sys.modules", {"anthropic": mock_anthropic_mod}):
            m = _make_monitor()
            result = m.check_anthropic_health()
        assert result.status == IntegrationStatus.HEALTHY

    @patch("src.config.settings.get_settings")
    def test_anthropic_auth_error(self, mock_settings):
        mock_settings.return_value = _make_settings()

        mock_anthropic_mod = MagicMock()
        auth_err = type("AuthenticationError", (Exception,), {})
        mock_anthropic_mod.AuthenticationError = auth_err
        mock_anthropic_mod.Anthropic.return_value.count_tokens.side_effect = auth_err("invalid")

        with patch.dict("sys.modules", {"anthropic": mock_anthropic_mod}):
            m = _make_monitor()
            result = m.check_anthropic_health()
        assert result.status == IntegrationStatus.UNAVAILABLE

    @patch("src.config.settings.get_settings")
    def test_anthropic_generic_error(self, mock_settings):
        mock_settings.return_value = _make_settings()

        mock_anthropic_mod = MagicMock()
        mock_anthropic_mod.AuthenticationError = type("A", (Exception,), {})
        mock_anthropic_mod.Anthropic.return_value.count_tokens.side_effect = RuntimeError("network")

        with patch.dict("sys.modules", {"anthropic": mock_anthropic_mod}):
            m = _make_monitor()
            result = m.check_anthropic_health()
        assert result.status == IntegrationStatus.DEGRADED


# ── check_yfinance_health ───────────────────────────────────


class TestCheckYfinanceHealth:
    """Covers lines 455-479."""

    @patch("yfinance.Ticker")
    def test_yfinance_healthy(self, mock_yf):
        fast = MagicMock()
        fast.last_price = 185.50
        mock_yf.return_value.fast_info = fast

        m = _make_monitor()
        result = m.check_yfinance_health()
        assert result.status == IntegrationStatus.HEALTHY
        assert "$185.50" in result.message

    @patch("yfinance.Ticker")
    def test_yfinance_degraded_no_price(self, mock_yf):
        fast = MagicMock()
        fast.last_price = None
        mock_yf.return_value.fast_info = fast

        m = _make_monitor()
        result = m.check_yfinance_health()
        assert result.status == IntegrationStatus.DEGRADED

    @patch("yfinance.Ticker")
    def test_yfinance_unavailable(self, mock_yf):
        mock_yf.side_effect = Exception("API down")

        m = _make_monitor()
        result = m.check_yfinance_health()
        assert result.status == IntegrationStatus.UNAVAILABLE


# ── check_all_integrations ──────────────────────────────────


class TestCheckAllIntegrations:
    """Covers lines 485-500."""

    def test_check_all_integrations_all_succeed(self):
        m = _make_monitor()
        healthy = IntegrationHealth(name="test", status=IntegrationStatus.HEALTHY)

        with (
            patch.object(m, "check_stripe_health", return_value=healthy),
            patch.object(m, "check_polygon_health", return_value=healthy),
            patch.object(m, "check_tiingo_health", return_value=healthy),
            patch.object(m, "check_anthropic_health", return_value=healthy),
            patch.object(m, "check_yfinance_health", return_value=healthy),
        ):
            results = m.check_all_integrations()
        assert len(results) == 5

    def test_check_all_integrations_one_throws(self):
        m = _make_monitor()
        healthy = IntegrationHealth(name="test", status=IntegrationStatus.HEALTHY)

        failing_mock = MagicMock(side_effect=Exception("x"))
        failing_mock.__name__ = "check_stripe_health"

        with (
            patch.object(m, "check_stripe_health", failing_mock),
            patch.object(m, "check_polygon_health", return_value=healthy),
            patch.object(m, "check_tiingo_health", return_value=healthy),
            patch.object(m, "check_anthropic_health", return_value=healthy),
            patch.object(m, "check_yfinance_health", return_value=healthy),
        ):
            results = m.check_all_integrations()
        # stripe check exception is caught; 4 remain
        assert len(results) == 4


# ── generate_report ─────────────────────────────────────────


class TestGenerateReport:
    """Covers lines 504-548."""

    def test_generate_report_no_issues(self):
        m = _make_monitor()

        pkg = VersionInfo(
            package_name="stripe",
            installed_version="14.0.0",
            latest_version="14.0.0",
            is_outdated=False,
            versions_behind=0,
            upgrade_risk=UpgradeRisk.LOW,
        )
        integration = IntegrationHealth(
            name="Stripe",
            status=IntegrationStatus.HEALTHY,
        )

        with (
            patch.object(m, "check_all_packages", return_value=[pkg]),
            patch.object(m, "check_all_integrations", return_value=[integration]),
        ):
            report = m.generate_report()

        assert isinstance(report, IntegrationReport)
        assert report.critical_updates == 0
        assert report.total_outdated == 0
        assert len(report.recommendations) == 0

    def test_generate_report_critical_update(self):
        m = _make_monitor()

        pkg = VersionInfo(
            package_name="stripe",
            installed_version="9.0.0",
            latest_version="14.0.0",
            is_outdated=True,
            versions_behind=10,
            upgrade_risk=UpgradeRisk.CRITICAL,
        )
        integration = IntegrationHealth(name="Stripe", status=IntegrationStatus.HEALTHY)

        with (
            patch.object(m, "check_all_packages", return_value=[pkg]),
            patch.object(m, "check_all_integrations", return_value=[integration]),
        ):
            report = m.generate_report()

        assert report.critical_updates == 1
        assert report.total_outdated == 1
        assert any("CRITICAL" in r for r in report.recommendations)

    def test_generate_report_high_upgrade(self):
        m = _make_monitor()

        pkg = VersionInfo(
            package_name="pandas",
            installed_version="1.5.0",
            latest_version="3.0.0",
            is_outdated=True,
            versions_behind=3,
            upgrade_risk=UpgradeRisk.HIGH,
        )

        with (
            patch.object(m, "check_all_packages", return_value=[pkg]),
            patch.object(m, "check_all_integrations", return_value=[]),
        ):
            report = m.generate_report()

        assert any("Major upgrade" in r or "⚠️" in r for r in report.recommendations)

    def test_generate_report_many_versions_behind(self):
        m = _make_monitor()

        pkg = VersionInfo(
            package_name="numpy",
            installed_version="1.20.0",
            latest_version="1.26.0",
            is_outdated=True,
            versions_behind=8,
            upgrade_risk=UpgradeRisk.LOW,
        )

        with (
            patch.object(m, "check_all_packages", return_value=[pkg]),
            patch.object(m, "check_all_integrations", return_value=[]),
        ):
            report = m.generate_report()

        assert any("versions behind" in r for r in report.recommendations)

    def test_generate_report_integration_not_configured(self):
        m = _make_monitor()

        integration = IntegrationHealth(
            name="Stripe",
            status=IntegrationStatus.NOT_CONFIGURED,
            message="KEY not set",
        )

        with (
            patch.object(m, "check_all_packages", return_value=[]),
            patch.object(m, "check_all_integrations", return_value=[integration]),
        ):
            report = m.generate_report()

        assert any("Not configured" in r for r in report.recommendations)

    def test_generate_report_integration_unavailable(self):
        m = _make_monitor()

        integration = IntegrationHealth(
            name="Polygon",
            status=IntegrationStatus.UNAVAILABLE,
            message="timeout",
        )

        with (
            patch.object(m, "check_all_packages", return_value=[]),
            patch.object(m, "check_all_integrations", return_value=[integration]),
        ):
            report = m.generate_report()

        assert any("Unavailable" in r for r in report.recommendations)

    def test_generate_report_integration_degraded(self):
        m = _make_monitor()

        integration = IntegrationHealth(
            name="Yahoo Finance",
            status=IntegrationStatus.DEGRADED,
            message="slow",
        )

        with (
            patch.object(m, "check_all_packages", return_value=[]),
            patch.object(m, "check_all_integrations", return_value=[integration]),
        ):
            report = m.generate_report()

        assert any("Degraded" in r for r in report.recommendations)


# ── to_dict ─────────────────────────────────────────────────


class TestToDict:
    """Covers line 559 and the to_dict method."""

    def test_to_dict_basic(self):
        m = _make_monitor()

        pkg = VersionInfo(
            package_name="stripe",
            installed_version="14.0.0",
            latest_version="14.0.0",
            is_outdated=False,
            versions_behind=0,
            upgrade_risk=UpgradeRisk.LOW,
            changelog_url="https://cl",
        )
        integration = IntegrationHealth(
            name="Stripe",
            status=IntegrationStatus.HEALTHY,
            response_time_ms=50.0,
            message="OK",
        )
        report = IntegrationReport(
            generated_at=datetime.now(UTC),
            packages=[pkg],
            integrations=[integration],
            recommendations=["Update X"],
            critical_updates=0,
            total_outdated=0,
        )

        d = m.to_dict(report)
        assert "generated_at" in d
        assert d["summary"]["total_packages_monitored"] == 1
        assert d["summary"]["integrations_healthy"] == 1
        assert d["summary"]["integrations_total"] == 1
        assert len(d["packages"]) == 1
        assert d["packages"][0]["name"] == "stripe"
        assert d["packages"][0]["risk"] == "low"
        assert len(d["integrations"]) == 1
        assert d["integrations"][0]["status"] == "healthy"
        assert d["recommendations"] == ["Update X"]

    def test_to_dict_empty_report(self):
        m = _make_monitor()
        report = IntegrationReport(
            generated_at=datetime.now(UTC),
            packages=[],
            integrations=[],
            recommendations=[],
            critical_updates=0,
            total_outdated=0,
        )
        d = m.to_dict(report)
        assert d["summary"]["total_packages_monitored"] == 0
        assert d["summary"]["outdated_packages"] == 0

    def test_to_dict_multiple_packages_integrations(self):
        m = _make_monitor()

        pkgs = [
            VersionInfo(
                package_name=f"pkg{i}",
                installed_version="1.0.0",
                latest_version="2.0.0",
                is_outdated=True,
                versions_behind=i,
                upgrade_risk=UpgradeRisk.HIGH,
                breaking_changes=["change"],
            )
            for i in range(3)
        ]
        integrations = [
            IntegrationHealth(
                name=f"svc{i}",
                status=IntegrationStatus.DEGRADED,
                response_time_ms=float(100 * i),
                message="slow",
            )
            for i in range(2)
        ]
        report = IntegrationReport(
            generated_at=datetime.now(UTC),
            packages=pkgs,
            integrations=integrations,
            recommendations=["a", "b"],
            critical_updates=1,
            total_outdated=3,
        )
        d = m.to_dict(report)
        assert len(d["packages"]) == 3
        assert len(d["integrations"]) == 2
        assert d["summary"]["outdated_packages"] == 3
        assert d["summary"]["critical_updates"] == 1


# ── get_integration_monitor singleton ───────────────────────


class TestSingleton:
    """Covers lines 604-606."""

    def test_get_integration_monitor_returns_instance(self):
        import src.agents.integration_monitor as mod

        mod._monitor = None
        m1 = get_integration_monitor()
        assert isinstance(m1, IntegrationMonitor)

    def test_get_integration_monitor_singleton(self):
        import src.agents.integration_monitor as mod

        mod._monitor = None
        m1 = get_integration_monitor()
        m2 = get_integration_monitor()
        assert m1 is m2

    def test_get_integration_monitor_resets(self):
        import src.agents.integration_monitor as mod

        mod._monitor = None
        m1 = get_integration_monitor()
        mod._monitor = None
        m2 = get_integration_monitor()
        assert m1 is not m2


# ── get_latest_version edge cases ───────────────────────────


class TestGetLatestVersionEdge:
    """Extra edge cases for lines 144->149, 163->169."""

    @patch("requests.get")
    def test_get_latest_version_non_200(self, mock_get):
        mock_get.return_value = MagicMock(status_code=404)
        m = _make_monitor()
        assert m.get_latest_version("badpkg") is None

    @patch("requests.get")
    def test_get_latest_version_cache_hit(self, mock_get):
        m = _make_monitor()
        m._pypi_cache["pkg"] = ({"cached": True}, time.time())
        result = m.get_latest_version("pkg")
        assert result == {"cached": True}
        mock_get.assert_not_called()

    @patch("requests.get")
    def test_get_latest_version_expired_cache_refetch(self, mock_get):
        m = _make_monitor()
        m._pypi_cache["pkg"] = ({"old": True}, time.time() - PYPI_CACHE_TTL - 10)
        mock_get.return_value = MagicMock(
            status_code=200,
            json=MagicMock(return_value={"new": True}),
        )
        result = m.get_latest_version("pkg")
        assert result == {"new": True}


# ── get_installed_version edge cases ────────────────────────


class TestGetInstalledVersionEdge:
    """Extra edge for line 195->193."""

    @patch("subprocess.run")
    def test_get_installed_version_generic_exception(self, mock_run):
        mock_run.side_effect = OSError("no pip")
        m = _make_monitor()
        assert m.get_installed_version("whatever") is None
