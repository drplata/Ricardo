"""Tests for src/agents/integration_monitor – UpgradeRisk, IntegrationStatus, dataclasses, parsing."""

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
)

# ── Enums ────────────────────────────────────────────────────


class TestUpgradeRisk:
    def test_values(self):
        assert UpgradeRisk.LOW == "low"
        assert UpgradeRisk.MEDIUM == "medium"
        assert UpgradeRisk.HIGH == "high"
        assert UpgradeRisk.CRITICAL == "critical"

    def test_count(self):
        assert len(UpgradeRisk) == 4


class TestIntegrationStatus:
    def test_values(self):
        assert IntegrationStatus.HEALTHY == "healthy"
        assert IntegrationStatus.DEGRADED == "degraded"
        assert IntegrationStatus.UNAVAILABLE == "unavailable"
        assert IntegrationStatus.NOT_CONFIGURED == "not_configured"


# ── Dataclasses ──────────────────────────────────────────────


class TestVersionInfo:
    def test_creation(self):
        vi = VersionInfo(
            package_name="stripe",
            installed_version="9.0.0",
            latest_version="14.0.0",
            is_outdated=True,
            versions_behind=5,
            upgrade_risk=UpgradeRisk.HIGH,
        )
        assert vi.package_name == "stripe"
        assert vi.is_outdated is True
        assert vi.breaking_changes == []

    def test_with_breaking_changes(self):
        vi = VersionInfo(
            package_name="pandas",
            installed_version="1.5.0",
            latest_version="2.0.0",
            is_outdated=True,
            versions_behind=1,
            upgrade_risk=UpgradeRisk.HIGH,
            breaking_changes=["Copy-on-Write enabled"],
        )
        assert len(vi.breaking_changes) == 1


class TestIntegrationHealth:
    def test_defaults(self):
        ih = IntegrationHealth(name="stripe", status=IntegrationStatus.HEALTHY)
        assert ih.response_time_ms is None
        assert ih.api_version is None
        assert isinstance(ih.last_checked, datetime)

    def test_with_values(self):
        ih = IntegrationHealth(
            name="snaptrade",
            status=IntegrationStatus.DEGRADED,
            response_time_ms=250.0,
            api_version="v2",
            message="Slow responses",
        )
        assert ih.response_time_ms == 250.0
        assert ih.message == "Slow responses"


class TestIntegrationReport:
    def test_creation(self):
        report = IntegrationReport(
            generated_at=datetime.now(UTC),
            packages=[],
            integrations=[],
            recommendations=["Update stripe"],
            critical_updates=1,
            total_outdated=3,
        )
        assert report.critical_updates == 1
        assert len(report.recommendations) == 1


# ── IntegrationMonitor ───────────────────────────────────────


class TestIntegrationMonitor:
    def test_monitored_packages(self):
        assert "stripe" in IntegrationMonitor.MONITORED_PACKAGES
        assert "fastapi" in IntegrationMonitor.MONITORED_PACKAGES
        assert len(IntegrationMonitor.MONITORED_PACKAGES) == 8

    def test_known_breaking_changes(self):
        assert "stripe" in IntegrationMonitor.KNOWN_BREAKING_CHANGES
        assert "pandas" in IntegrationMonitor.KNOWN_BREAKING_CHANGES
        assert "sqlalchemy" in IntegrationMonitor.KNOWN_BREAKING_CHANGES

    def test_init(self):
        m = IntegrationMonitor()
        assert m._pypi_cache == {}

    def test_parse_version_basic(self):
        m = IntegrationMonitor()
        assert m._parse_version("1.2.3") == (1, 2, 3)

    def test_parse_version_two_parts(self):
        m = IntegrationMonitor()
        assert m._parse_version("1.2") == (1, 2, 0)

    def test_parse_version_with_suffix(self):
        m = IntegrationMonitor()
        assert m._parse_version("1.2.3a1") == (1, 2, 3)

    def test_parse_version_invalid(self):
        m = IntegrationMonitor()
        assert m._parse_version("abc") == (0, 0, 0)

    @patch("subprocess.run")
    def test_get_installed_version_success(self, mock_run):
        mock_run.return_value = MagicMock(
            returncode=0,
            stdout="Name: stripe\nVersion: 14.0.0\nSummary: Stripe Python SDK\n",
        )
        m = IntegrationMonitor()
        v = m.get_installed_version("stripe")
        assert v == "14.0.0"

    @patch("subprocess.run")
    def test_get_installed_version_not_found(self, mock_run):
        mock_run.return_value = MagicMock(returncode=1, stdout="")
        m = IntegrationMonitor()
        assert m.get_installed_version("nonexistent") is None

    @patch("subprocess.run")
    def test_get_installed_version_timeout(self, mock_run):
        import subprocess

        mock_run.side_effect = subprocess.TimeoutExpired(cmd="pip", timeout=10)
        m = IntegrationMonitor()
        assert m.get_installed_version("stripe") is None

    @patch("requests.get")
    def test_get_latest_version_success(self, mock_get):
        mock_get.return_value = MagicMock(
            status_code=200,
            json=MagicMock(return_value={"info": {"version": "14.0.0"}}),
        )
        m = IntegrationMonitor()
        data = m.get_latest_version("stripe")
        assert data is not None
        assert data["info"]["version"] == "14.0.0"

    @patch("requests.get")
    def test_get_latest_version_cached(self, mock_get):
        m = IntegrationMonitor()
        m._pypi_cache["stripe"] = ({"info": {"version": "14.0.0"}}, time.time())
        data = m.get_latest_version("stripe")
        assert data["info"]["version"] == "14.0.0"
        mock_get.assert_not_called()

    @patch("requests.get")
    def test_get_latest_version_cache_expired(self, mock_get):
        m = IntegrationMonitor()
        m._pypi_cache["stripe"] = ({"old": True}, time.time() - PYPI_CACHE_TTL - 1)
        mock_get.return_value = MagicMock(
            status_code=200,
            json=MagicMock(return_value={"new": True}),
        )
        data = m.get_latest_version("stripe")
        assert data == {"new": True}
        mock_get.assert_called_once()

    @patch("requests.get")
    def test_get_latest_version_error(self, mock_get):
        import requests as req

        mock_get.side_effect = req.RequestException("network error")
        m = IntegrationMonitor()
        assert m.get_latest_version("stripe") is None

    def test_assess_upgrade_risk_patch(self):
        m = IntegrationMonitor()
        risk, changes = m._assess_upgrade_risk("unknown_pkg", "1.0.0", "1.0.1")
        assert risk == UpgradeRisk.LOW
        assert changes == []

    def test_assess_upgrade_risk_minor(self):
        m = IntegrationMonitor()
        risk, changes = m._assess_upgrade_risk("unknown_pkg", "1.0.0", "1.1.0")
        # Minor version with no known breaking changes → LOW
        assert risk == UpgradeRisk.LOW

    def test_assess_upgrade_risk_major(self):
        m = IntegrationMonitor()
        risk, changes = m._assess_upgrade_risk("unknown_pkg", "1.0.0", "2.0.0")
        assert risk == UpgradeRisk.HIGH

    def test_assess_upgrade_risk_known_breaking(self):
        m = IntegrationMonitor()
        risk, changes = m._assess_upgrade_risk("stripe", "9.0.0", "14.0.0")
        assert risk == UpgradeRisk.HIGH
        assert len(changes) > 0
