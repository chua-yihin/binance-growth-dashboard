"""Binance growth dashboard. Reads only data/marts/*.parquet (refreshed daily by GitHub Actions)."""

from __future__ import annotations

import math
from datetime import timedelta
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

MARTS = Path(__file__).resolve().parents[1] / "data" / "marts"
REPO_URL = "https://github.com/chua-yihin/binance-growth-dashboard"

# Validated categorical slots (blue, orange, aqua) + ink / grid tokens.
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
UP, DOWN = "#257de0", "#ec4647"  # diverging poles: gain / loss
INK, INK_2, GRID, AXIS, MUTED = "#191919", "#666666", "#e7e7e7", "#c2c2c2", "#c9c9c9"

st.set_page_config(page_title="Binance Growth Dashboard", page_icon="📈", layout="wide")


@st.cache_data(ttl=3600)
def load(name: str) -> pd.DataFrame:
    return pd.read_parquet(MARTS / f"{name}.parquet")


def usd(x: float | None, digits: int = 2) -> str:
    if x is None or pd.isna(x):
        return "–"
    for div, suffix in ((1e9, " bn"), (1e6, " m"), (1e3, " k")):
        if abs(x) >= div:
            return f"${x / div:,.{digits}f}{suffix}"
    return f"${x:,.0f}"


def style(fig: go.Figure, height: int = 380, y_title: str = "", y_format: str | None = None) -> go.Figure:
    fig.update_layout(
        template="plotly_white",
        height=height,
        margin=dict(l=8, r=90, t=10, b=8),
        font=dict(family='system-ui, -apple-system, "Segoe UI", sans-serif', color=INK_2, size=13),
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, title_text=""),
        hoverlabel=dict(bgcolor="white", font_color=INK),
    )
    fig.update_xaxes(showgrid=False, linecolor=AXIS, ticks="outside", tickcolor=AXIS)
    fig.update_yaxes(gridcolor=GRID, zeroline=False, title_text=y_title, tickformat=y_format)
    return fig


def end_label(fig: go.Figure, x, y, text: str) -> None:
    """Direct label at the end of a line (text in ink, not the series colour)."""
    fig.add_annotation(x=x, y=y, text=text, showarrow=False, xanchor="left", xshift=6, font=dict(color=INK, size=12))


market = load("mart_market_daily")
movers = load("mart_top_movers_daily")
conc = load("mart_concentration_daily")
listings = load("mart_new_listings")
delistings = load("mart_delistings")
cohorts = load("mart_listing_cohorts")
cohort_daily = load("mart_listing_cohort_daily")
prices = load("mart_price_history")
status = load("mart_pipeline_status").iloc[0]

for df, col in ((market, "date"), (conc, "date"), (prices, "date")):
    df[col] = pd.to_datetime(df[col])

tracking_start = pd.Timestamp(status["tracking_start_date"])
built = pd.Timestamp(status["built_at_utc"])
built = built.tz_localize("UTC") if built.tzinfo is None else built.tz_convert("UTC")

# ---------------------------------------------------------------- header
st.title("Binance Growth Dashboard")
st.caption(
    "How big is Binance spot trading in USDT pairs, who is moving, is activity concentrating, "
    f"and do new listings keep their volume? Refreshed daily at 01:15 UTC by GitHub Actions. "
    f"[Source code]({REPO_URL})"
)
st.info(
    f"**New-listing detection started on {tracking_start:%d %b %Y}** (the first pipeline run). "
    "A listing is counted when a pair shows up as TRADING and was not in the previous day's snapshot. "
    "Market history before that date comes from a one-off 365-day backfill of the top 50 USDT pairs.",
    icon="ℹ️",
)

# ---------------------------------------------------------------- overview
st.header("Overview")
latest = market.iloc[-1]
month_start = pd.Timestamp(status["latest_snapshot_date"]).replace(day=1).date()
new_this_month = int((pd.to_datetime(listings["listing_date"]).dt.date >= month_start).sum())
c1, c2, c3, c4 = st.columns(4)
c1.metric(
    f"Total USDT volume ({latest['date']:%d %b})",
    usd(latest["total_quote_volume"]),
    help="Sum of quote volume (USDT) across every USDT pair for the latest full UTC day.",
)
chg = latest["change_vs_7d_pct"]
c2.metric(
    "Change vs 7 days ago (same pairs)",
    "–" if pd.isna(chg) else f"{chg:+.1%}",
    help="Same pairs on both days, so pairs added to tracking do not inflate growth.",
)
c3.metric(
    f"New listings in {pd.Timestamp(month_start):%B}",
    new_this_month,
    help=f"Detected by daily snapshot diff since {tracking_start:%d %b %Y}.",
)
c4.metric(
    f"Last updated ({built:%d %b %Y})",
    f"{built:%H:%M} UTC",
    help=f"{built.tz_convert('Asia/Singapore'):%d %b %Y, %H:%M} Singapore time",
)
st.caption(
    f"{built.tz_convert('Asia/Singapore'):%d %b %Y, %H:%M} Singapore time · "
    f"{int(status['snapshots_collected'])} daily snapshot(s) collected · "
    f"last kline source: {status['last_kline_sources']}"
)

# ---------------------------------------------------------------- market trend
st.header("Market trend")
st.caption("Total daily USDT quote volume (UTC days) with 7-day and 30-day moving averages.")
range_choice = st.radio(
    "Range", ["30 days", "90 days", "1 year", "All"], index=2, horizontal=True, label_visibility="collapsed"
)
days = {"30 days": 30, "90 days": 90, "1 year": 365, "All": 10_000}[range_choice]
m = market[market["date"] > market["date"].max() - timedelta(days=days)]
fig = go.Figure()
fig.add_trace(
    go.Scatter(
        x=m["date"],
        y=m["total_quote_volume"] / 1e9,
        name="Daily volume",
        mode="lines",
        line=dict(color=BLUE, width=1),
        opacity=0.45,
        hovertemplate="%{y:$,.2f} bn",
    )
)
fig.add_trace(
    go.Scatter(
        x=m["date"],
        y=m["ma_7d"] / 1e9,
        name="7-day average",
        mode="lines",
        line=dict(color=ORANGE, width=2),
        hovertemplate="%{y:$,.2f} bn",
    )
)
fig.add_trace(
    go.Scatter(
        x=m["date"],
        y=m["ma_30d"] / 1e9,
        name="30-day average",
        mode="lines",
        line=dict(color=AQUA, width=2),
        hovertemplate="%{y:$,.2f} bn",
    )
)
last = m.iloc[-1]
end_label(fig, last["date"], last["ma_7d"] / 1e9, "7d avg")
end_label(fig, last["date"], last["ma_30d"] / 1e9, "30d avg")
if m["date"].min() < tracking_start:
    fig.add_vline(x=tracking_start, line=dict(color=AXIS, width=1, dash="dot"))
    fig.add_annotation(
        x=tracking_start,
        y=1,
        yref="paper",
        text="all USDT pairs from here",
        showarrow=False,
        xanchor="right",
        xshift=-4,
        font=dict(size=11, color=INK_2),
    )
style(fig, y_title="USDT per day (billions)", y_format="$,.0f")
fig.update_yaxes(ticksuffix=" bn", rangemode="tozero")
st.plotly_chart(fig, width="stretch")
st.caption(
    "Before the dotted line only the top 50 USDT pairs are counted (about 91% of volume), "
    "so the level steps up slightly when full tracking begins."
)

# ---------------------------------------------------------------- top movers
st.header("Top movers")
snap_dates = sorted(movers["snapshot_date"].unique(), reverse=True)
snap = st.selectbox("Snapshot", snap_dates, format_func=lambda d: pd.Timestamp(d).strftime("%d %b %Y"))
day = movers[movers["snapshot_date"] == snap]
st.caption(
    "Rolling 24h window ending at the 01:15 UTC pull. Gainers and losers need at least $1 m of 24h volume, "
    "so tiny illiquid pairs do not dominate."
)
cols = st.columns(3)
col_cfg = {
    "rank": st.column_config.NumberColumn("#", width="small"),
    "symbol": "Pair",
    "price_change_percent": st.column_config.NumberColumn("24h change", format="%+.2f%%"),
    "quote_volume": st.column_config.NumberColumn("24h volume (USDT)", format="compact"),
}
for col, (key, title) in zip(
    cols, (("volume", "By volume"), ("gainers", "Biggest gainers"), ("losers", "Biggest losers")), strict=True
):
    with col:
        st.subheader(title)
        t = day[day["ranking"] == key][["rank", "symbol", "price_change_percent", "quote_volume"]]
        st.dataframe(t, hide_index=True, column_config=col_cfg, width="stretch")

# ---------------------------------------------------------------- new listings
st.header("New listings")
st.caption(
    f"Detected live by diffing daily exchangeInfo snapshots since {tracking_start:%d %b %Y}. "
    "A cohort tracks each USDT listing's volume over its first 30 trading days (day 1 = first daily candle)."
)
show_inferred = st.toggle(
    "Include pre-tracking listings inferred from the backfill",
    value=len(listings) == 0,
    help="Pairs in today's top 50 whose first daily candle falls inside the 365-day backfill. "
    "Only listings that grew into the top 50 are visible, so this view flatters listings (survivorship bias).",
)
methods = ["snapshot_diff", "first_candle_backfill"] if show_inferred else ["snapshot_diff"]
coh = cohorts[cohorts["detection_method"].isin(methods)]
cd = cohort_daily[cohort_daily["detection_method"].isin(methods)]
k1, k2, k3 = st.columns(3)
k1.metric("Detected since tracking began", len(listings))
k2.metric("USDT listings in cohort view", len(coh))
w = coh["week4_vs_week1"].dropna()
k3.metric(
    "Median week-4 / week-1 volume",
    "–" if w.empty else f"{w.median():.2f}×",
    help="Above 1× = the listing traded more in its 4th week than its 1st. Needs 28 days of data.",
)

if cd.empty:
    st.info("No new USDT listings detected yet. The first ones will appear the day after a pair is listed.")
else:
    fig = go.Figure()
    for sym, g in cd.groupby("symbol"):
        fig.add_trace(
            go.Scatter(
                x=g["day_number"],
                y=g["quote_volume"] / 1e6,
                mode="lines",
                name=sym,
                line=dict(color=MUTED, width=1),
                showlegend=False,
                hovertemplate=f"{sym}<br>day %{{x}}: $%{{y:,.1f}} m<extra></extra>",
            )
        )
    med = cd.groupby("day_number")["quote_volume"].median().reset_index()
    fig.add_trace(
        go.Scatter(
            x=med["day_number"],
            y=med["quote_volume"] / 1e6,
            mode="lines",
            name="Median listing",
            line=dict(color=BLUE, width=3),
            hovertemplate="median, day %{x}: $%{y:,.1f} m<extra></extra>",
        )
    )
    end_label(fig, med["day_number"].iloc[-1], math.log10(med["quote_volume"].iloc[-1] / 1e6), "median")  # log axis
    style(fig, height=360, y_title="USDT volume per day (millions)", y_format="$,~g")
    fig.update_layout(hovermode="closest")
    ticks = [0.01, 0.1, 1, 10, 100, 1000]
    fig.update_yaxes(type="log", tickvals=ticks, ticktext=[f"${t:g} m" for t in ticks])
    fig.update_xaxes(title_text="Day since first trade", dtick=5)
    st.plotly_chart(fig, width="stretch")
    st.caption("Grey lines: individual listings (hover for name). Blue: median across listings. Log scale.")

    table = coh.assign(
        detection_method=coh["detection_method"].map(
            {"snapshot_diff": "Live snapshot diff", "first_candle_backfill": "Inferred from backfill"}
        )
    )[
        [
            "symbol",
            "listing_date",
            "detection_method",
            "days_observed",
            "volume_first_7d",
            "volume_first_30d",
            "week4_vs_week1",
            "current_status",
        ]
    ]
    st.dataframe(
        table,
        hide_index=True,
        width="stretch",
        column_config={
            "symbol": "Pair",
            "listing_date": st.column_config.DateColumn("Listed", format="D MMM YYYY"),
            "detection_method": st.column_config.TextColumn("Detected by"),
            "days_observed": st.column_config.NumberColumn("Days tracked"),
            "volume_first_7d": st.column_config.NumberColumn("Volume, first 7 days", format="compact"),
            "volume_first_30d": st.column_config.NumberColumn("Volume, first 30 days", format="compact"),
            "week4_vs_week1": st.column_config.NumberColumn("Week 4 ÷ week 1", format="%.2f×"),
            "current_status": "Status today",
        },
    )

with st.expander(f"Delistings detected ({len(delistings)})"):
    if delistings.empty:
        st.write("None yet. A delisting is a pair that disappears from exchangeInfo or moves from TRADING to BREAK.")
    else:
        st.dataframe(delistings.drop(columns=["delisting_id"]), hide_index=True, width="stretch")

# ---------------------------------------------------------------- price history
st.header("Price history")
CORE = ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"]
symbols = [s for s in CORE if s in set(prices["symbol"])] + sorted(set(prices["symbol"]) - set(CORE))
sym = st.selectbox("Pair", symbols)
p = prices[prices["symbol"] == sym]
pc1, pc2 = st.columns(2)
with pc1:
    fig = go.Figure(
        go.Scatter(
            x=p["date"],
            y=p["close_price"],
            mode="lines",
            name="Close",
            line=dict(color=BLUE, width=2),
            hovertemplate="%{y:$,.4g}<extra></extra>",
        )
    )
    style(fig, height=300, y_title="Daily close (USDT)")
    st.plotly_chart(fig, width="stretch")
with pc2:
    fig = go.Figure(
        go.Bar(
            x=p["date"],
            y=p["quote_volume"] / 1e6,
            name="Volume",
            marker_color=BLUE,
            marker_line_width=0,
            hovertemplate="$%{y:,.0f} m<extra></extra>",
        )
    )
    style(fig, height=300, y_title="Daily volume (USDT millions)", y_format="$,.0f")
    fig.update_yaxes(ticksuffix=" m")
    fig.update_layout(bargap=0.15)
    st.plotly_chart(fig, width="stretch")

# ---------------------------------------------------------------- concentration
st.header("Concentration")
st.caption(
    "Share of each day's USDT volume that comes from the 5 biggest pairs. "
    "Rising = activity concentrating in a few pairs; falling = activity spreading out."
)
c = conc[conc["date"] > conc["date"].max() - timedelta(days=days)]
fig = go.Figure()
fig.add_trace(
    go.Scatter(
        x=c["date"],
        y=c["top5_share"],
        mode="lines",
        name="Top-5 share (daily)",
        line=dict(color=BLUE, width=1),
        opacity=0.45,
        customdata=c["top5_symbols"],
        hovertemplate="%{y:.1%}<br>%{customdata}",
    )
)
fig.add_trace(
    go.Scatter(
        x=c["date"],
        y=c["top5_share_ma_30d"],
        mode="lines",
        name="30-day average",
        line=dict(color=ORANGE, width=2),
        hovertemplate="%{y:.1%}",
    )
)
end_label(fig, c["date"].iloc[-1], c["top5_share_ma_30d"].iloc[-1], "30d avg")
if c["date"].min() < tracking_start:
    fig.add_vline(x=tracking_start, line=dict(color=AXIS, width=1, dash="dot"))
style(fig, y_title="Top-5 share of volume", y_format=".0%")
st.plotly_chart(fig, width="stretch")
st.caption(
    f"Latest top 5: {c['top5_symbols'].iloc[-1]}. Stablecoin pairs such as USDC/USDT count as volume. "
    "Before the dotted line the denominator is the top 50 pairs only, which slightly overstates the share."
)

st.divider()
st.caption(
    "Data: public Binance market data (data-api.binance.vision, fallback data.binance.vision), no API key. "
    "Not investment advice."
)
