def calculate_pe_ratio(price, earnings_per_share):
    if earnings_per_share <= 0:
        return None
    return price / earnings_per_share


def calculate_debt_to_equity_ratio(total_debt, total_equity):
    if total_equity == 0:
        return None
    return total_debt / total_equity


def calculate_return_on_equity(net_income, total_equity):
    if total_equity == 0:
        return None
    return net_income / total_equity


def calculate_current_ratio(current_assets, current_liabilities):
    if current_liabilities == 0:
        return None
    return current_assets / current_liabilities


def calculate_quick_ratio(current_assets, inventory, current_liabilities):
    if current_liabilities == 0:
        return None
    return (current_assets - inventory) / current_liabilities


def calculate_roe(net_income, shareholder_equity):
    if shareholder_equity == 0:
        return None
    return net_income / shareholder_equity


def calculate_operating_margin(operating_income, revenue):
    if revenue == 0:
        return None
    return operating_income / revenue


def calculate_net_profit_margin(net_income, revenue):
    if revenue == 0:
        return None
    return net_income / revenue


def calculate_asset_turnover(revenue, total_assets):
    if total_assets == 0:
        return None
    return revenue / total_assets


def calculate_inventory_turnover(cost_of_goods_sold, average_inventory):
    if average_inventory == 0:
        return None
    return cost_of_goods_sold / average_inventory


def calculate_dividend_yield(dividends_per_share, price):
    if price == 0:
        return None
    return dividends_per_share / price
