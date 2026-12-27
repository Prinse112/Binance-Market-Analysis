import time
from datetime import datetime, timezone

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st

st.set_page_config(
    page_title="Sharjeel Prime Market Monitor",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

BASE_URL = "https://data-api.binance.vision"
ASSETS = {
    "BTC": "BTCUSDT",
    "ETH": "ETHUSDT",
    "BNB": "BNBUSDT",
    "SOL": "SOLUSDT",
    "XRP": "XRPUSDT",
    "ZEC": "ZECUSDT",
    "INIT": "INITUSDT",
    "MIRA": "MIRAUSDT",
    "EDEN": "EDENUSDT",
}
TIMEFRAMES = {"15m": "15m", "1h": "1h", "4h": "4h", "1d": "1d"}
INTERVAL_MS = {"15m": 900_000, "1h": 3_600_000, "4h": 14_400_000, "1d": 86_400_000}


class MarketDataError(Exception):
    pass


@st.cache_data(ttl=60, show_spinner=False)
def get_klines(symbol: str, interval: str, limit: int = 250) -> pd.DataFrame:
    """Fetch public Binance candles. No account/API key is used."""
    try:
        response = requests.get(
            f"{BASE_URL}/api/v3/klines",
            params={"symbol": symbol, "interval": interval, "limit": limit},
            timeout=12,
            headers={"User-Agent": "EducationalCryptoMarketMonitor/1.0"},
        )
        response.raise_for_status()
        payload = response.json()
    except requests.RequestException as exc:
        raise MarketDataError(f"Could not reach Binance public market data: {exc}") from exc

    if isinstance(payload, dict) and payload.get("code"):
        raise MarketDataError(payload.get("msg", "Binance returned an API error."))
    if not isinstance(payload, list) or not payload:
        raise MarketDataError("No candle data was returned for this market.")

    columns = [
        "open_time", "open", "high", "low", "close", "volume",
        "close_time", "quote_volume", "trades", "taker_buy_base",
        "taker_buy_quote", "ignore",
    ]
    df = pd.DataFrame(payload, columns=columns)
    numeric = ["open", "high", "low", "close", "volume", "quote_volume"]
    for col in numeric:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["open_time"] = pd.to_datetime(df["open_time"], unit="ms", utc=True)
    df["close_time"] = pd.to_numeric(df["close_time"], errors="coerce")
    df = df.dropna(subset=["open", "high", "low", "close", "volume"]).copy()

    # Exclude the currently-forming candle so calculations use completed candles only.
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    df = df[df["close_time"] < now_ms]
    return df.reset_index(drop=True)


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    close = out["close"]
    out["ema20"] = close.ewm(span=20, adjust=False).mean()
    out["ema50"] = close.ewm(span=50, adjust=False).mean()
    out["ema100"] = close.ewm(span=100, adjust=False).mean()
    out["ema200"] = close.ewm(span=200, adjust=False).mean()

    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    avg_loss = loss.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    rs = avg_gain / avg_loss.replace(0, float("nan"))
    out["rsi14"] = 100 - (100 / (1 + rs))
    out.loc[(avg_loss == 0) & (avg_gain > 0), "rsi14"] = 100
    out.loc[(avg_gain == 0) & (avg_loss > 0), "rsi14"] = 0

    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    out["macd"] = ema12 - ema26
    out["macd_signal"] = out["macd"].ewm(span=9, adjust=False).mean()
    out["macd_hist"] = out["macd"] - out["macd_signal"]

    prev_close = close.shift(1)
    tr = pd.concat(
        [
            out["high"] - out["low"],
            (out["high"] - prev_close).abs(),
            (out["low"] - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    out["atr14"] = tr.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    out["volume_ma20"] = out["volume"].rolling(20).mean()
    out["bb_mid"] = close.rolling(20).mean()
    bb_std = close.rolling(20).std()
    out["bb_upper"] = out["bb_mid"] + 2 * bb_std
    out["bb_lower"] = out["bb_mid"] - 2 * bb_std
    return out


def describe_condition(row: pd.Series) -> str:
    values = [row.get("ema20"), row.get("ema50"), row.get("ema200"), row.get("close")]
    if any(pd.isna(v) for v in values):
        return "Insufficient history"
    if row["close"] > row["ema20"] > row["ema50"] > row["ema200"]:
        return "Bullish EMA alignment"
    if row["close"] < row["ema20"] < row["ema50"] < row["ema200"]:
        return "Bearish EMA alignment"
    return "Mixed / ranging"


def fmt_price(value: float) -> str:
    if pd.isna(value):
        return "—"
    if abs(value) >= 1000:
        return f"{value:,.2f}"
    if abs(value) >= 1:
        return f"{value:,.4f}"
    return f"{value:.8f}"


def metric_delta_pct(df: pd.DataFrame) -> float:
    if len(df) < 2 or df["close"].iloc[-2] == 0:
        return float("nan")
    return (df["close"].iloc[-1] / df["close"].iloc[-2] - 1) * 100


def candle_chart(df: pd.DataFrame, symbol: str, interval: str):
    fig = go.Figure(
        data=[
            go.Candlestick(
                x=df["open_time"],
                open=df["open"],
                high=df["high"],
                low=df["low"],
                close=df["close"],
                name=symbol,
            ),
            go.Scatter(x=df["open_time"], y=df["ema20"], name="EMA 20", line=dict(width=1)),
            go.Scatter(x=df["open_time"], y=df["ema50"], name="EMA 50", line=dict(width=1)),
            go.Scatter(x=df["open_time"], y=df["ema200"], name="EMA 200", line=dict(width=1)),
        ]
    )
    fig.update_layout(
        template="plotly_dark",
        height=560,
        margin=dict(l=10, r=10, t=35, b=10),
        title=f"{symbol} · {interval} · completed candles",
        xaxis_rangeslider_visible=False,
        legend=dict(orientation="h", y=1.02, x=0),
        paper_bgcolor="#0b1220",
        plot_bgcolor="#0b1220",
    )
    return fig


def get_summary(symbol: str, interval: str):
    df = add_indicators(get_klines(symbol, interval, 230))
    if df.empty:
        raise MarketDataError("No completed candles are available yet.")
    row = df.iloc[-1]
    return {
        "price": row["close"],
        "change": metric_delta_pct(df),
        "condition": describe_condition(row),
        "rsi": row["rsi14"],
        "macd_state": "Above signal" if row["macd"] > row["macd_signal"] else "Below signal",
        "volume_state": "Above 20-candle average"
        if pd.notna(row["volume_ma20"]) and row["volume"] > row["volume_ma20"]
        else "At/below 20-candle average",
        "updated": row["open_time"],
    }


st.markdown(
    """
    <style>
    .stApp { background: #080e19; }
    [data-testid="stSidebar"] { background: #0d1727; }
    .block-container { padding-top: 1.4rem; }
    div[data-testid="stMetric"] {
        background: #111d2e; border: 1px solid #24344a;
        padding: 14px 16px; border-radius: 12px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("📊 Sharjeel Prime Market Monitor")
st.caption("Advanced educational market analysis · Binance public data · No trading or account connection")

with st.sidebar:
    st.header("Market controls")
    asset = st.selectbox("Cryptocurrency", list(ASSETS.keys()), index=0)
    chart_tf = st.selectbox("Chart timeframe", list(TIMEFRAMES.keys()), index=1)
    st.markdown("---")
    st.caption("Tracked markets")
    st.write(", ".join(ASSETS.keys()))
    if st.button("Refresh market data", use_container_width=True):
        st.cache_data.clear()
        st.rerun()
    st.caption("Data is cached for 60 seconds.")

symbol = ASSETS[asset]
st.subheader(f"{asset} / USDT")
try:
    active_df = add_indicators(get_klines(symbol, TIMEFRAMES[chart_tf], 250))
    if active_df.empty:
        raise MarketDataError("No completed candles available.")
    latest = active_df.iloc[-1]
    change = metric_delta_pct(active_df)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Last completed close", fmt_price(latest["close"]), f"{change:+.2f}%" if pd.notna(change) else None)
    c2.metric("RSI (14)", f"{latest['rsi14']:.1f}" if pd.notna(latest["rsi14"]) else "—")
    c3.metric("ATR (14)", fmt_price(latest["atr14"]))
    c4.metric("EMA structure", describe_condition(latest))

    st.plotly_chart(candle_chart(active_df.tail(180), symbol, chart_tf), use_container_width=True)

    st.subheader("Indicator readings")
    a, b, c = st.columns(3)
    a.metric("MACD", f"{latest['macd']:.6g}" if pd.notna(latest["macd"]) else "—")
    b.metric("MACD signal", f"{latest['macd_signal']:.6g}" if pd.notna(latest["macd_signal"]) else "—")
    c.metric("Volume", f"{latest['volume']:,.3f}")
    d, e, f = st.columns(3)
    d.metric("EMA 20", fmt_price(latest["ema20"]))
    e.metric("EMA 50", fmt_price(latest["ema50"]))
    f.metric("EMA 200", fmt_price(latest["ema200"]))

    st.info(
        f"**Educational reading:** {describe_condition(latest)}. "
        f"MACD is {('above' if latest['macd'] > latest['macd_signal'] else 'below')} its signal line. "
        f"Volume is {('above' if latest['volume'] > latest['volume_ma20'] else 'at or below')} its 20-candle average. "
        "These observations are not buy/sell instructions."
    )

    with st.expander("View recent candle data"):
        view = active_df.tail(30)[["open_time", "open", "high", "low", "close", "volume", "rsi14"]].copy()
        view["open_time"] = view["open_time"].dt.strftime("%Y-%m-%d %H:%M UTC")
        st.dataframe(view.iloc[::-1], use_container_width=True, hide_index=True)

except MarketDataError as exc:
    st.error(str(exc))
    st.caption("The selected symbol may not be listed on Binance Spot, or the public API may be temporarily unavailable.")

st.markdown("---")
st.subheader("Multi-timeframe overview")
st.caption(f"{asset} · latest completed candle on each timeframe")
rows = []
for label, interval in TIMEFRAMES.items():
    try:
        summary = get_summary(symbol, interval)
        rows.append({
            "Timeframe": label,
            "Last close": fmt_price(summary["price"]),
            "Previous candle change": f"{summary['change']:+.2f}%" if pd.notna(summary["change"]) else "—",
            "EMA condition": summary["condition"],
            "RSI 14": f"{summary['rsi']:.1f}" if pd.notna(summary["rsi"]) else "—",
            "MACD": summary["macd_state"],
            "Volume": summary["volume_state"],
            "Candle open time": summary["updated"].strftime("%Y-%m-%d %H:%M UTC"),
        })
    except MarketDataError as exc:
        rows.append({"Timeframe": label, "Data status": str(exc)})
if rows:
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

st.markdown("---")
st.subheader("Tracked market availability")
availability = []
for ticker, pair in ASSETS.items():
    try:
        # One lightweight ticker-price request per asset to confirm pair availability.
        r = requests.get(
            f"{BASE_URL}/api/v3/ticker/price",
            params={"symbol": pair},
            timeout=8,
            headers={"User-Agent": "EducationalCryptoMarketMonitor/1.0"},
        )
        if r.ok:
            data = r.json()
            availability.append({"Asset": ticker, "Binance Spot pair": pair, "Status": "Available", "Last price": fmt_price(float(data["price"]))})
        else:
            availability.append({"Asset": ticker, "Binance Spot pair": pair, "Status": "Not available / API error", "Last price": "—"})
    except requests.RequestException:
        availability.append({"Asset": ticker, "Binance Spot pair": pair, "Status": "Connection error", "Last price": "—"})
st.dataframe(pd.DataFrame(availability), use_container_width=True, hide_index=True)

st.caption(
    "Data source: Binance public Spot REST API. Indicators are calculated from completed candles. "
    "This dashboard is educational, can contain data delays/errors, and is not financial advice or a trading recommendation. "
    "Always verify market data independently."
)
