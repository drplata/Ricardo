from typing import Any


class Portfolio:
    def __init__(self, initial_capital: float, risk_tolerance: int):
        self.initial_capital = initial_capital
        self.risk_tolerance = risk_tolerance
        self.assets: list[dict[str, Any]] = []

    def add_asset(self, ticker: str, quantity: int, purchase_price: float):
        asset = {
            "ticker": ticker,
            "quantity": quantity,
            "purchase_price": purchase_price,
            "current_price": None,  # To be updated later
            "value": None,  # To be calculated later
        }
        self.assets.append(asset)

    def update_current_price(self, ticker: str, current_price: float):
        for asset in self.assets:
            if asset["ticker"] == ticker:
                asset["current_price"] = current_price
                asset["value"] = asset["quantity"] * current_price
                break

    def total_value(self) -> float:
        return sum(asset["value"] for asset in self.assets if asset["value"] is not None)

    def portfolio_summary(self) -> dict[str, Any]:
        return {
            "initial_capital": self.initial_capital,
            "current_value": self.total_value(),
            "assets": self.assets,
        }
