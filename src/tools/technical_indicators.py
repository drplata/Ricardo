import pandas as pd


def calculate_moving_average(data: pd.Series, window: int) -> pd.Series:
    """Calculate the moving average of a given data series."""
    return data.rolling(window=window).mean()


def calculate_exponential_moving_average(data: pd.Series, span: int) -> pd.Series:
    """Calculate the exponential moving average of a given data series."""
    return data.ewm(span=span, adjust=False).mean()


def calculate_relative_strength_index(data: pd.Series, period: int = 14) -> pd.Series:
    """Calculate the Relative Strength Index (RSI) for a given data series."""
    delta = data.diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    rsi = 100 - (100 / (1 + rs))
    return rsi


def calculate_bollinger_bands(
    data: pd.Series, window: int = 20, num_std_dev: int = 2
) -> pd.DataFrame:
    """Calculate Bollinger Bands for a given data series."""
    rolling_mean = calculate_moving_average(data, window)
    rolling_std = data.rolling(window=window).std()
    upper_band = rolling_mean + (rolling_std * num_std_dev)
    lower_band = rolling_mean - (rolling_std * num_std_dev)
    return pd.DataFrame({"upper_band": upper_band, "lower_band": lower_band})


def calculate_macd(
    data: pd.Series, short_window: int = 12, long_window: int = 26, signal_window: int = 9
) -> pd.DataFrame:
    """Calculate the MACD (Moving Average Convergence Divergence) for a given data series."""
    short_ema = calculate_exponential_moving_average(data, short_window)
    long_ema = calculate_exponential_moving_average(data, long_window)
    macd = short_ema - long_ema
    signal_line = calculate_exponential_moving_average(macd, signal_window)
    return pd.DataFrame({"macd": macd, "signal_line": signal_line})
