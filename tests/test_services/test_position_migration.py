"""
Tests for the JSON-to-relational position migration script.

Covers:
- migrate_all() dry-run mode
- migrate_all() execute mode
- Single portfolio targeting (--portfolio-id)
- Error handling and rollback per portfolio
- Integration with PositionService.migrate_json_to_relational()
"""

import os
import sys
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))


class TestMigrateAllDryRun:
    """Tests for migrate_all() in dry-run mode."""

    def test_dry_run_logs_but_does_not_commit(self):
        """Should log position counts without writing to DB."""
        from scripts.migrate_json_positions import migrate_all

        mock_portfolio = MagicMock()
        mock_portfolio.id = 1
        mock_portfolio.portfolio_name = "Test Portfolio"
        mock_portfolio.positions = {
            "AAPL": {"quantity": 10, "entry_price": 150.0},
            "MSFT": {"quantity": 5, "entry_price": 300.0},
        }

        mock_session = MagicMock()
        mock_session.query.return_value.filter.return_value.all.return_value = [mock_portfolio]

        with patch("scripts.migrate_json_positions.SessionLocal", return_value=mock_session):
            migrate_all(dry_run=True)

        mock_session.commit.assert_not_called()
        mock_session.close.assert_called_once()

    def test_dry_run_skips_empty_positions(self):
        """Should skip portfolios with empty positions dict."""
        from scripts.migrate_json_positions import migrate_all

        mock_portfolio = MagicMock()
        mock_portfolio.id = 1
        mock_portfolio.portfolio_name = "Empty Portfolio"
        mock_portfolio.positions = {}

        mock_session = MagicMock()
        mock_session.query.return_value.filter.return_value.all.return_value = [mock_portfolio]

        with patch("scripts.migrate_json_positions.SessionLocal", return_value=mock_session):
            migrate_all(dry_run=True)

        mock_session.commit.assert_not_called()


class TestMigrateAllExecute:
    """Tests for migrate_all() in execute mode."""

    def test_execute_commits_on_success(self):
        """Should commit after successful migration."""
        from scripts.migrate_json_positions import migrate_all

        mock_portfolio = MagicMock()
        mock_portfolio.id = 1
        mock_portfolio.portfolio_name = "Test Portfolio"
        mock_portfolio.positions = {
            "AAPL": {"quantity": 10, "entry_price": 150.0},
        }

        mock_session = MagicMock()
        mock_session.query.return_value.filter.return_value.all.return_value = [mock_portfolio]

        with (
            patch("scripts.migrate_json_positions.SessionLocal", return_value=mock_session),
            patch(
                "scripts.migrate_json_positions.PositionService.migrate_json_to_relational",
                return_value=1,
            ),
        ):
            migrate_all(dry_run=False)

        mock_session.commit.assert_called_once()

    def test_execute_with_portfolio_id_filter(self):
        """Should filter to specific portfolio when --portfolio-id is given."""
        from scripts.migrate_json_positions import migrate_all

        mock_portfolio = MagicMock()
        mock_portfolio.id = 42
        mock_portfolio.portfolio_name = "Specific"
        mock_portfolio.positions = {"AAPL": {"quantity": 5, "entry_price": 100.0}}

        mock_session = MagicMock()
        mock_query = mock_session.query.return_value.filter.return_value
        mock_query.filter.return_value.all.return_value = [mock_portfolio]

        with (
            patch("scripts.migrate_json_positions.SessionLocal", return_value=mock_session),
            patch(
                "scripts.migrate_json_positions.PositionService.migrate_json_to_relational",
                return_value=1,
            ),
        ):
            migrate_all(dry_run=False, portfolio_id=42)

        mock_session.commit.assert_called_once()

    def test_execute_rolls_back_on_error(self):
        """Should rollback and continue on per-portfolio errors."""
        from scripts.migrate_json_positions import migrate_all

        good_portfolio = MagicMock()
        good_portfolio.id = 1
        good_portfolio.portfolio_name = "Good"
        good_portfolio.positions = {"AAPL": {"quantity": 10, "entry_price": 150.0}}

        bad_portfolio = MagicMock()
        bad_portfolio.id = 2
        bad_portfolio.portfolio_name = "Bad"
        bad_portfolio.positions = {"MSFT": {"quantity": 5, "entry_price": 300.0}}

        mock_session = MagicMock()
        mock_session.query.return_value.filter.return_value.all.return_value = [
            bad_portfolio,
            good_portfolio,
        ]

        def side_effect(db, portfolio):
            if portfolio.id == 2:
                raise Exception("DB constraint violation")
            return 1

        with (
            patch("scripts.migrate_json_positions.SessionLocal", return_value=mock_session),
            patch(
                "scripts.migrate_json_positions.PositionService.migrate_json_to_relational",
                side_effect=side_effect,
            ),
        ):
            migrate_all(dry_run=False)

        # Should rollback on error but still commit overall
        mock_session.rollback.assert_called_once()
        mock_session.commit.assert_called_once()

    def test_execute_positions_not_dict(self):
        """Should handle positions that aren't a dict (e.g. list or string)."""
        from scripts.migrate_json_positions import migrate_all

        mock_portfolio = MagicMock()
        mock_portfolio.id = 1
        mock_portfolio.portfolio_name = "Non-dict"
        mock_portfolio.positions = "not a dict"

        mock_session = MagicMock()
        mock_session.query.return_value.filter.return_value.all.return_value = [mock_portfolio]

        with patch("scripts.migrate_json_positions.SessionLocal", return_value=mock_session):
            # Should not crash — positions not isinstance(dict) → empty
            migrate_all(dry_run=True)

        mock_session.commit.assert_not_called()


class TestMigrateAllSession:
    """Tests for session management in migrate_all()."""

    def test_always_closes_session(self):
        """Should close session even if an exception occurs."""
        from scripts.migrate_json_positions import migrate_all

        mock_session = MagicMock()
        mock_session.query.side_effect = Exception("Connection failed")

        with (
            patch("scripts.migrate_json_positions.SessionLocal", return_value=mock_session),
            pytest.raises(Exception, match="Connection failed"),
        ):
            migrate_all(dry_run=True)

        mock_session.close.assert_called_once()
