# Crypto Market Monitor

A private, educational Streamlit dashboard for monitoring Binance public Spot market data.

## Supported assets

BTC, ETH, BNB, SOL, XRP, ZEC, INIT (the app checks whether each `USDT` Spot pair is currently available).

## Timeframes

15m, 1h, 4h, 1d.

## Features

- Binance public candles and ticker prices; no Binance account or trading API key.
- Candlestick chart with EMA 20, EMA 50 and EMA 200.
- RSI 14, MACD, ATR 14, Bollinger Bands and volume moving average calculations.
- Multi-timeframe overview.
- Excludes the currently-forming candle from indicator calculations.
- 60-second caching and manual refresh.
- No order placement, wallet access, leverage, or automatic trading.

## Run locally

Python 3.10 or newer is recommended.

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
streamlit run app.py
```

The app opens at `http://localhost:8501`.

## Deploy using Streamlit Community Cloud

1. Create a GitHub account if you do not already have one.
2. Create a repository and upload `app.py`, `requirements.txt`, `README.md`, and `.gitignore`.
3. Open https://share.streamlit.io/ and sign in with GitHub.
4. Choose **Create app**, select your repository, branch, and `app.py`.
5. Deploy. Streamlit provides a hosted `*.streamlit.app` address.

### Private access

Choose the app's sharing/access controls in Streamlit Community Cloud and restrict access to your own account where that feature is available on your current plan. Check current plan limits before relying on private deployment. A GitHub private repository alone does **not** automatically make the deployed app private.

Do not put passwords, API keys, or other secrets in source code. This project does not require Binance credentials.

## Binance pair availability

The app checks `BTCUSDT`, `ETHUSDT`, `BNBUSDT`, `SOLUSDT`, `XRPUSDT`, `ZECUSDT`, and `INITUSDT` against Binance Spot's public ticker endpoint. Some pairs may not be listed or may be unavailable in a region. An unavailable pair is reported rather than silently substituted.

## Limitations

- This is an educational market-monitoring tool, not a trading system.
- Technical indicators describe historical price/volume data and do not predict future prices.
- Public endpoints can be rate-limited, interrupted, or restricted by location.
- The app does not provide buy/sell recommendations or execute trades.
