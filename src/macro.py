"""
Macro indicators: data assembly and the market-regime rule.

Series tracked (all free via yfinance — verified symbols):
  ^VIX      CBOE Volatility Index — 30-day implied vol of S&P 500 options.
  ^TNX      CBOE 10-Year Treasury Note yield index. Yahoo quotes it directly
            in percent (e.g. 4.53 = 4.53%).
  2YY=F     CME 2-Year Treasury *Yield* futures — quotes the 2yr yield in
            percent. Used because Yahoo has no reliable cash 2-year yield
            symbol; yield futures track the cash yield closely. This proxy
            choice is a known caveat, stated in the UI.
  DX-Y.NYB  ICE US Dollar Index (DXY) — dollar vs. a basket of six majors.

The 10y−2y spread is DERIVED here: ^TNX close minus 2YY=F close, joined on
date (inner join, so only days where both printed).

--- Market regime rule (the exact logic, for interview defense) ---
Each of three components votes +1 (risk-on), 0 (neutral), or -1 (risk-off):

  VIX level:        < 17 → +1   |   17–25 → 0    |   > 25 → -1
     17/25 are round numbers bracketing the VIX long-run median (~17.5
     since 1990); >25 is a conventional "elevated fear" threshold.
  10y−2y spread:    > +0.25 → +1 |  -0.10–+0.25 → 0 |  < -0.10 → -1
     A comfortably positive curve is normal; inversion (negative spread)
     has preceded every US recession since the 1970s. The ±buffer avoids
     flip-flopping on noise around zero.
  DXY 1-month move: < -1% → +1  |  -1%–+1% → 0   |   > +1% → -1
     A rapidly strengthening dollar tightens global financial conditions
     and pressures US multinationals' foreign earnings; a weakening dollar
     is the reverse. ±1% in ~21 sessions separates drift from a real move.

Total score in [-3, +3]:  ≥ +2 → "Risk-on", ≤ -2 → "Risk-off",
else → "Neutral / mixed".

This is a DESCRIPTIVE summary of current conditions using conventional
thresholds — not a prediction, and no historical accuracy is claimed.
"""

from dataclasses import dataclass

import pandas as pd

from src import data_fetcher

# Symbol constants — one place to change if Yahoo renames anything.
VIX = "^VIX"
TEN_YEAR = "^TNX"
TWO_YEAR = "2YY=F"
DOLLAR_INDEX = "DX-Y.NYB"

# Regime-rule thresholds (see module docstring for rationale).
VIX_CALM, VIX_STRESSED = 17.0, 25.0
SPREAD_STEEP, SPREAD_INVERTED = 0.25, -0.10
DXY_MOVE_PCT = 1.0  # ±1% over ~1 month
SCORE_RISK_ON, SCORE_RISK_OFF = 2, -2


@dataclass
class RegimeComponent:
    """One indicator's contribution to the regime score, with its reasoning
    spelled out so the UI can show exactly why the vote is what it is."""
    name: str
    value_text: str   # e.g. "VIX = 16.1"
    vote: int         # +1 / 0 / -1
    reason: str       # e.g. "below 17 (calm)"


def fetch_macro_series() -> dict[str, pd.DataFrame]:
    """Daily history for each macro series, via the shared cached fetcher.

    Returns {label: DataFrame}; the spread frame has a single 'Close' column
    (in percentage points) so it plots like any other series.
    """
    vix = data_fetcher.fetch_daily_history(VIX)
    tnx = data_fetcher.fetch_daily_history(TEN_YEAR)
    two = data_fetcher.fetch_daily_history(TWO_YEAR)
    dxy = data_fetcher.fetch_daily_history(DOLLAR_INDEX)

    # 10y−2y spread: align the two yield series on date. Indexes may carry
    # different tz/session stamps, so normalize to plain dates before joining.
    spread = pd.DataFrame()
    if not tnx.empty and not two.empty:
        t10 = tnx["Close"].copy()
        t2 = two["Close"].copy()
        t10.index = t10.index.date
        t2.index = t2.index.date
        joined = pd.concat([t10, t2], axis=1, keys=["10y", "2y"], join="inner")
        spread = pd.DataFrame({"Close": joined["10y"] - joined["2y"]})
        spread.index = pd.to_datetime(spread.index)

    return {"VIX": vix, "10y-2y Spread": spread, "DXY": dxy}


def _vix_vote(vix_level: float) -> RegimeComponent:
    if vix_level < VIX_CALM:
        vote, reason = 1, f"below {VIX_CALM:.0f} (calm)"
    elif vix_level > VIX_STRESSED:
        vote, reason = -1, f"above {VIX_STRESSED:.0f} (elevated fear)"
    else:
        vote, reason = 0, f"between {VIX_CALM:.0f} and {VIX_STRESSED:.0f} (normal)"
    return RegimeComponent("VIX", f"VIX = {vix_level:.1f}", vote, reason)


def _spread_vote(spread_pct: float) -> RegimeComponent:
    if spread_pct > SPREAD_STEEP:
        vote, reason = 1, f"above +{SPREAD_STEEP:.2f} (normal upward-sloping curve)"
    elif spread_pct < SPREAD_INVERTED:
        vote, reason = -1, f"below {SPREAD_INVERTED:.2f} (inverted curve)"
    else:
        vote, reason = 0, "near zero (flat curve)"
    return RegimeComponent(
        "10y−2y spread", f"spread = {spread_pct:+.2f} pp", vote, reason
    )


def _dxy_vote(dxy_close: pd.Series) -> RegimeComponent:
    # 1-month move = % change over the last 21 trading sessions.
    chg = (dxy_close.iloc[-1] / dxy_close.iloc[-22] - 1) * 100
    if chg < -DXY_MOVE_PCT:
        vote, reason = 1, f"fell more than {DXY_MOVE_PCT:.0f}% in a month (easing conditions)"
    elif chg > DXY_MOVE_PCT:
        vote, reason = -1, f"rose more than {DXY_MOVE_PCT:.0f}% in a month (tightening conditions)"
    else:
        vote, reason = 0, "roughly flat over the past month"
    return RegimeComponent("Dollar (DXY)", f"1-month change = {chg:+.1f}%", vote, reason)


def compute_regime(series: dict[str, pd.DataFrame]) -> tuple[str, int, list[RegimeComponent]]:
    """Apply the regime rule. Returns (label, total score, per-component detail).

    Components with missing data are skipped (they simply don't vote), and
    the skip is visible in the returned detail list as a 0-vote with reason.
    """
    components: list[RegimeComponent] = []

    vix, spread, dxy = series["VIX"], series["10y-2y Spread"], series["DXY"]
    if not vix.empty:
        components.append(_vix_vote(vix["Close"].iloc[-1]))
    else:
        components.append(RegimeComponent("VIX", "no data", 0, "data unavailable"))
    if not spread.empty:
        components.append(_spread_vote(spread["Close"].iloc[-1]))
    else:
        components.append(RegimeComponent("10y−2y spread", "no data", 0, "data unavailable"))
    if not dxy.empty and len(dxy) > 22:
        components.append(_dxy_vote(dxy["Close"]))
    else:
        components.append(RegimeComponent("Dollar (DXY)", "no data", 0, "data unavailable"))

    score = sum(c.vote for c in components)
    if score >= SCORE_RISK_ON:
        label = "Risk-on"
    elif score <= SCORE_RISK_OFF:
        label = "Risk-off"
    else:
        label = "Neutral / mixed"
    return label, score, components


# Plain-English explanations shown under each macro chart. Factual mechanism
# statements, not forecasts.
EXPLANATIONS = {
    "VIX": (
        "The VIX measures the 30-day volatility implied by S&P 500 option "
        "prices — effectively the price of portfolio insurance. Readings "
        "below ~17 indicate calm markets, 17–25 is the normal range, and "
        "sustained readings above 25 accompany stressed, fearful markets. "
        "Spikes above 35 have historically coincided with panics (2008, "
        "March 2020)."
    ),
    "10y-2y Spread": (
        "The gap between 10-year and 2-year Treasury yields describes the "
        "yield curve's slope. A positive spread is normal (lenders demand "
        "more for longer terms). A negative spread — an inverted curve — "
        "means markets expect rate cuts ahead, and inversions have preceded "
        "every US recession since the 1970s, with long and variable lead "
        "times. Note: the 2-year leg here uses CME 2-Year Yield futures "
        "(2YY=F), a close proxy, because Yahoo Finance has no reliable cash "
        "2-year yield symbol."
    ),
    "DXY": (
        "The US Dollar Index tracks the dollar against six major currencies "
        "(euro-heavy basket). A rapidly strengthening dollar tightens global "
        "financial conditions, pressures emerging markets and commodity "
        "prices, and reduces the dollar value of US multinationals' foreign "
        "earnings; a weakening dollar does the opposite."
    ),
}
