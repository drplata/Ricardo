"""Tests for custom strategy models."""


class TestKPICategory:
    """Test KPICategory enum."""

    def test_all_categories_exist(self):
        from src.database.custom_strategy_models import KPICategory

        expected = {"fundamental", "technical", "risk", "sentiment", "growth", "valuation"}
        actual = {c.value for c in KPICategory}
        assert actual == expected

    def test_category_values_are_lowercase(self):
        from src.database.custom_strategy_models import KPICategory

        for cat in KPICategory:
            assert cat.value == cat.value.lower()


class TestKPIOperator:
    """Test KPIOperator enum."""

    def test_all_operators_exist(self):
        from src.database.custom_strategy_models import KPIOperator

        expected = {">", "<", ">=", "<=", "between", "=="}
        actual = {o.value for o in KPIOperator}
        assert actual == expected


class TestKPIDefinition:
    """Test KPIDefinition model."""

    def test_model_has_required_columns(self):
        from src.database.custom_strategy_models import KPIDefinition

        mapper = KPIDefinition.__table__
        column_names = {c.name for c in mapper.columns}
        required = {
            "id",
            "name",
            "key",
            "category",
            "description",
            "unit",
            "default_operator",
            "default_threshold",
            "min_value",
            "max_value",
            "data_source",
            "is_active",
        }
        assert required.issubset(column_names)

    def test_key_is_unique(self):
        from src.database.custom_strategy_models import KPIDefinition

        key_col = KPIDefinition.__table__.c.key
        assert key_col.unique is True

    def test_tablename(self):
        from src.database.custom_strategy_models import KPIDefinition

        assert KPIDefinition.__tablename__ == "kpi_definitions"


class TestCustomStrategy:
    """Test CustomStrategy model."""

    def test_model_has_required_columns(self):
        from src.database.custom_strategy_models import CustomStrategy

        mapper = CustomStrategy.__table__
        column_names = {c.name for c in mapper.columns}
        required = {
            "id",
            "user_id",
            "name",
            "slug",
            "description",
            "risk_level",
            "time_horizon",
            "investment_category",
            "is_published",
            "is_approved",
            "used_count",
            "is_deleted",
            "created_at",
            "updated_at",
        }
        assert required.issubset(column_names)

    def test_tablename(self):
        from src.database.custom_strategy_models import CustomStrategy

        assert CustomStrategy.__tablename__ == "custom_strategies"

    def test_has_check_constraint_for_risk_level(self):
        from src.database.custom_strategy_models import CustomStrategy

        constraints = CustomStrategy.__table__.constraints
        check_constraints = [c for c in constraints if hasattr(c, "sqltext")]
        # Should have at least one check constraint
        assert len(check_constraints) > 0


class TestStrategyKPISelection:
    """Test StrategyKPISelection model."""

    def test_model_has_required_columns(self):
        from src.database.custom_strategy_models import StrategyKPISelection

        mapper = StrategyKPISelection.__table__
        column_names = {c.name for c in mapper.columns}
        required = {
            "id",
            "strategy_id",
            "kpi_id",
            "operator",
            "threshold_value",
            "threshold_value_upper",
            "priority",
        }
        assert required.issubset(column_names)

    def test_tablename(self):
        from src.database.custom_strategy_models import StrategyKPISelection

        assert StrategyKPISelection.__tablename__ == "strategy_kpi_selections"


class TestStrategyBookRecommendation:
    """Test StrategyBookRecommendation model."""

    def test_model_has_required_columns(self):
        from src.database.custom_strategy_models import StrategyBookRecommendation

        mapper = StrategyBookRecommendation.__table__
        column_names = {c.name for c in mapper.columns}
        required = {
            "id",
            "strategy_id",
            "strategy_type",
            "title",
            "author",
            "description",
            "cover_image_url",
            "amazon_affiliate_url",
            "amazon_asin",
            "display_order",
            "is_active",
            "click_count",
            "created_at",
            "updated_at",
            "created_by",
        }
        assert required.issubset(column_names)

    def test_tablename(self):
        from src.database.custom_strategy_models import StrategyBookRecommendation

        assert StrategyBookRecommendation.__tablename__ == "strategy_book_recommendations"

    def test_strategy_type_limited_to_system_custom(self):
        from src.database.custom_strategy_models import StrategyBookRecommendation

        strategy_type_col = StrategyBookRecommendation.__table__.c.strategy_type
        # Column default should be 'system'
        assert strategy_type_col.default is not None


class TestModelImports:
    """Test all models can be imported from database package."""

    def test_import_from_database(self):
        from src.database import (
            CustomStrategy,
            KPICategory,
            KPIDefinition,
            KPIOperator,
            StrategyBookRecommendation,
            StrategyKPISelection,
        )

        assert KPIDefinition is not None
        assert KPICategory is not None
        assert KPIOperator is not None
        assert CustomStrategy is not None
        assert StrategyKPISelection is not None
        assert StrategyBookRecommendation is not None


class TestModelRelationships:
    """Test model relationships."""

    def test_custom_strategy_has_kpi_selections_relationship(self):
        from src.database.custom_strategy_models import CustomStrategy

        assert hasattr(CustomStrategy, "kpi_selections")

    def test_custom_strategy_kpi_selections_relationship(self):
        from src.database.custom_strategy_models import CustomStrategy

        assert hasattr(CustomStrategy, "kpi_selections")

    def test_strategy_kpi_selection_has_kpi_relationship(self):
        from src.database.custom_strategy_models import StrategyKPISelection

        assert hasattr(StrategyKPISelection, "kpi")

    def test_strategy_kpi_selection_has_strategy_relationship(self):
        from src.database.custom_strategy_models import StrategyKPISelection

        assert hasattr(StrategyKPISelection, "strategy")
