"""
Market Intelligence Dashboard — Streamlit entry point.

Run with:  streamlit run app.py

Two pages, selected in the sidebar:
  - Chart Explorer: any Yahoo Finance ticker, six timeframes, candlestick
    chart with the fixed indicator set (RSI 14, SMA 20/50/200, ATR 14,
    rolling volatility, volume).
  - Watchlist: persistent list of tickers with a summary table (price,
    % change per timeframe, key indicator readings).

This file only handles UI and page flow. Data access lives in
src/data_fetcher.py, math in src/indicators.py, figures in src/charts.py,
persistence in src/watchlist.py — so each concern is separately testable.
"""

import pandas as pd
import streamlit as st

from src import charts, data_fetcher, indicators, macro, signals, watchlist
from src.data_fetcher import COMMON_TICKERS, TIMEFRAMES

st.set_page_config(
    page_title="Market Intelligence Dashboard",
    page_icon="📈",
    layout="wide",
)

# Timeframes whose charts use intraday bars (see charts.py for why these
# get a 2-panel layout instead of 4).
INTRADAY_TIMEFRAMES = {"1D", "5D"}


# ---------------------------------------------------------------------------
# Sidebar: navigation + ticker selection (shared state for both pages)
# ---------------------------------------------------------------------------
with st.sidebar:
    st.title("📈 Market Dashboard")
    page = st.radio(
        "Page",
        ["Chart Explorer", "Watchlist", "Macro", "Commodities"],
        label_visibility="collapsed",
    )
    st.divider()

    # Free-text ticker entry — accepts anything Yahoo Finance recognizes.
    typed = st.text_input(
        "Ticker symbol",
        value=st.session_state.get("ticker", "^GSPC"),
        help="Any Yahoo Finance symbol: stocks (AAPL), indices (^GSPC, ^IXIC, ^DJI), ETFs (XLK, SMH)…",
    ).strip().upper()
    if typed:
        st.session_state["ticker"] = typed

    # Quick-select buttons for common symbols, grouped by category.
    st.caption("Quick select")
    for group, symbols in COMMON_TICKERS.items():
        st.markdown(f"**{group}**")
        cols = st.columns(len(symbols))
        for col, sym in zip(cols, symbols):
            # Each button writes to session state and reruns the app.
            if col.button(sym, key=f"quick_{sym}", use_container_width=True):
                st.session_state["ticker"] = sym
                st.rerun()

ticker = st.session_state.get("ticker", "^GSPC")


# ---------------------------------------------------------------------------
# Page 1: Chart Explorer
# ---------------------------------------------------------------------------
def render_chart_page(ticker: str, futures: bool = False) -> None:
    """Full chart view for one symbol. Shared by the Chart Explorer page
    (equities/indices/ETFs) and the Commodities page (futures=True), so both
    asset classes get the identical layout — the only behavioral difference
    is intraday session hours on the chart (futures trade nearly 24h)."""
    if not data_fetcher.is_valid_ticker(ticker):
        st.error(
            f"No data found for **{ticker}**. Check the symbol — indices need a "
            "leading caret (^GSPC), and Yahoo suffixes apply for non-US listings."
        )
        return

    name = data_fetcher.get_ticker_name(ticker)

    # Daily history + indicators: the single source of truth for all
    # indicator readings on this page, regardless of charted timeframe.
    daily = data_fetcher.fetch_daily_history(ticker)
    daily_ind = indicators.add_indicators(daily) if not daily.empty else daily
    last = daily_ind.iloc[-1] if not daily_ind.empty else None

    # Header row: name + current price + day change.
    col_title, col_tf = st.columns([2, 3])
    with col_title:
        st.subheader(f"{name} ({ticker})")
        if last is not None:
            day_chg = data_fetcher.pct_change_over(daily, "1D")
            st.metric(
                "Last close (adj.)",
                f"{last['Close']:,.2f}",
                f"{day_chg:+.2f}%" if day_chg is not None else None,
            )

    # Timeframe toggle — one selection redraws the same chart.
    with col_tf:
        timeframe = st.radio(
            "Timeframe",
            list(TIMEFRAMES.keys()),
            index=3,  # default 6M: long enough that all three MAs are visible
            horizontal=True,
        )

    period, interval = TIMEFRAMES[timeframe]
    intraday = timeframe in INTRADAY_TIMEFRAMES
    plot_df = data_fetcher.fetch_history(ticker, period, interval)
    if plot_df.empty:
        st.warning(f"No {timeframe} bars available for {ticker}.")
        return

    # Current indicator readings (always from daily data — see indicators.py).
    if last is not None:
        st.caption("Current indicator readings (computed on daily bars)")
        m = st.columns(6)
        m[0].metric("RSI (14)", f"{last['RSI']:.1f}" if pd.notna(last["RSI"]) else "–")
        for i, w in enumerate((20, 50, 200), start=1):
            v = last[f"SMA{w}"]
            m[i].metric(f"SMA {w}", f"{v:,.2f}" if pd.notna(v) else "–")
        m[4].metric("ATR (14)", f"{last['ATR']:,.2f}" if pd.notna(last["ATR"]) else "–")
        m[5].metric(
            "Ann. vol (20d)",
            f"{last['Volatility']:.1f}%" if pd.notna(last["Volatility"]) else "–",
        )

    fig = charts.build_chart(
        plot_df, daily_ind, ticker, timeframe, intraday, equity_hours=not futures
    )
    st.plotly_chart(fig, use_container_width=True)
    if futures:
        st.caption(
            "Front-month futures contract via Yahoo ('=F' symbols). Volume is "
            "front-month only and can look distorted around contract roll dates."
        )

    if intraday:
        st.caption(
            "Intraday view shows price and volume only. RSI/MA/ATR are daily "
            "indicators — see the readings above, or switch to 1M+ for the panels."
        )

    # One-click add to watchlist from the chart page.
    if st.button(f"➕ Add {ticker} to watchlist"):
        watchlist.add_ticker(ticker)
        st.success(f"{ticker} added to watchlist.")


# ---------------------------------------------------------------------------
# Page 2: Watchlist
# ---------------------------------------------------------------------------
def render_watchlist_page() -> None:
    st.subheader("Watchlist")

    tickers = watchlist.load_watchlist()

    # Add/remove controls.
    col_add, col_remove = st.columns(2)
    with col_add:
        new_sym = st.text_input("Add ticker", placeholder="e.g. MSFT or ^IXIC").strip().upper()
        if st.button("Add") and new_sym:
            if data_fetcher.is_valid_ticker(new_sym):
                tickers = watchlist.add_ticker(new_sym)
                st.success(f"Added {new_sym}.")
            else:
                st.error(f"No data found for {new_sym} — not added.")
    with col_remove:
        if tickers:
            to_remove = st.selectbox("Remove ticker", ["—"] + tickers)
            if st.button("Remove") and to_remove != "—":
                tickers = watchlist.remove_ticker(to_remove)
                st.success(f"Removed {to_remove}.")

    if not tickers:
        st.info("Watchlist is empty — add a ticker above.")
        return

    # Summary table: one fetch per ticker (cached), same daily data and
    # indicator math as the chart page, so numbers agree across tabs.
    with st.spinner("Loading watchlist data…"):
        table = watchlist.build_summary_table(tickers)

    # Signed-change columns get red/green coloring. "Ann. Vol %" is excluded:
    # it's a magnitude (always positive), so sign coloring would mislead.
    pct_cols = [c for c in table.columns if "%" in c and c != "Ann. Vol %"]
    st.dataframe(
        table.style
        .format(
            {
                "Price": "{:,.2f}",
                "RSI(14)": "{:.1f}",
                "ATR(14)": "{:,.2f}",
                "Ann. Vol %": "{:.1f}",
                **{c: "{:+.2f}" for c in pct_cols},
            },
            na_rep="–",
        )
        # Red/green tint on % columns: sign is encoded by the +/- text too,
        # so color is reinforcement, not the only signal.
        .map(
            lambda v: (
                ""
                if pd.isna(v)
                else "color: #2e9e64" if v > 0 else "color: #d64550" if v < 0 else ""
            ),
            subset=pct_cols,
        ),
        use_container_width=True,
        hide_index=True,
    )
    st.caption(
        "Price = latest adjusted daily close. % changes are close-to-close over "
        "trading sessions (1M≈21, 6M≈126, 1Y≈252 sessions; YTD from last close of "
        "prior year). 'vs 50/200MA %' = distance of price from that moving average."
    )

    # Signal badge definitions — the exact rules, from the same constants the
    # code evaluates, so this text can never drift from the implementation.
    with st.expander("What the signal badges mean (exact rules)"):
        st.markdown(
            f"Each badge is a deterministic boolean rule over daily bars "
            f"(implemented in `src/signals.py`). *Recent* means within the "
            f"last {signals.LOOKBACK_SESSIONS} trading sessions.\n\n"
            f"- **🟢 MA50 reclaim** — close crossed above the 50-day SMA "
            f"recently, AND current RSI < {signals.RSI_OVERBOUGHT}, AND latest "
            f"volume > its 20-day average.\n"
            f"- **🟡 Golden cross** — 50-day SMA crossed above the 200-day "
            f"SMA recently.\n"
            f"- **🔴 Death cross** — 50-day SMA crossed below the 200-day "
            f"SMA recently.\n"
            f"- **🟠 Stretched** — RSI > {signals.RSI_OVERBOUGHT} AND price "
            f"more than {(signals.STRETCH_PCT - 1) * 100:.0f}% above its "
            f"20-day SMA.\n"
            f"- **🟣 Vol spike** — ATR÷price above its own trailing "
            f"{signals.VOL_WINDOW_SESSIONS}-session "
            f"{signals.VOL_PERCENTILE:.0%} percentile (moving abnormally "
            f"for this instrument).\n\n"
            "Badges describe conditions that are currently true; they are "
            "not predictions, and no historical accuracy is claimed or "
            "computed."
        )


# ---------------------------------------------------------------------------
# Page 3: Macro indicators (Phase 2)
# ---------------------------------------------------------------------------
# Fixed colors per macro series, consistent across visits (same principle as
# the fixed indicator colors in charts.py).
MACRO_COLORS = {"VIX": "#d64550", "10y-2y Spread": "#4a7de2", "DXY": "#2e9e64"}
MACRO_WINDOWS = {"3M": 63, "6M": 126, "1Y": 252, "2Y": 10_000}  # trading sessions


def render_macro_page() -> None:
    st.subheader("Macro indicators")

    with st.spinner("Loading macro data…"):
        series = macro.fetch_macro_series()
    label, score, components = macro.compute_regime(series)

    # --- Market regime summary ---
    # The banner shows the verdict; the expander below it shows the exact
    # rule and each component's vote, so nothing is a black box.
    banner = {"Risk-on": st.success, "Risk-off": st.error}.get(label, st.info)
    banner(f"**Market regime: {label}**  (score {score:+d} on a −3 to +3 scale)")

    with st.expander("Exactly how this regime label is computed"):
        st.markdown(
            "Each indicator votes **+1** (risk-on), **0** (neutral), or **−1** "
            "(risk-off); the votes are summed. Score **≥ +2 → Risk-on**, "
            "**≤ −2 → Risk-off**, otherwise **Neutral / mixed**.\n\n"
            "| Indicator | +1 when | 0 when | −1 when |\n"
            "|---|---|---|---|\n"
            f"| VIX | < {macro.VIX_CALM:.0f} | {macro.VIX_CALM:.0f}–{macro.VIX_STRESSED:.0f} | > {macro.VIX_STRESSED:.0f} |\n"
            f"| 10y−2y spread | > +{macro.SPREAD_STEEP:.2f} pp | {macro.SPREAD_INVERTED:.2f}–+{macro.SPREAD_STEEP:.2f} | < {macro.SPREAD_INVERTED:.2f} pp |\n"
            f"| DXY 1-month change | < −{macro.DXY_MOVE_PCT:.0f}% | ±{macro.DXY_MOVE_PCT:.0f}% | > +{macro.DXY_MOVE_PCT:.0f}% |\n\n"
            "Current votes:\n"
            + "\n".join(
                f"- **{c.name}**: {c.value_text} → **{c.vote:+d}** ({c.reason})"
                for c in components
            )
            + "\n\nThis summarizes *current* conditions with conventional "
            "thresholds; it is descriptive, not a prediction, and no "
            "historical accuracy is claimed."
        )

    # --- Per-series charts with current value + explanation ---
    window_label = st.radio("Window", list(MACRO_WINDOWS), index=1, horizontal=True)
    sessions = MACRO_WINDOWS[window_label]

    for name, df in series.items():
        if df.empty:
            st.warning(f"No data for {name}.")
            continue
        col_metric, col_chart = st.columns([1, 3])
        last = df["Close"].iloc[-1]
        prev = df["Close"].iloc[-2] if len(df) > 1 else last
        unit = " pp" if name == "10y-2y Spread" else ""
        # Delta arrow color follows the regime-rule direction: rising VIX
        # (fear) and rising DXY (tightening) are risk-negative, so their
        # deltas use inverse coloring; a rising spread (steepening) is normal.
        delta_color = "inverse" if name in ("VIX", "DXY") else "normal"
        with col_metric:
            st.metric(
                name,
                f"{last:,.2f}{unit}",
                f"{last - prev:+.2f} vs prior day",
                delta_color=delta_color,
            )
            st.caption(macro.EXPLANATIONS[name])
        with col_chart:
            fig = charts.build_macro_chart(
                df.iloc[-sessions:],
                f"{name} — {window_label}",
                MACRO_COLORS[name],
                zero_line=(name == "10y-2y Spread"),
            )
            st.plotly_chart(fig, use_container_width=True)


# ---------------------------------------------------------------------------
# Page 4: Commodities & futures (Phase 2)
# ---------------------------------------------------------------------------
def render_commodities_page() -> None:
    st.subheader("Commodities & futures")
    # Horizontal picker instead of the sidebar ticker box: the commodity set
    # is a fixed, curated list, unlike the open-ended equity search.
    choice = st.radio(
        "Commodity",
        list(data_fetcher.COMMODITIES),
        format_func=lambda s: f"{data_fetcher.COMMODITIES[s]} ({s})",
        horizontal=True,
        label_visibility="collapsed",
    )
    # Same chart pipeline as equities; futures=True relaxes intraday session
    # hours and adds the front-month/roll-date caveat.
    render_chart_page(choice, futures=True)


if page == "Chart Explorer":
    render_chart_page(ticker)
elif page == "Watchlist":
    render_watchlist_page()
elif page == "Macro":
    render_macro_page()
else:
    render_commodities_page()
