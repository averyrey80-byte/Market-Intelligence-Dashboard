"""
Watchlist persistence and summary-table construction.

Persistence is a plain JSON file (data/watchlist.json) — deliberately
simple: no database dependency, human-readable, easy to explain, and
trivially portable. For a single-user local dashboard this is the right
amount of engineering.
"""

import json
from pathlib import Path

import pandas as pd

from src import data_fetcher, indicators, signals

# Resolve relative to the project root (parent of src/), so the app works
# no matter which directory Streamlit is launched from.
WATCHLIST_PATH = Path(__file__).resolve().parent.parent / "data" / "watchlist.json"

DEFAULT_WATCHLIST = ["^GSPC", "AAPL", "NVDA"]


def load_watchlist() -> list[str]:
    """Read the saved watchlist; seed with defaults on first run."""
    if not WATCHLIST_PATH.exists():
        save_watchlist(DEFAULT_WATCHLIST)
        return list(DEFAULT_WATCHLIST)
    try:
        tickers = json.loads(WATCHLIST_PATH.read_text())
        return [t for t in tickers if isinstance(t, str)]
    except (json.JSONDecodeError, OSError):
        # Corrupt/unreadable file: fall back to defaults rather than crash.
        return list(DEFAULT_WATCHLIST)


def save_watchlist(tickers: list[str]) -> None:
    WATCHLIST_PATH.parent.mkdir(parents=True, exist_ok=True)
    WATCHLIST_PATH.write_text(json.dumps(tickers, indent=2))


def add_ticker(ticker: str) -> list[str]:
    """Add a ticker (uppercased, deduplicated) and return the new list."""
    tickers = load_watchlist()
    ticker = ticker.strip().upper()
    if ticker and ticker not in tickers:
        tickers.append(ticker)
        save_watchlist(tickers)
    return tickers


def remove_ticker(ticker: str) -> list[str]:
    tickers = [t for t in load_watchlist() if t != ticker]
    save_watchlist(tickers)
    return tickers


def build_summary_table(tickers: list[str]) -> pd.DataFrame:
    """One row per watchlist ticker: price, % changes, key indicator values.

    Everything is derived from the same 2y daily history used by the chart
    page (and served from the same cache), so numbers are consistent across
    tabs. Tickers that fail to fetch get a row of NaNs rather than breaking
    the whole table.
    """
    rows = []
    for ticker in tickers:
        daily = data_fetcher.fetch_daily_history(ticker)
        row: dict = {"Ticker": ticker}
        if daily.empty:
            rows.append(row)
            continue

        with_ind = indicators.add_indicators(daily)
        last = with_ind.iloc[-1]

        row["Price"] = last["Close"]
        for tf in ["1D", "5D", "1M", "6M", "YTD", "1Y"]:
            row[f"{tf} %"] = data_fetcher.pct_change_over(daily, tf)
        row["RSI(14)"] = last["RSI"]
        # Distance from the 50/200-day MAs, in % — a compact way to show
        # trend position without printing raw MA levels for every ticker.
        for w in (50, 200):
            ma = last[f"SMA{w}"]
            row[f"vs {w}MA %"] = (
                (last["Close"] / ma - 1) * 100 if pd.notna(ma) else None
            )
        row["ATR(14)"] = last["ATR"]
        row["Ann. Vol %"] = last["Volatility"]
        # Rules-based signal badges (Phase 2). Each badge is a deterministic
        # boolean rule over the columns above — definitions in src/signals.py.
        fired = signals.evaluate(with_ind)
        row["Signals"] = "  ".join(fired) if fired else "—"
        rows.append(row)

    return pd.DataFrame(rows)
