"""
Technical indicator calculations.

All functions here are pure pandas transformations: they take price/volume
series (or an OHLCV DataFrame) and return new Series/columns. No network
calls, no Streamlit — this keeps the math independently testable and easy
to explain in isolation.

Indicator set (fixed, per project spec):
  - RSI(14)              — Wilder's Relative Strength Index
  - SMA 20 / 50 / 200    — simple moving averages of the close
  - ATR(14)              — Average True Range (volatility in price units)
  - Rolling volatility   — 20-day std dev of daily returns, annualized
"""

import numpy as np
import pandas as pd

# Fixed indicator parameters — defined once so the app and any docs/tables
# always agree on what "RSI" or "volatility" means in this project.
RSI_PERIOD = 14
SMA_WINDOWS = (20, 50, 200)
ATR_PERIOD = 14
VOL_WINDOW = 20          # rolling window (trading days) for realized volatility
TRADING_DAYS_PER_YEAR = 252


def rsi(close: pd.Series, period: int = RSI_PERIOD) -> pd.Series:
    """Relative Strength Index using Wilder's smoothing.

    RSI = 100 - 100 / (1 + RS), where RS = avg gain / avg loss over `period`.
    Wilder's original formulation uses an exponential moving average with
    alpha = 1/period (not the more common span-based alpha), which is what
    charting platforms like TradingView use — so values here match what an
    interviewer would see on a standard chart.
    """
    delta = close.diff()
    gains = delta.clip(lower=0)
    losses = -delta.clip(upper=0)

    # Wilder smoothing: EMA with alpha = 1/period.
    # min_periods=period keeps the first `period` values NaN instead of
    # producing unstable early readings from too little data.
    avg_gain = gains.ewm(alpha=1 / period, min_periods=period).mean()
    avg_loss = losses.ewm(alpha=1 / period, min_periods=period).mean()

    rs = avg_gain / avg_loss
    out = 100 - 100 / (1 + rs)
    # If avg_loss == 0 (straight up move), RS is inf and RSI should be 100.
    out = out.where(avg_loss != 0, 100.0)
    return out


def sma(close: pd.Series, window: int) -> pd.Series:
    """Simple moving average of the close over `window` periods."""
    return close.rolling(window, min_periods=window).mean()


def atr(high: pd.Series, low: pd.Series, close: pd.Series,
        period: int = ATR_PERIOD) -> pd.Series:
    """Average True Range — volatility measured in price units.

    True Range for each bar is the largest of:
      (a) high - low                    (today's range)
      (b) |high - previous close|       (gap up captured)
      (c) |low  - previous close|       (gap down captured)
    ATR is the Wilder-smoothed average of True Range over `period` bars.
    """
    prev_close = close.shift(1)
    tr = pd.concat(
        [high - low, (high - prev_close).abs(), (low - prev_close).abs()],
        axis=1,
    ).max(axis=1)
    return tr.ewm(alpha=1 / period, min_periods=period).mean()


def rolling_volatility(close: pd.Series, window: int = VOL_WINDOW) -> pd.Series:
    """Annualized rolling standard deviation of daily percent returns.

    Std dev of the last `window` daily returns, scaled by sqrt(252) to
    annualize. Expressed as a percentage (e.g. 25.0 = 25% annualized vol),
    which makes it comparable across tickers regardless of price level —
    unlike ATR, which is in dollars.
    """
    daily_returns = close.pct_change()
    return (
        daily_returns.rolling(window, min_periods=window).std()
        * np.sqrt(TRADING_DAYS_PER_YEAR)
        * 100
    )


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Attach the full fixed indicator set to an OHLCV DataFrame.

    Expects columns: Open, High, Low, Close, Volume (yfinance convention).
    Returns a copy with added columns: SMA20, SMA50, SMA200, RSI, ATR,
    Volatility, VolumeSMA20 (20-day average volume, used as the volume
    baseline on charts and in the watchlist table).

    Note: indicators are only meaningful on *daily* bars — a 200-period SMA
    of 5-minute bars is not "the 200-day MA". The app therefore always
    computes indicators from daily history, even when charting intraday.
    """
    df = df.copy()
    for w in SMA_WINDOWS:
        df[f"SMA{w}"] = sma(df["Close"], w)
    df["RSI"] = rsi(df["Close"])
    df["ATR"] = atr(df["High"], df["Low"], df["Close"])
    df["Volatility"] = rolling_volatility(df["Close"])
    df["VolumeSMA20"] = df["Volume"].rolling(20, min_periods=20).mean()
    return df
