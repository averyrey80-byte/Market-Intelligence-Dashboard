# Phase 2 Scope

Status (2026-07-07): sections 1 (macro), 2 (commodities), and 4 (signal
layer) are BUILT — see `src/macro.py`, `src/signals.py`, and the Macro /
Commodities pages in `app.py`. Section 3 (IPO tracking) remains a scoped
future addition; see below for the data-source decision it requires.

Implementation notes vs. this original scope:
- The 2-year yield leg uses CME 2-Year Yield futures (`2YY=F`), which
  turned out to work reliably on Yahoo — so the FRED fallback discussed
  below was not needed. Kept here for reference if `2YY=F` ever breaks.
- The regime rule shipped with VIX thresholds 17/25, spread thresholds
  +0.25/−0.10 pp, and DXY ±1%/month (exact rationale in `src/macro.py`).

## 1. Macro indicators tab

All available from yfinance, no paid APIs:

| Series | Ticker | Interpretation lens |
|---|---|---|
| VIX (implied vol, S&P 500) | `^VIX` | Risk appetite. <15 complacent/calm; 15–25 normal; >25 stressed; >35 panic. Spikes tend to coincide with equity drawdowns; useful as regime context for any equity signal. |
| 10yr Treasury yield | `^TNX` | Discount-rate pressure on long-duration assets (growth/tech). |
| 2yr Treasury yield | `^IRX` is 13-week; use `^FVX`/`^TNX` family — for the 2yr specifically, `^TWO` is unreliable on Yahoo; fallback: compute spread from FRED CSV (free, no key) if Yahoo's 2yr is spotty | — |
| 10y−2y spread | derived (10yr − 2yr) | Yield-curve inversion (spread < 0) has preceded recessions; the *re-steepening from inversion* is historically the riskier window for equities. Present as descriptive context, not prediction. |
| Dollar index | `DX-Y.NYB` (or `DX=F`) | Strong dollar = headwind for US multinationals' foreign earnings and for commodities. |

Build: reuse `fetch_history`/`add_indicators` unchanged; one page with small
multiples (one panel per series — different units, so never on shared axes)
plus a short "how to read this" caption per chart. Each caption is a factual
mechanism statement (e.g. "higher long yields raise the discount rate on
future cash flows"), not a forecast.

**Data caveat to resolve first:** Yahoo's constant-maturity yield tickers are
inconsistent (`^TNX` is yield×10; the 2yr symbol is unreliable). Cleanest
free fix: FRED CSV endpoints (`DGS10`, `DGS2`, `T10Y2Y` — no API key needed
via `fred.stlouisfed.org/graph/fredgraph.csv?id=T10Y2Y`). Decide at build
time: pure-yfinance (simpler story) vs. FRED for the curve (better data).

## 2. Commodities / futures

Straightforward — same pipeline, new symbols: gold `GC=F`, WTI crude `CL=F`,
Brent `BZ=F`, natural gas `NG=F`, copper `HG=F`, silver `SI=F`.
Considerations:

- Futures trade nearly 24h — the intraday range-break settings in
  `charts.py` (9:30–16:00 US equity hours) must become per-asset-class.
- Volume from Yahoo for futures is front-month only and can look odd around
  roll dates; worth a caption.
- Indicator math (RSI/SMA/ATR) transfers unchanged.

## 3. IPO tracking — needs a non-yfinance data source

yfinance has **no IPO calendar endpoint**. Options if this is wanted:

| Source | Cost | Notes |
|---|---|---|
| Finnhub `/calendar/ipo` | Free tier (API key, 60 req/min) | Cleanest structured JSON; probably the right choice. |
| Nasdaq's public IPO calendar JSON (`api.nasdaq.com`) | Free, no key | Unofficial/undocumented; can break or block scripted clients. |
| stockanalysis.com/ipos | Free | Scraping — fragile and ToS-questionable; avoid. |

Recommendation: Finnhub free tier, stored behind the same fetch-layer pattern
(`src/ipo_fetcher.py`), with the API key in an env var, never committed.
Once an IPO lists, its ticker feeds the existing chart pipeline.

## 4. Insight layer — rules-based signal system (no accuracy claims)

Explicit, deterministic rules computed from the already-existing indicator
columns. Every flag shows *which conditions fired and their values* — nothing
is a black box, and no win-rate/accuracy number is displayed anywhere unless
a real, documented backtest computes it first.

Proposed initial rule set (each is one boolean expression over daily bars):

1. **Trend-confirmation entry flag**
   `Close crosses above SMA50` AND `RSI < 70` AND `Volume > VolumeSMA20`.
   Rationale: price reclaiming a widely-watched MA, not already overbought,
   with above-average participation. Every term already exists in
   `indicators.add_indicators`.
2. **Golden/death cross (context flag, not entry)**
   `SMA50 crosses above/below SMA200`. Slow, descriptive regime marker.
3. **Overextension warning**
   `RSI > 70` AND `Close > SMA20 * 1.05` (price >5% above its 20-day mean).
   Flags stretched short-term moves.
4. **Volatility regime change**
   `ATR / Close` (normalized ATR) crosses above its own 6-month 80th
   percentile — "this name is moving abnormally for itself," comparable
   across tickers because it's normalized.
5. **Watchlist digest** — a Signals column in the watchlist table listing
   which flags fired per ticker in the last N sessions.

Interview-defensibility requirements (these are the spec, not decoration):

- Signal definitions live in one module (`src/signals.py`) as pure functions
  with the exact rule in the docstring.
- UI wording is descriptive ("crossed above 50-day MA on above-average
  volume"), never predictive ("buy signal", "bullish — likely to rise").
- Parameters (50, 70, 20-day, 80th percentile) are named constants with a
  comment on why each conventional value was chosen.
- Optional stretch: a transparent hit-rate table computed on the spot for
  one ticker (e.g. "this flag fired 14 times in 2y; median 20-session
  forward return was X%") — shown *only* with the full methodology on
  screen, sample size included, and labeled as descriptive history, not
  accuracy.

## Suggested build order

1. Commodities (trivial reuse) →
2. Macro tab (new symbols + FRED decision + interpretation captions) →
3. Signals layer (new module + watchlist integration) →
4. IPO tracking last (only if wanted — it's the only piece needing a new
   data source and API key).
