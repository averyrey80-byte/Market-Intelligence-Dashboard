"""
Plotly figure builders for the chart page.

Layout: one figure with stacked subplot panels sharing the x-axis.
  Daily timeframes (1M/6M/YTD/1Y):
    Row 1: price candlesticks + 20/50/200-day MA overlays
    Row 2: volume bars + 20-day average-volume line
    Row 3: RSI(14) with 30/70 reference bands
    Row 4: ATR(14)
  Intraday timeframes (1D/5D):
    Row 1: price candlesticks (intraday bars)
    Row 2: volume bars
    Daily-based indicators (200-day MA, daily RSI, ...) are shown as metric
    values above the chart instead of panels: drawing 200-DAY-MA lines under
    5-MINUTE candles on a shared x-axis would either be meaningless (MA of
    5m bars isn't the 200-day MA) or distort the shared time axis.

Design choices (deliberate, defensible):
  - Separate panels, never a second y-axis on one panel: dual-axis charts
    invite false visual correlations between series of different scale.
  - Each series has a FIXED color, assigned here once — SMA20 is always the
    same color no matter what else is on screen.
  - Grids and axes are muted so the data, not the scaffolding, dominates.
"""

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# Fixed series colors. Candle green/red follow the universal finance
# up/down convention; indicator lines use distinct, CVD-distinguishable hues.
COLORS = {
    "up": "#2e9e64",       # candle body, bullish
    "down": "#d64550",     # candle body, bearish
    "sma20": "#e8a33d",    # amber
    "sma50": "#4a7de2",    # blue
    "sma200": "#9c5fd4",   # purple
    "volume": "#8a94a6",   # neutral gray-blue
    "vol_avg": "#e8a33d",  # amber, matches its role as a "short-term average"
    "rsi": "#4a7de2",
    "atr": "#9c5fd4",
    "band": "rgba(138, 148, 166, 0.15)",  # RSI 30-70 zone shading
}


def build_macro_chart(
    df: pd.DataFrame,
    title: str,
    color: str,
    zero_line: bool = False,
) -> go.Figure:
    """Single-series line chart for macro indicators (Phase 2).

    Macro series (VIX, yield spread, DXY) are levels, not OHLC bars worth
    candling — a plain line is the honest form. `zero_line` draws a dashed
    reference at 0 (used for the yield spread, where the zero crossing —
    curve inversion — is the economically meaningful level).
    """
    fig = go.Figure(
        go.Scatter(
            x=df.index,
            y=df["Close"],
            line=dict(color=color, width=1.8),
            name=title,
        )
    )
    if zero_line:
        fig.add_hline(y=0, line_dash="dash", line_color=COLORS["down"], line_width=1)
    fig.update_layout(
        height=260,
        margin=dict(l=10, r=10, t=36, b=10),
        template="plotly_white",
        title=dict(text=title, x=0, font=dict(size=14)),
        showlegend=False,
        hovermode="x unified",
    )
    fig.update_xaxes(showgrid=False, rangebreaks=[dict(bounds=["sat", "mon"])])
    fig.update_yaxes(gridcolor="rgba(138, 148, 166, 0.2)")
    return fig


def build_chart(
    plot_df: pd.DataFrame,
    daily_ind: pd.DataFrame,
    ticker: str,
    timeframe: str,
    intraday: bool,
    equity_hours: bool = True,
) -> go.Figure:
    """Build the multi-panel chart.

    plot_df      — bars for the selected timeframe (intraday or daily slice)
    daily_ind    — full daily history with indicator columns (from
                   indicators.add_indicators); sliced to the plot window here
    intraday     — True for 1D/5D (2 panels instead of 4; see module docstring)
    equity_hours — True (default) hides bars outside US equity trading hours
                   on intraday charts. Pass False for futures, which trade
                   nearly 24h — hiding 16:00–09:30 would delete most of a
                   commodity session.
    """
    if intraday:
        rows, row_heights = 2, [0.75, 0.25]
        titles = ("", "Volume")
    else:
        rows, row_heights = 4, [0.5, 0.15, 0.2, 0.15]
        titles = ("", "Volume", "RSI (14)", "ATR (14)")

    fig = make_subplots(
        rows=rows,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.05,
        row_heights=row_heights,
        subplot_titles=titles,
    )

    # --- Row 1: price candlesticks ---
    fig.add_trace(
        go.Candlestick(
            x=plot_df.index,
            open=plot_df["Open"],
            high=plot_df["High"],
            low=plot_df["Low"],
            close=plot_df["Close"],
            increasing_line_color=COLORS["up"],
            decreasing_line_color=COLORS["down"],
            name=ticker,
            showlegend=False,
        ),
        row=1, col=1,
    )

    # --- Row 2: volume ---
    fig.add_trace(
        go.Bar(
            x=plot_df.index,
            y=plot_df["Volume"],
            marker_color=COLORS["volume"],
            name="Volume",
            showlegend=False,
        ),
        row=2, col=1,
    )

    if not intraday and not daily_ind.empty:
        # Slice the daily indicator frame to the charted window so overlay
        # lines align with the candles.
        window = daily_ind.loc[daily_ind.index >= plot_df.index[0]]

        # MA overlays on the price panel.
        for w, key in [(20, "sma20"), (50, "sma50"), (200, "sma200")]:
            fig.add_trace(
                go.Scatter(
                    x=window.index,
                    y=window[f"SMA{w}"],
                    line=dict(color=COLORS[key], width=1.5),
                    name=f"SMA {w}",
                ),
                row=1, col=1,
            )

        # 20-day average volume line on the volume panel.
        fig.add_trace(
            go.Scatter(
                x=window.index,
                y=window["VolumeSMA20"],
                line=dict(color=COLORS["vol_avg"], width=1.5),
                name="20d avg vol",
            ),
            row=2, col=1,
        )

        # --- Row 3: RSI with 30/70 overbought/oversold reference zone ---
        fig.add_hrect(y0=30, y1=70, fillcolor=COLORS["band"],
                      line_width=0, row=3, col=1)
        fig.add_hline(y=70, line_dash="dot", line_color=COLORS["down"],
                      line_width=1, row=3, col=1)
        fig.add_hline(y=30, line_dash="dot", line_color=COLORS["up"],
                      line_width=1, row=3, col=1)
        fig.add_trace(
            go.Scatter(
                x=window.index, y=window["RSI"],
                line=dict(color=COLORS["rsi"], width=1.5),
                name="RSI", showlegend=False,
            ),
            row=3, col=1,
        )

        # --- Row 4: ATR ---
        fig.add_trace(
            go.Scatter(
                x=window.index, y=window["ATR"],
                line=dict(color=COLORS["atr"], width=1.5),
                name="ATR", showlegend=False,
            ),
            row=4, col=1,
        )

    # --- Global styling ---
    fig.update_layout(
        height=480 if intraday else 820,
        margin=dict(l=10, r=10, t=40, b=10),
        xaxis_rangeslider_visible=False,  # candlestick default slider wastes space
        legend=dict(orientation="h", yanchor="bottom", y=1.01, x=0),
        hovermode="x unified",
        template="plotly_white",
        title=dict(text=f"{ticker} — {timeframe}", x=0.5, font=dict(size=15)),
    )
    # Muted grid on every panel.
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(gridcolor="rgba(138, 148, 166, 0.2)")

    if intraday:
        # Hide overnight/weekend gaps between trading sessions. The hourly
        # break only applies to US-equity-hours instruments (see docstring).
        breaks = [dict(bounds=["sat", "mon"])]
        if equity_hours:
            breaks.append(dict(bounds=[16, 9.5], pattern="hour"))  # outside US RTH
        fig.update_xaxes(rangebreaks=breaks)
    else:
        # Remove weekend gaps so daily candles are contiguous.
        fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
        fig.update_yaxes(range=[0, 100], row=3, col=1)  # RSI is bounded 0-100

    return fig
