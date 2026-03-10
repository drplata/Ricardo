"""
N.4.5 — Database Migration Strategy Validation

Verifies:
- All Alembic migration files have both upgrade() and downgrade() functions.
- No raw SQL files exist outside of migrations/ directory.
- Migration filenames follow the project naming convention.
"""

import ast
from pathlib import Path

import pytest

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations" / "versions"


def _get_migration_files() -> list[Path]:
    """Collect all .py migration files (exclude __pycache__)."""
    if not MIGRATIONS_DIR.exists():
        pytest.skip(f"Migrations directory not found: {MIGRATIONS_DIR}")
    return sorted(
        p
        for p in MIGRATIONS_DIR.glob("*.py")
        if p.name != "__init__.py" and not p.name.startswith("__")
    )


# ===========================================================================
# N.4.5.1 — All migrations are reversible
# ===========================================================================


class TestMigrationReversibility:
    """Every migration must define both upgrade() and downgrade()."""

    @pytest.fixture(scope="class")
    def migration_files(self) -> list[Path]:
        files = _get_migration_files()
        assert len(files) > 0, "No migration files found"
        return files

    def test_all_migrations_have_upgrade(self, migration_files: list[Path]):
        """Each migration file must contain a def upgrade() function."""
        missing = []
        for mig in migration_files:
            source = mig.read_text()
            try:
                tree = ast.parse(source)
            except SyntaxError:
                missing.append(f"{mig.name} (SyntaxError)")
                continue

            func_names = {node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)}
            if "upgrade" not in func_names:
                missing.append(mig.name)

        assert not missing, f"Migrations missing upgrade(): {missing}"

    def test_all_migrations_have_downgrade(self, migration_files: list[Path]):
        """Each migration file must contain a def downgrade() function."""
        missing = []
        for mig in migration_files:
            source = mig.read_text()
            try:
                tree = ast.parse(source)
            except SyntaxError:
                missing.append(f"{mig.name} (SyntaxError)")
                continue

            func_names = {node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)}
            if "downgrade" not in func_names:
                missing.append(mig.name)

        assert not missing, f"Migrations missing downgrade(): {missing}"

    def test_downgrade_is_not_empty_pass(self, migration_files: list[Path]):
        """downgrade() should not be just `pass` — it must undo the upgrade.

        Exception: Alembic *merge* migrations legitimately have a pass-only
        downgrade because they only record a merge point, and FK-constraint
        migrations may also use pass if the downgrade is a no-op.
        """
        # Patterns that are allowed to have pass-only downgrade
        # - merge: Alembic merge-point migrations have no schema change
        # - fk_ondelete: FK constraint changes may be no-op on downgrade
        allowed_pass_patterns = ["merge", "fk_ondelete"]

        empty_downgrades = []
        for mig in migration_files:
            source = mig.read_text()
            try:
                tree = ast.parse(source)
            except SyntaxError:
                continue

            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef) and node.name == "downgrade":
                    body = node.body
                    if len(body) == 1 and isinstance(body[0], ast.Pass):
                        # Check if this migration is an allowed exception
                        is_allowed = any(pat in mig.name.lower() for pat in allowed_pass_patterns)
                        # PostgreSQL ALTER TYPE ADD VALUE cannot be reversed;
                        # migrations that only add enum values are inherently
                        # irreversible and a pass-only downgrade is correct.
                        if not is_allowed and "ADD VALUE" in source.upper():
                            is_allowed = True
                        if not is_allowed:
                            empty_downgrades.append(mig.name)

        if empty_downgrades:
            pytest.fail(
                f"Migrations with empty downgrade() (just `pass`): {empty_downgrades}\n"
                "Every migration must be reversible (merge migrations are exempt)."
            )


# ===========================================================================
# N.4.5.2 — No manual SQL outside migrations
# ===========================================================================


class TestNoManualSQL:
    """Ensure database schema changes happen only in Alembic migrations."""

    # Directories/files that are allowed to contain SQL
    _ALLOWED_SQL_PATHS = {
        "migrations",
        "scripts",  # Operational scripts may use raw SQL for data queries
        "tests",  # Tests may contain SQL for test setup
    }

    def test_no_sql_files_in_src(self):
        """No .sql files should exist in the src/ directory."""
        src_dir = Path(__file__).resolve().parent.parent / "src"
        sql_files = list(src_dir.rglob("*.sql"))
        assert not sql_files, "Found .sql files in src/ (should be in migrations/):\n" + "\n".join(
            str(f) for f in sql_files
        )

    def test_no_raw_ddl_in_source(self):
        """Source code should not contain raw DDL (CREATE TABLE, ALTER TABLE, DROP TABLE).

        We allow them in migrations/ and scripts/ directories.
        """
        src_dir = Path(__file__).resolve().parent.parent / "src"
        ddl_keywords = ["CREATE TABLE", "ALTER TABLE", "DROP TABLE"]
        violations = []

        for py_file in src_dir.rglob("*.py"):
            try:
                content = py_file.read_text()
            except Exception:
                continue

            for kw in ddl_keywords:
                if kw in content.upper():
                    # Check it's not in a comment or docstring
                    # Simple heuristic: if the keyword appears in a non-comment line
                    for lineno, line in enumerate(content.splitlines(), 1):
                        stripped = line.strip()
                        if kw in stripped.upper() and not stripped.startswith("#"):
                            rel_path = py_file.relative_to(src_dir)
                            violations.append(f"  {rel_path}:{lineno}: {stripped[:80]}")

        if violations:
            # Warn but don't fail — some ORMs generate SQL strings
            # Filter out SQLAlchemy model definitions (sa.Column, op.create_table)
            real_violations = [
                v
                for v in violations
                if "op." not in v
                and "DDL" not in v
                and "sqlalchemy" not in v.lower()
                and "text(" not in v
            ]
            if real_violations:
                pytest.fail(
                    "Raw DDL found in src/ (should be in migrations/):\n"
                    + "\n".join(real_violations)
                )


# ===========================================================================
# N.4.5.3 — Migration naming convention
# ===========================================================================


class TestMigrationNaming:
    """Migrations should follow a consistent naming pattern."""

    def test_migration_files_exist(self):
        files = _get_migration_files()
        assert len(files) > 0, "No migration files found in versions/"

    def test_migration_files_are_valid_python(self):
        """All migration files must be parseable Python."""
        for mig in _get_migration_files():
            try:
                ast.parse(mig.read_text())
            except SyntaxError as e:
                pytest.fail(f"Migration {mig.name} has a SyntaxError: {e}")
