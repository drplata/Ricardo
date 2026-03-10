# mock_data.py

# Use this when testing UI layout
MOCK_PORTFOLIO = [
    {"ticker": "NVDA", "price": 120.5, "score": 9.5, "reason": "High Growth"},
    {"ticker": "TSLA", "price": 240.2, "score": 4.2, "reason": "Volatility Risk"},
]


def get_mock_analysis(ticker):
    import time

    time.sleep(1.5)  # Simulate "Thinking"
    return {"intrinsic_value": 150, "verdict": "BUY"}
