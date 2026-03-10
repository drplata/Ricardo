# Robo-Advisor Codespace Setup

After your Codespace starts:

## 1. Set up environment variables
Create a `.env` file with your API keys:
```bash
cp .env.example .env
# Then edit .env with your actual keys
```

## 2. Initialize the database
```bash
python scripts/setup_db.py
python scripts/seed_strategies.py
```

## 3. Run the app
```bash
uvicorn src.api.main:app --host 0.0.0.0 --port 8000 --reload
```

## Required Environment Variables
- `ANTHROPIC_API_KEY` - For AI analysis
- `FMP_API_KEY` - Financial Modeling Prep
- `ALPACA_API_KEY` / `ALPACA_SECRET_KEY` - Trading (paper)
- `STRIPE_API_KEY` - Billing (optional)
