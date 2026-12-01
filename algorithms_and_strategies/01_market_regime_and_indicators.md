# 📊 01 — Market Regime Detection & Technical Indicators

> **Source Files:** [core/regime_detector.py](../core/regime_detector.py) · [core/indicators.py](../core/indicators.py) · [core/data_fetcher.py](../core/data_fetcher.py)

---

## 1. Data Feeds & Cache TTL (`AngelOneBroker` + `DataFetcher`)
- **Primary Source (NSE Equities, Indices & MCX Commodities):** **Angel One SmartAPI** ([broker_angelone.py](../core/broker_angelone.py)) — live `SmartWebSocketV2` ticks + REST `ltpData`, `getMarketData("FULL")`, and `getCandleData` (serialized `0.55s` rate lock + `AB1004`/`AB1019`/`AB1021` retry).
  - MCX proxy tickers (`GC=F`, `SI=F`, `CL=F`, `NG=F`) resolve automatically via `resolve_mcx_future()` to liquid `MCX FUTCOM` contracts (`GOLD`, `SILVER`, `CRUDEOIL`, `NATURALGAS`), skipping USD COMEX fallback so INR prices never mix with USD.
- **Secondary Fallback (Non-MCX Symbols / Offline):** `yfinance` (free market history when Angel One is unavailable).
- **Cache Expiration (TTL) & Lookbacks (`DataFetcher`):**
  - Intraday candles (`1m`, `5m`, `15m`, `30m`, `1h`): **`60 seconds`** (`1 minute`), `days_map` supports `"1d"`, `"5d"`, `"1mo"`, `"2mo"`, `"60d"`, `"3mo"`, `"6mo"`, `"1y"`, `"2y"`.
  - Daily candles (`1d`): **`300 seconds`** (`5 minutes`).
  - `get_realtime_price()`: **Live WebSocket tick → Angel One REST → yfinance** (no stale CSV cache).
- **Multi-Timeframe Pairing (`AutoTrader` & `Backtester`):**
  - `5m` mode → `5d` of `5m` candles (primary) + `6mo` of `1d` candles (higher TF)
  - `15m` mode *(recommended)* → `1mo` (live) / `60d` (backtest) of `15m` candles + `6mo`/`1y` of `1d` candles (higher TF)
  - `1d` mode → `6mo`–`2y` of `1d` candles

---

## 2. Market Regime Classifier (`RegimeDetector`)

The Regime Detector prevents applying trend-following rules in choppy sideways markets.

### Inputs
- `ADX(14)` (Trend strength + `DI+` / `DI-`)
- `ATR(14)` percentile rank over last `50` candles
- `Bollinger Band Width` (`(Upper - Lower) / Middle`) percentile rank over last `50` candles
- `EMA(55)` vs `Close` for trend direction

### Classification Rules

| Condition | Detected Regime | Recommended Strategy | Size Multiplier |
|---|---|---|---|
| `ATR_pct > 90` | **Extreme Volatility** | `NO_TRADE` / Caution | `0.5×` |
| `ADX > 25` & `ATR_pct > 60` & `DI+ > DI-` | **Strong Uptrend** | `TREND_FOLLOWING` | `1.2×` |
| `ADX > 25` & `ATR_pct > 60` & `DI- > DI+` | **Strong Downtrend** | `TREND_FOLLOWING` | `1.2×` |
| `20 < ADX <= 25` | **Weak Uptrend / Downtrend** | `TREND_FOLLOWING` | `0.8×` |
| `ADX <= 20` & `BB_pct < 40` | **Sideways / Ranging** | `MEAN_REVERSION` | `0.7×` |
| `ADX <= 20` & `BB_pct > 70` | **Volatile Chop** | `NO_TRADE` (Sit out) | `0.0×` |

---

## 3. Technical Indicators Calculated (`16+` Indicators)

| Category | Indicator | Parameters | Purpose |
|---|---|---|---|
| **Trend** | `EMA` | `8`, `21`, `55`, `200` | Fast momentum, pullback zone, major & long-term trend |
| **Trend** | `SMA` | `20`, `50`, `200` | Classical moving average levels |
| **Trend** | `SuperTrend` | Period `10`, Multiplier `3.0` | Dynamic trend direction (`+1` / `-1`) |
| **Trend** | `Ichimoku Cloud` | `9, 26, 52` | Cloud support/resistance (`Tenkan`, `Kijun`, `Senkou A/B`) |
| **Momentum** | `RSI` | `14` | Bullish (`50–75`), Oversold (`<30`), Overbought (`>70`) |
| **Momentum** | `MACD` | `12, 26, 9` | Momentum crossovers & histogram direction |
| **Momentum** | `Stochastic` | `14, 3, 3` | Mean-reversion `%K` / `%D` crosses (`<20` / `>80`) |
| **Volatility** | `Bollinger Bands` | `20, 2.0` | Squeeze/expansion & mean-reversion bands |
| **Volatility** | `ATR` | `14` | Adaptive Stop-Loss & Target sizing |
| **Trend Strength** | `ADX` | `14` | Separates trending vs ranging regimes |
| **Volume** | `Volume SMA` | `20` | Validates breakouts (`> 1.5×` average volume) |
| **Volume** | `OBV` | Cumulative | Detects volume-price divergence |
| **Volume** | `MFI` | `14` | Volume-weighted RSI (`<20` / `>80`) |
| **Volume** | `VWAP` | Intraday | Institutional fair value anchor |
| **Levels** | `Pivot Points` | Classic | `PP`, `R1–R3`, `S1–S3` |
