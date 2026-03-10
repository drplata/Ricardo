<!-- Part of Requirements Specification v5.3.0 -->
<!-- See [Index](README.md) for full table of contents -->

## Appendix C: File Structure

```
robo-advisor/
├── src/
│   ├── main.py                    # Application entry point
│   ├── agents/
│   │   ├── __init__.py
│   │   ├── base.py                # BaseAgent abstract class
│   │   ├── director.py            # Director orchestrator
│   │   ├── asset_finder.py        # Stock screening
│   │   ├── fundamental_analyst.py # Valuation analysis
│   │   ├── technical_analyst.py   # Technical signals
│   │   ├── sentiment_scout.py     # News sentiment
│   │   └── risk_manager.py        # Risk assessment
│   ├── tools/
│   │   ├── __init__.py
│   │   ├── data_fetcher.py        # yfinance wrapper
│   │   ├── financial_ratios.py    # 25+ ratios
│   │   ├── valuation_models.py    # Model implementations
│   │   ├── technical_indicators.py # 15+ indicators
│   │   ├── sentiment_analyzer.py  # NLP pipeline
│   │   └── search_tools.py        # Web search
│   ├── models/
│   │   ├── __init__.py
│   │   ├── dcf_model.py
│   │   ├── ddm_model.py
│   │   ├── comparable_analysis.py
│   │   ├── residual_income.py
│   │   └── monte_carlo.py
│   ├── core/
│   │   ├── __init__.py
│   │   ├── blackboard.py          # Shared state
│   │   ├── portfolio_optimizer.py # Optimization
│   │   └── risk_metrics.py        # Risk calculations
│   ├── types/
│   │   ├── __init__.py
│   │   ├── agents.py              # Agent protocols
│   │   ├── portfolio.py           # Portfolio types
│   │   └── analysis.py            # Analysis results
│   ├── database/
│   │   ├── __init__.py
│   │   ├── connection.py          # DB connection
│   │   └── models.py              # SQLAlchemy models
│   ├── config/
│   │   ├── __init__.py
│   │   ├── settings.py            # Configuration
│   │   └── constants.py           # Constants
│   └── utils/
│       ├── __init__.py
│       ├── logger.py              # Logging setup
│       ├── validators.py          # Input validation
│       └── formatters.py          # Output formatting
├── app/
│   ├── __init__.py
│   ├── streamlit_app.py           # Main Streamlit app
│   ├── components/
│   │   ├── __init__.py
│   │   ├── sidebar.py
│   │   ├── charts.py
│   │   ├── tables.py
│   │   └── status_display.py
│   └── pages/
│       ├── __init__.py
│       ├── dashboard.py
│       ├── portfolio.py
│       └── analysis.py
├── tests/
│   ├── __init__.py
│   ├── conftest.py
│   ├── test_agents/
│   ├── test_models/
│   └── test_tools/
├── data/
│   ├── mock_data.py
│   ├── universes/
│   │   ├── sp100.json
│   │   ├── sp500.json
│   │   └── nasdaq100.json
│   └── schemas/
│       └── portfolio_schema.json
├── docs/
│   ├── architecture.md
│   ├── valuation_models.md
│   ├── financial_ratios.md
│   └── api_reference.md
├── scripts/
│   ├── setup_db.py
│   └── seed_data.py
├── requirements.txt
├── pyproject.toml
├── Dockerfile
├── docker-compose.yml
└── README.md
```

---

