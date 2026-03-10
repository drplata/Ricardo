"""Tests for custom strategies API routes."""

import pytest


class TestCustomStrategiesRouterImport:
    """Test custom strategies router can be imported."""

    def test_import_router(self):
        from src.api.routes.custom_strategies import router

        assert router is not None

    def test_router_has_routes(self):
        from src.api.routes.custom_strategies import router

        routes = [r.path for r in router.routes]
        assert len(routes) > 0

    def test_kpi_list_route_exists(self):
        from src.api.routes.custom_strategies import router

        paths = [r.path for r in router.routes if hasattr(r, "path")]
        assert "/kpis" in paths

    def test_custom_strategy_routes_exist(self):
        from src.api.routes.custom_strategies import router

        paths = [r.path for r in router.routes if hasattr(r, "path")]
        assert "/strategies/custom" in paths

    def test_community_route_exists(self):
        from src.api.routes.custom_strategies import router

        paths = [r.path for r in router.routes if hasattr(r, "path")]
        assert "/strategies/community" in paths


class TestBookRecommendationsRouterImport:
    """Test book recommendations router can be imported."""

    def test_import_router(self):
        from src.api.routes.book_recommendations import router

        assert router is not None

    def test_router_has_routes(self):
        from src.api.routes.book_recommendations import router

        routes = [r.path for r in router.routes]
        assert len(routes) > 0

    def test_get_books_route_exists(self):
        from src.api.routes.book_recommendations import router

        paths = [r.path for r in router.routes if hasattr(r, "path")]
        assert "/strategies/{strategy_id}/books" in paths

    def test_click_tracking_route_exists(self):
        from src.api.routes.book_recommendations import router

        paths = [r.path for r in router.routes if hasattr(r, "path")]
        assert "/strategies/{strategy_id}/books/{book_id}/click" in paths

    def test_admin_routes_exist(self):
        from src.api.routes.book_recommendations import router

        paths = [r.path for r in router.routes if hasattr(r, "path")]
        assert "/admin/strategies/{strategy_id}/books" in paths


class TestCustomStrategySchemas:
    """Test Pydantic schemas for custom strategies."""

    def test_kpi_selection_schema(self):
        from src.api.routes.custom_strategies import KPISelectionIn

        data = KPISelectionIn(kpi_id=1, operator=">", threshold_value=15.0, priority=1)
        assert data.kpi_id == 1
        assert data.operator == ">"
        assert data.threshold_value == 15.0
        assert data.priority == 1

    def test_custom_strategy_create_schema(self):
        from src.api.routes.custom_strategies import CustomStrategyCreate, KPISelectionIn

        data = CustomStrategyCreate(
            name="Test Strategy",
            description="A test strategy",
            risk_level=5,
            time_horizon="long",
            investment_category="value",
            kpi_selections=[
                KPISelectionIn(kpi_id=1, operator=">", threshold_value=15.0, priority=1)
            ],
        )
        assert data.name == "Test Strategy"
        assert data.risk_level == 5
        assert len(data.kpi_selections) == 1

    def test_custom_strategy_create_validates_risk_level(self):
        from src.api.routes.custom_strategies import CustomStrategyCreate

        with pytest.raises(Exception):
            CustomStrategyCreate(
                name="Test",
                description="Test",
                risk_level=11,  # > 10
                time_horizon="long_term",
                investment_category="value",
                kpi_selections=[],
            )

    def test_custom_strategy_create_validates_kpi_limit(self):
        from src.api.routes.custom_strategies import CustomStrategyCreate, KPISelectionIn

        with pytest.raises(Exception):
            CustomStrategyCreate(
                name="Test",
                description="Test",
                risk_level=5,
                time_horizon="long_term",
                investment_category="value",
                kpi_selections=[
                    KPISelectionIn(kpi_id=i, operator=">", threshold_value=1.0, priority=i)
                    for i in range(1, 6)  # 5 KPIs, max is 4
                ],
            )


class TestRouterRegistration:
    """Test routers are registered in main app."""

    def test_routers_in_routes_init(self):
        from src.api.routes import book_recommendations_router, custom_strategies_router

        assert custom_strategies_router is not None
        assert book_recommendations_router is not None

    def test_app_includes_routers(self):
        from src.api.main import app

        routes = [r.path for r in app.routes if hasattr(r, "path")]
        # Check that the API prefix + custom routes are present
        kpi_routes = [r for r in routes if "kpi" in r.lower()]
        book_routes = [r for r in routes if "book" in r.lower()]
        assert len(kpi_routes) > 0, f"No KPI routes found. Routes: {routes}"
        assert len(book_routes) > 0, f"No book routes found. Routes: {routes}"
