# Market Intelligence Dashboard

A personal financial-market intelligence dashboard built in Python with
Streamlit and Yahoo Finance data. It tracks equities, indices, sector ETFs,
macro indicators, and commodities — with multi-timeframe charts, a fixed set
of technical indicators, a persistent watchlist, and a transparent
rules-based signal layer. Built as a portfolio project: every component is
deliberately simple enough to explain line-by-line.

**🔗 Live demo:** _coming soon_ — replace this line with your
`https://<your-app>.streamlit.app` URL after deploying (see
[Deployment](#deployment)).

## Key features

- **Chart Explorer** — search any Yahoo Finance symbol (stocks, `^GSPC`-style
  indices, sector ETFs). Six toggle-able timeframes (1D, 5D, 1M, 6M, YTD, 1Y)
  on a candlestick chart with stacked panels: price + 20/50/200-day moving
  averages, volume + 20-day average volume, RSI(14), and ATR(14). Current
  readings — including 20-day annualized volatility — shown above the chart.
- **Watchlist** — add/remove tickers, persisted to `data/watchlist.json`.
  Summary table of price, % change across every timeframe, RSI, distance from
  the 50/200-day MAs, ATR, annualized volatility, and rules-based signal
  badges.
- **Macro indicators** — VIX, the 10y−2y Treasury yield spread, and the US
  Dollar Index, each with a trend chart and a plain-English explanation, plus
  a "market regime" banner (Risk-on / Neutral / Risk-off) driven by an
  explicit, documented voting rule.
- **Commodities & futures** — Gold, Silver, WTI, Brent, Natural Gas, and
  Copper front-month futures, using the same chart pipeline as equities.
- **Rules-based signal layer** — deterministic, fully explainable flags
  (e.g. "price reclaimed the 50-day MA on above-average volume"). No accuracy
  or predictive claims are made anywhere; the exact rules live in
  `src/signals.py` and are restated in-app.

## Tech stack

| Layer | Choice |
|---|---|
| Language | Python 3.11+ |
| App framework | [Streamlit](https://streamlit.io) |
| Market data | [yfinance](https://github.com/ranaroussi/yfinance) (Yahoo Finance, no paid APIs) |
| Data transformation | [pandas](https://pandas.pydata.org) / [NumPy](https://numpy.org) |
| Charting | [Plotly](https://plotly.com/python/) |

## Run it locally

```bash
# 1. Clone the repository
git clone https://github.com/<your-username>/<your-repo>.git
cd <your-repo>

# 2. (Recommended) create and activate a virtual environment
python -m venv venv
# Windows (PowerShell):
venv\Scripts\Activate.ps1
# macOS / Linux:
# source venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Launch the app
streamlit run app.py
```

The app opens in your browser at `http://localhost:8501`.

## Deployment

Deployed on [Streamlit Community Cloud](https://share.streamlit.io). Main file
path: **`app.py`**. Dependencies are read automatically from
`requirements.txt`. See the project notes for step-by-step instructions.

## Project structure

| File | Responsibility |
|---|---|
| `app.py` | Streamlit UI and page flow only |
| `src/data_fetcher.py` | All yfinance access, timeframe→(period, interval) mapping, caching |
| `src/indicators.py` | Pure-pandas indicator math (RSI, SMA, ATR, rolling volatility) |
| `src/charts.py` | Plotly figure construction |
| `src/watchlist.py` | JSON persistence + summary table |
| `src/macro.py` | Macro series assembly + the market-regime rule |
| `src/signals.py` | Rules-based signal flags for the watchlist |

## Design decisions

- **Indicators always come from daily bars.** A "200-day MA" computed on
  5-minute bars is not the 200-day MA. Intraday charts (1D/5D) show price +
  volume and surface daily indicator readings as metrics instead.
- **Wilder's smoothing for RSI and ATR** (`ewm(alpha=1/period)`) — matches
  TradingView/standard platform values, not the naive rolling-mean variant.
- **Adjusted prices** (`auto_adjust=True`) so multi-month % changes are
  economically meaningful across splits and dividends.
- **`st.cache_data` with a 5-minute TTL** — timeframe/page flips don't
  re-fetch; data is at most 5 minutes stale, fine for a dashboard.
- **Separate subplot panels, never dual y-axes** — two scales on one panel
  invite false visual correlation.
- **JSON file for watchlist persistence** — a single-user local tool; a
  database would be over-engineering.

## Honesty note

Nothing in this project claims predictive accuracy. All signal logic is
rules-based and fully explainable; no accuracy statistics are shown unless
actually computed from a documented backtest.
