"""
Integration Version Monitor Agent

Monitors external API integrations and package versions,
providing upgrade recommendations to administrators.

Features:
- Checks installed vs latest versions of critical packages
- Validates API connectivity for external services
- Identifies deprecated API versions
- Suggests upgrade paths with breaking change warnings
"""

import logging
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

import requests

logger = logging.getLogger(__name__)

# PyPI cache TTL (1 hour - package versions don't change frequently)
PYPI_CACHE_TTL = 3600


class UpgradeRisk(StrEnum):
    """Risk level for upgrades."""

    LOW = "low"  # Patch/minor version, backward compatible
    MEDIUM = "medium"  # Minor version with some changes
    HIGH = "high"  # Major version, breaking changes likely
    CRITICAL = "critical"  # Security update, should upgrade immediately


class IntegrationStatus(StrEnum):
    """Status of an integration."""

    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNAVAILABLE = "unavailable"
    NOT_CONFIGURED = "not_configured"


@dataclass
class VersionInfo:
    """Version information for a package."""

    package_name: str
    installed_version: str
    latest_version: str
    is_outdated: bool
    versions_behind: int
    upgrade_risk: UpgradeRisk
    release_date: datetime | None = None
    changelog_url: str | None = None
    breaking_changes: list[str] = field(default_factory=list)


@dataclass
class IntegrationHealth:
    """Health status of an integration."""

    name: str
    status: IntegrationStatus
    response_time_ms: float | None = None
    api_version: str | None = None
    latest_api_version: str | None = None
    message: str | None = None
    last_checked: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass
class IntegrationReport:
    """Complete integration monitoring report."""

    generated_at: datetime
    packages: list[VersionInfo]
    integrations: list[IntegrationHealth]
    recommendations: list[str]
    critical_updates: int
    total_outdated: int


class IntegrationMonitor:
    """
    Monitor external integrations and package versions.

    Checks:
    - Python package versions (pip)
    - Stripe API status and version
    - SnapTrade API status
    - Anthropic API status
    - Financial data APIs (Yahoo Finance, FMP)
    """

    # Critical packages to monitor
    MONITORED_PACKAGES = [
        "stripe",
        "anthropic",
        "yfinance",
        "fastapi",
        "sqlalchemy",
        "pandas",
        "numpy",
        "scikit-learn",
    ]

    # Known breaking changes by package/version
    KNOWN_BREAKING_CHANGES = {
        "stripe": {
            "12.0.0": ["StripeClient pattern recommended", "Some deprecated methods removed"],
            "14.0.0": ["HTTPXClient for async", "New event handling"],
        },
        "pandas": {
            "2.0.0": ["Copy-on-Write enabled", "Arrow-backed strings default"],
            "3.0.0": ["inplace parameter deprecated", "New extension array types"],
        },
        "sqlalchemy": {
            "2.0.0": ["1.4 compatibility removed", "Session.execute() changes"],
        },
        "anthropic": {
            "0.40.0": ["Message batching API changes"],
        },
    }

    def __init__(self):
        """Initialize the integration monitor."""
        self._pypi_cache: dict[str, tuple[dict, float]] = {}  # (data, timestamp)

    def get_installed_version(self, package: str) -> str | None:
        """Get installed version of a package."""
        try:
            result = subprocess.run(
                ["pip", "show", package], capture_output=True, text=True, timeout=10
            )
            if result.returncode == 0:
                for line in result.stdout.split("\n"):
                    if line.startswith("Version:"):
                        return line.split(":")[1].strip()
        except (subprocess.TimeoutExpired, Exception) as e:
            logger.warning(f"Failed to get installed version for {package}: {e}")
        return None

    def get_latest_version(self, package: str) -> dict | None:
        """Get latest version info from PyPI with TTL caching."""
        # Check cache with TTL validation
        if package in self._pypi_cache:
            cached_data, cached_time = self._pypi_cache[package]
            if time.time() - cached_time < PYPI_CACHE_TTL:
                return cached_data
            # Expired, remove from cache
            del self._pypi_cache[package]

        try:
            response = requests.get(f"https://pypi.org/pypi/{package}/json", timeout=10)
            if response.status_code == 200:
                data = response.json()
                self._pypi_cache[package] = (data, time.time())
                return data
        except requests.RequestException as e:
            logger.warning(f"Failed to fetch PyPI data for {package}: {e}")
        return None

    def _parse_version(self, version: str) -> tuple:
        """Parse version string into comparable tuple."""
        # Handle versions like "1.2.3", "1.2.3a1", "1.2.3.post0"
        match = re.match(r"(\d+)\.(\d+)\.?(\d+)?", version)
        if match:
            major = int(match.group(1))
            minor = int(match.group(2))
            patch = int(match.group(3)) if match.group(3) else 0
            return (major, minor, patch)
        return (0, 0, 0)

    def _assess_upgrade_risk(
        self, package: str, installed: str, latest: str
    ) -> tuple[UpgradeRisk, list[str]]:
        """Assess risk level of upgrading."""
        installed_v = self._parse_version(installed)
        latest_v = self._parse_version(latest)

        breaking_changes = []

        # Check known breaking changes
        if package in self.KNOWN_BREAKING_CHANGES:
            for version, changes in self.KNOWN_BREAKING_CHANGES[package].items():
                ver = self._parse_version(version)
                if installed_v < ver <= latest_v:
                    breaking_changes.extend(changes)

        # Determine risk level
        if latest_v[0] > installed_v[0]:
            # Major version change
            return UpgradeRisk.HIGH, breaking_changes
        elif latest_v[1] > installed_v[1]:
            # Minor version change
            if breaking_changes:
                return UpgradeRisk.MEDIUM, breaking_changes
            return UpgradeRisk.LOW, breaking_changes
        else:
            # Patch version change
            return UpgradeRisk.LOW, breaking_changes

    def check_package(self, package: str) -> VersionInfo | None:
        """Check version status of a single package."""
        installed = self.get_installed_version(package)
        if not installed:
            return None

        pypi_data = self.get_latest_version(package)
        if not pypi_data:
            return VersionInfo(
                package_name=package,
                installed_version=installed,
                latest_version="unknown",
                is_outdated=False,
                versions_behind=0,
                upgrade_risk=UpgradeRisk.LOW,
            )

        latest = pypi_data.get("info", {}).get("version", "unknown")
        is_outdated = self._parse_version(installed) < self._parse_version(latest)

        risk, breaking = self._assess_upgrade_risk(package, installed, latest)

        # Count versions behind
        releases = list(pypi_data.get("releases", {}).keys())
        versions_behind = 0
        if is_outdated and releases:
            try:
                installed_idx = releases.index(installed) if installed in releases else -1
                latest_idx = releases.index(latest) if latest in releases else len(releases)
                versions_behind = max(0, latest_idx - installed_idx)
            except (ValueError, IndexError):
                versions_behind = 1 if is_outdated else 0

        # Get release date
        release_date = None
        if latest in pypi_data.get("releases", {}):
            release_info = pypi_data["releases"][latest]
            if release_info:
                upload_time = release_info[0].get("upload_time_iso_8601")
                if upload_time:
                    release_date = datetime.fromisoformat(upload_time.replace("Z", "+00:00"))

        return VersionInfo(
            package_name=package,
            installed_version=installed,
            latest_version=latest,
            is_outdated=is_outdated,
            versions_behind=versions_behind,
            upgrade_risk=risk,
            release_date=release_date,
            changelog_url=pypi_data.get("info", {}).get("project_urls", {}).get("Changelog"),
            breaking_changes=breaking,
        )

    def check_all_packages(self) -> list[VersionInfo]:
        """Check all monitored packages in parallel."""
        results = []

        with ThreadPoolExecutor(max_workers=5) as executor:
            futures = {
                executor.submit(self.check_package, pkg): pkg for pkg in self.MONITORED_PACKAGES
            }

            for future in as_completed(futures):
                pkg = futures[future]
                try:
                    result = future.result()
                    if result:
                        results.append(result)
                except Exception as e:
                    logger.error(f"Error checking package {pkg}: {e}")

        return sorted(
            results,
            key=lambda x: (
                x.upgrade_risk != UpgradeRisk.CRITICAL,
                x.upgrade_risk != UpgradeRisk.HIGH,
                not x.is_outdated,
                x.package_name,
            ),
        )

    def check_stripe_health(self) -> IntegrationHealth:
        """Check Stripe API health."""
        from src.config.settings import get_settings

        settings = get_settings()

        if not settings.stripe_api_key:
            return IntegrationHealth(
                name="Stripe",
                status=IntegrationStatus.NOT_CONFIGURED,
                message="STRIPE_API_KEY not set",
            )

        try:
            import stripe

            stripe.api_key = settings.stripe_api_key

            start = datetime.now(UTC)
            # Simple API call to verify connectivity
            stripe.Balance.retrieve()
            response_time = (datetime.now(UTC) - start).total_seconds() * 1000

            return IntegrationHealth(
                name="Stripe",
                status=IntegrationStatus.HEALTHY,
                response_time_ms=response_time,
                api_version=stripe.api_version,
                message="Connected successfully",
            )
        except stripe.error.AuthenticationError:
            return IntegrationHealth(
                name="Stripe", status=IntegrationStatus.UNAVAILABLE, message="Invalid API key"
            )
        except stripe.error.StripeError as e:
            return IntegrationHealth(
                name="Stripe", status=IntegrationStatus.DEGRADED, message=str(e)
            )
        except Exception as e:
            return IntegrationHealth(
                name="Stripe", status=IntegrationStatus.UNAVAILABLE, message=str(e)
            )

    def check_polygon_health(self) -> IntegrationHealth:
        """Check Polygon.io API health."""
        from src.config.settings import get_settings

        settings = get_settings()

        if not settings.polygon_api_key:
            return IntegrationHealth(
                name="Polygon",
                status=IntegrationStatus.NOT_CONFIGURED,
                message="POLYGON_API_KEY not set",
            )

        try:
            from src.services.polygon_client import get_polygon_client

            start = datetime.now(UTC)
            client = get_polygon_client()
            overview = client.get_ticker_overview("AAPL")
            response_time = (datetime.now(UTC) - start).total_seconds() * 1000

            if overview and overview.get("name"):
                return IntegrationHealth(
                    name="Polygon",
                    status=IntegrationStatus.HEALTHY,
                    response_time_ms=response_time,
                    message=f"OK — {overview['name']}",
                )
            return IntegrationHealth(
                name="Polygon",
                status=IntegrationStatus.DEGRADED,
                response_time_ms=response_time,
                message="Response received but no data",
            )
        except Exception as e:
            return IntegrationHealth(
                name="Polygon", status=IntegrationStatus.UNAVAILABLE, message=str(e)
            )

    def check_tiingo_health(self) -> IntegrationHealth:
        """Check Tiingo API health."""
        from src.config.settings import get_settings

        settings = get_settings()

        if not settings.tiingo_api_token:
            return IntegrationHealth(
                name="Tiingo",
                status=IntegrationStatus.NOT_CONFIGURED,
                message="TIINGO_API_TOKEN not set",
            )

        try:
            from src.services.tiingo_client import get_tiingo_client

            start = datetime.now(UTC)
            client = get_tiingo_client()
            meta = client.get_ticker_meta("AAPL")
            response_time = (datetime.now(UTC) - start).total_seconds() * 1000

            if meta and meta.get("name"):
                return IntegrationHealth(
                    name="Tiingo",
                    status=IntegrationStatus.HEALTHY,
                    response_time_ms=response_time,
                    message=f"OK — {meta['name']}",
                )
            return IntegrationHealth(
                name="Tiingo",
                status=IntegrationStatus.DEGRADED,
                response_time_ms=response_time,
                message="Response received but no data",
            )
        except Exception as e:
            return IntegrationHealth(
                name="Tiingo", status=IntegrationStatus.UNAVAILABLE, message=str(e)
            )

    def check_anthropic_health(self) -> IntegrationHealth:
        """Check Anthropic (Claude) API health."""
        from src.config.settings import get_settings

        settings = get_settings()

        if not settings.anthropic_api_key:
            return IntegrationHealth(
                name="Anthropic (Claude)",
                status=IntegrationStatus.NOT_CONFIGURED,
                message="ANTHROPIC_API_KEY not set",
            )

        try:
            import anthropic

            start = datetime.now(UTC)
            client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
            # Count tokens as a lightweight API check
            client.count_tokens("Test")
            response_time = (datetime.now(UTC) - start).total_seconds() * 1000

            return IntegrationHealth(
                name="Anthropic (Claude)",
                status=IntegrationStatus.HEALTHY,
                response_time_ms=response_time,
                message="Connected successfully",
            )
        except anthropic.AuthenticationError:
            return IntegrationHealth(
                name="Anthropic (Claude)",
                status=IntegrationStatus.UNAVAILABLE,
                message="Invalid API key",
            )
        except Exception as e:
            return IntegrationHealth(
                name="Anthropic (Claude)", status=IntegrationStatus.DEGRADED, message=str(e)
            )

    def check_yfinance_health(self) -> IntegrationHealth:
        """Check Yahoo Finance API health."""
        try:
            import yfinance as yf

            start = datetime.now(UTC)
            # Quick market status check
            ticker = yf.Ticker("AAPL")
            info = ticker.fast_info
            response_time = (datetime.now(UTC) - start).total_seconds() * 1000

            if info.last_price:
                return IntegrationHealth(
                    name="Yahoo Finance",
                    status=IntegrationStatus.HEALTHY,
                    response_time_ms=response_time,
                    message=f"AAPL: ${info.last_price:.2f}",
                )
            else:
                return IntegrationHealth(
                    name="Yahoo Finance",
                    status=IntegrationStatus.DEGRADED,
                    response_time_ms=response_time,
                    message="Data returned but may be stale",
                )
        except Exception as e:
            return IntegrationHealth(
                name="Yahoo Finance", status=IntegrationStatus.UNAVAILABLE, message=str(e)
            )

    def check_all_integrations(self) -> list[IntegrationHealth]:
        """Check all integration health statuses."""
        checks = [
            self.check_stripe_health,
            self.check_polygon_health,
            self.check_tiingo_health,
            self.check_anthropic_health,
            self.check_yfinance_health,
        ]

        results = []
        for check in checks:
            try:
                results.append(check())
            except Exception as e:
                logger.error(f"Error in health check {check.__name__}: {e}")

        return results

    def generate_report(self) -> IntegrationReport:
        """Generate comprehensive integration monitoring report."""
        packages = self.check_all_packages()
        integrations = self.check_all_integrations()

        # Generate recommendations
        recommendations = []
        critical_updates = 0
        total_outdated = 0

        for pkg in packages:
            if pkg.is_outdated:
                total_outdated += 1

                if pkg.upgrade_risk == UpgradeRisk.CRITICAL:
                    critical_updates += 1
                    recommendations.append(
                        f"🚨 CRITICAL: Upgrade {pkg.package_name} from {pkg.installed_version} "
                        f"to {pkg.latest_version} (security update)"
                    )
                elif pkg.upgrade_risk == UpgradeRisk.HIGH:
                    recommendations.append(
                        f"⚠️ Major upgrade available: {pkg.package_name} "
                        f"{pkg.installed_version} → {pkg.latest_version}. "
                        f"Review breaking changes before upgrading."
                    )
                elif pkg.versions_behind > 5:
                    recommendations.append(
                        f"📦 {pkg.package_name} is {pkg.versions_behind} versions behind. "
                        f"Consider updating to {pkg.latest_version}."
                    )

        for integration in integrations:
            if integration.status == IntegrationStatus.NOT_CONFIGURED:
                recommendations.append(
                    f"⚙️ {integration.name}: Not configured. Set required environment variables."
                )
            elif integration.status == IntegrationStatus.UNAVAILABLE:
                recommendations.append(
                    f"❌ {integration.name}: Unavailable - {integration.message}"
                )
            elif integration.status == IntegrationStatus.DEGRADED:
                recommendations.append(
                    f"⚡ {integration.name}: Degraded performance - {integration.message}"
                )

        return IntegrationReport(
            generated_at=datetime.now(UTC),
            packages=packages,
            integrations=integrations,
            recommendations=recommendations,
            critical_updates=critical_updates,
            total_outdated=total_outdated,
        )

    def to_dict(self, report: IntegrationReport) -> dict[str, Any]:
        """Convert report to dictionary for JSON serialization."""
        return {
            "generated_at": report.generated_at.isoformat(),
            "summary": {
                "total_packages_monitored": len(report.packages),
                "outdated_packages": report.total_outdated,
                "critical_updates": report.critical_updates,
                "integrations_healthy": sum(
                    1 for i in report.integrations if i.status == IntegrationStatus.HEALTHY
                ),
                "integrations_total": len(report.integrations),
            },
            "packages": [
                {
                    "name": p.package_name,
                    "installed": p.installed_version,
                    "latest": p.latest_version,
                    "outdated": p.is_outdated,
                    "versions_behind": p.versions_behind,
                    "risk": p.upgrade_risk.value,
                    "breaking_changes": p.breaking_changes,
                    "changelog_url": p.changelog_url,
                }
                for p in report.packages
            ],
            "integrations": [
                {
                    "name": i.name,
                    "status": i.status.value,
                    "response_time_ms": i.response_time_ms,
                    "message": i.message,
                    "last_checked": i.last_checked.isoformat(),
                }
                for i in report.integrations
            ],
            "recommendations": report.recommendations,
        }


# Singleton instance
_monitor: IntegrationMonitor | None = None


def get_integration_monitor() -> IntegrationMonitor:
    """Get or create the integration monitor singleton."""
    global _monitor
    if _monitor is None:
        _monitor = IntegrationMonitor()
    return _monitor


if __name__ == "__main__":
    # CLI interface for testing

    logging.basicConfig(level=logging.INFO)

    monitor = get_integration_monitor()
    report = monitor.generate_report()

    logger.info("=" * 60)
    logger.info("INTEGRATION MONITORING REPORT")
    logger.info("=" * 60)
    logger.info("Generated: %s", report.generated_at.isoformat())
    logger.info("Outdated packages: %d", report.total_outdated)
    logger.info("Critical updates: %d", report.critical_updates)

    logger.info("--- Package Versions ---")
    for pkg in report.packages:
        status = "OK" if not pkg.is_outdated else "OUTDATED"
        risk = f"[{pkg.upgrade_risk.value.upper()}]" if pkg.is_outdated else ""
        logger.info(
            "[%s] %s: %s -> %s %s",
            status,
            pkg.package_name,
            pkg.installed_version,
            pkg.latest_version,
            risk,
        )

    logger.info("--- Integration Health ---")
    for integration in report.integrations:
        latency = f" ({integration.response_time_ms:.0f}ms)" if integration.response_time_ms else ""
        logger.info(
            "[%s] %s: %s%s",
            integration.status.value.upper(),
            integration.name,
            integration.status.value,
            latency,
        )

    if report.recommendations:
        logger.info("--- Recommendations ---")
        for rec in report.recommendations:
            logger.info("  - %s", rec)
