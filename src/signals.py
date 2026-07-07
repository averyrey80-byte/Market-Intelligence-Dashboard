"""
Rules-based signal flags for watchlist tickers (Phase 2 insight layer).

Every signal is a deterministic boolean rule over the daily indicator
columns produced by indicators.add_indicators(). The exact rule is in each
function's docstring; there is no model, no scoring, no prediction — a flag
means "these named conditions are true right now," nothing more.

No accuracy, win-rate, or predictive statistic is computed or displayed
anywhere in this module, by design (see project constraints): adding one
would require an actual documented backtest first.

Signal set:
  MA50 RECLAIM   — price crossed above the 50-day SMA within the last
                   LOOKBACK_SESSIONS sessions, RSI is not already overbought
                   (< 70), and volume on the latest bar is above its 20-day
                   average. The classic "trend reasserting with
                   participation" setup from the project spec.
  GOLDEN CROSS   — SMA50 crossed above SMA200 within the lookback window.
  DEATH CROSS    — SMA50 crossed below SMA200 within the lookback window.
                   Both are slow regime markers, flagged for context.
  STRETCHED      — RSI > 70 AND price > 5% above its 20-day SMA: the move
                   is extended on both an oscillator and a distance basis.
  VOL SPIKE      — normalized ATR (ATR / close) is above its own trailing
                   6-month 80th percentile: this instrument is moving
                   abnormally *for itself*, comparable across tickers
                   because it is scale-free.
"""

import pandas as pd

# Rule parameters — conventional values, named so the UI/docs can cite them.
LOOKBACK_SESSIONS = 5     # "recent" = within the last 5 trading sessions
RSI_OVERBOUGHT = 70       # standard Wilder overbought threshold
STRETCH_PCT = 1.05        # price >5% above SMA20 counts as stretched
VOL_PERCENTILE = 0.80     # ATR/close above its trailing 80th percentile
VOL_WINDOW_SESSIONS = 126 # trailing window for that percentile (~6 months)


def _crossed_above(a: pd.Series, b: pd.Series, lookback: int) -> bool:
    """True if series `a` closed above `b` on some bar within the last
    `lookback` sessions after being at or below it on the prior bar."""
    above = a > b
    # fill_value=True: treat the first bar as "already above" so the start
    # of the data window can never register as a cross.
    crosses = above & ~above.shift(1, fill_value=True)
    return bool(crosses.iloc[-lookback:].any())


def ma50_reclaim(df: pd.DataFrame) -> bool:
    """Close crossed above SMA50 in the last LOOKBACK_SESSIONS sessions,
    AND latest RSI < 70, AND latest volume > its 20-day average."""
    last = df.iloc[-1]
    if pd.isna(last["SMA50"]) or pd.isna(last["RSI"]) or pd.isna(last["VolumeSMA20"]):
        return False
    return (
        _crossed_above(df["Close"], df["SMA50"], LOOKBACK_SESSIONS)
        and last["RSI"] < RSI_OVERBOUGHT
        and last["Volume"] > last["VolumeSMA20"]
    )


def golden_cross(df: pd.DataFrame) -> bool:
    """SMA50 crossed above SMA200 in the last LOOKBACK_SESSIONS sessions."""
    if df["SMA200"].isna().all():
        return False
    return _crossed_above(df["SMA50"], df["SMA200"], LOOKBACK_SESSIONS)


def death_cross(df: pd.DataFrame) -> bool:
    """SMA50 crossed below SMA200 in the last LOOKBACK_SESSIONS sessions."""
    if df["SMA200"].isna().all():
        return False
    return _crossed_above(df["SMA200"], df["SMA50"], LOOKBACK_SESSIONS)


def stretched(df: pd.DataFrame) -> bool:
    """Latest RSI > 70 AND latest close > 5% above the 20-day SMA."""
    last = df.iloc[-1]
    if pd.isna(last["RSI"]) or pd.isna(last["SMA20"]):
        return False
    return last["RSI"] > RSI_OVERBOUGHT and last["Close"] > last["SMA20"] * STRETCH_PCT


def vol_spike(df: pd.DataFrame) -> bool:
    """Normalized ATR (ATR/close) is above its trailing 6-month 80th pct."""
    natr = df["ATR"] / df["Close"]
    window = natr.iloc[-VOL_WINDOW_SESSIONS:].dropna()
    if len(window) < 40:  # too little history for a meaningful percentile
        return False
    return natr.iloc[-1] > window.quantile(VOL_PERCENTILE)


# Display registry: badge text -> rule function. Badge wording is
# descriptive ("what happened"), never predictive ("buy"/"bullish").
SIGNALS = {
    "🟢 MA50 reclaim": ma50_reclaim,
    "🟡 Golden cross": golden_cross,
    "🔴 Death cross": death_cross,
    "🟠 Stretched": stretched,
    "🟣 Vol spike": vol_spike,
}


def evaluate(df: pd.DataFrame) -> list[str]:
    """Run every rule against one ticker's daily indicator frame.
    Returns the badges of the rules that fired (possibly empty)."""
    return [badge for badge, rule in SIGNALS.items() if rule(df)]
