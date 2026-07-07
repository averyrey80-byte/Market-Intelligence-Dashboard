"""
Market data access layer — the only module that talks to yfinance.

Design decisions worth being able to explain:
  - Timeframe buttons map to (period, interval) pairs. Intraday timeframes
    (1D, 5D) need intraday bars; everything else uses daily bars.
  - Indicators are ALWAYS computed on 2 years of daily data, regardless of
    the charted timeframe: a 200-day SMA needs 200 daily closes, and RSI on
    5-minute bars is a different (misleading) number than daily RSI.
  - Streamlit's @st.cache_data memoizes fetches for TTL seconds, so
    flipping between timeframes or tickers doesn't re-hit Yahoo every time.
"""

import pandas as pd
import streamlit as st
import yfinance as yf

# Chart timeframe -> (yfinance period, yfinance interval).
# Ordered dict order = button order in the UI.
TIMEFRAMES = {
    "1D": ("1d", "5m"),
    "5D": ("5d", "15m"),
    "1M": ("1mo", "1d"),
    "6M": ("6mo", "1d"),
    "YTD": ("ytd", "1d"),
    "1Y": ("1y", "1d"),
}

# Quick-select suggestions shown in the sidebar. Any valid Yahoo ticker
# typed manually also works — this list is convenience, not a restriction.
COMMON_TICKERS = {
    "Indices": ["^GSPC", "^IXIC", "^DJI", "^RUT"],
    "Sector ETFs": ["XLK", "XLF", "XLE", "XLV", "SMH"],
    "Mega caps": ["AAPL", "MSFT", "NVDA", "GOOGL", "AMZN"],
}

# Commodities tab (Phase 2): front-month futures contracts on Yahoo.
# Symbol -> display name. Yahoo's "=F" symbols are the front-month contract;
# volume shown is front-month only and can look odd around roll dates.
COMMODITIES = {
    "GC=F": "Gold",
    "SI=F": "Silver",
    "CL=F": "WTI Crude Oil",
    "BZ=F": "Brent Crude Oil",
    "NG=F": "Natural Gas",
    "HG=F": "Copper",
}

CACHE_TTL_SECONDS = 300  # 5 min — fresh enough for a dashboard, kind to Yahoo


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner=False)
def fetch_history(ticker: str, period: str, interval: str) -> pd.DataFrame:
    """Fetch OHLCV bars for one ticker. Returns empty DataFrame on failure.

    Uses yf.Ticker().history() rather than yf.download() because it returns
    flat (non-MultiIndex) columns for a single ticker, which keeps the rest
    of the code simple. auto_adjust=True gives split/dividend-adjusted
    prices so long-horizon % changes are economically meaningful.
    """
    try:
        df = yf.Ticker(ticker).history(
            period=period, interval=interval, auto_adjust=True
        )
    except Exception:
        return pd.DataFrame()
    if df.empty:
        return pd.DataFrame()
    # Drop rows with no close (can appear at the live edge of intraday data).
    return df.dropna(subset=["Close"])


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner=False)
def fetch_daily_history(ticker: str) -> pd.DataFrame:
    """2 years of daily bars — the basis for all indicator calculations.

    2y gives ~500 trading days: enough for the 200-day SMA to have ~300
    valid values, so the MA lines cover the whole 1Y chart window.
    """
    return fetch_history(ticker, period="2y", interval="1d")


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner=False)
def get_ticker_name(ticker: str) -> str:
    """Human-readable name for display; falls back to the symbol itself."""
    try:
        info = yf.Ticker(ticker).info
        return info.get("longName") or info.get("shortName") or ticker
    except Exception:
        return ticker


def is_valid_ticker(ticker: str) -> bool:
    """A ticker is 'valid' if Yahoo returns any recent daily bars for it."""
    return not fetch_history(ticker, period="5d", interval="1d").empty


def pct_change_over(daily: pd.DataFrame, timeframe: str) -> float | None:
    """Percent change of the close over a named timeframe, from daily bars.

    Computed as (last close / close N sessions ago - 1) * 100, where N is
    the number of trading sessions in the timeframe. Uses calendar lookups
    for YTD. Returns None when there isn't enough history.
    """
    if daily.empty:
        return None
    close = daily["Close"]
    last = close.iloc[-1]

    if timeframe == "YTD":
        year_start = close[close.index.year < close.index[-1].year]
        if year_start.empty:
            return None
        base = year_start.iloc[-1]  # last close of the prior year
    else:
        # Trading-session offsets: 1D=1 session back, 5D=5, 1M~21, 6M~126, 1Y~252.
        sessions = {"1D": 1, "5D": 5, "1M": 21, "6M": 126, "1Y": 252}[timeframe]
        if len(close) <= sessions:
            return None
        base = close.iloc[-1 - sessions]

    return (last / base - 1) * 100
