# 🎯 02 — Confluence Scoring, Patterns & AI Sentiment

> **Source Files:** [core/confluence_engine.py](../core/confluence_engine.py) · [core/pattern_detector.py](../core/pattern_detector.py) · [core/sentiment_analyzer.py](../core/sentiment_analyzer.py)

---

## 1. The 15-Point Master Confluence Matrix

No trade is taken from a single indicator. Every candidate is scored across **9 independent checks** (`0` to `15` points):

| # | Layer / Check | Max Points | Scoring Criteria |
|---|---|---|---|
| 1 | **Market Regime Alignment** | `2` | `2` if Strong/Weak Trend matches; `1` if Ranging; `0` if Volatile Chop |
| 2 | **Higher Timeframe (`1d`) Trend** | `1` | `1` if `Close > EMA(55)` (for Long) or `Close < EMA(55)` (for Short) |
| 3 | **Primary Timeframe Signal** | `3` | `EMA(8/21/55)` alignment + `RSI(14)` + `MACD` histogram + `SuperTrend(10,3)` |
| 4 | **Lower TF / Candlestick Pattern** | `1` | `1` if bullish/bearish candlestick reversal/continuation pattern detected |
| 5 | **Volume Confirmation** | `2` | **`+2`**: `Vol >= 1.5× SMA(20)` + `Price` vs `VWAP` + confirming `OBV`; **`+1`**: `Vol >= 1.2× SMA(20)` + `Price` vs `VWAP` + confirming `OBV` *(low-volume drift < 1.2× scores `0`)* |
| 6 | **AI News Sentiment** | `2` | Finance-enhanced VADER NLP score (`> +0.3` / `< -0.3` = `+1`, `> +0.5` / `< -0.5` = `+2`) |
| 7 | **Chart Pattern** | `2` | Double Bottom/Top, Swing Breakout confirmation |
| 8 | **Clear Path Ahead (S/R)** | `1` | `1` if no major Resistance (Long) or Support (Short) blocking immediate move |
| 9 | **No Earnings Shock Risk** | `1` | `1` if clear of immediate earnings-event uncertainty |
| | **TOTAL** | **`15`** | |

---

## 2. Trade Grading & Action Matrix

| Score Range | Grade | Decision | Capital Sizing Weight |
|---|---|---|---|
| **`12 – 15`** | **`A+`** | `STRONG BUY` / `STRONG SELL` | `1.5×` Base Risk |
| **`10 – 11`** | **`A`** | `BUY` / `SELL` | `1.0×` Base Risk |
| **`7 – 9`** | **`B`** | `BUY` / `SELL` *(Minimum Auto-Trade Threshold)* | `0.5×` Base Risk |
| **`5 – 6`** | **`C`** | `HOLD` (Skipped by Auto-Trader) | `0×` |
| **`0 – 4`** | **`NO TRADE`** | `NO TRADE` | `0×` |

---

## 3. Candlestick & Chart Patterns (`PatternDetector`)

### Candlestick Patterns (Last 5–10 Candles)
- **Bullish:** Hammer (`+2`), Bullish Engulfing (`+3`), Morning Star (`+3`), Three White Soldiers (`+3`), Piercing Line (`+2`), Dragonfly Doji (`+2`)
- **Bearish:** Shooting Star (`+2`), Bearish Engulfing (`+3`), Evening Star (`+3`), Three Black Crows (`+3`), Dark Cloud Cover (`+2`), Gravestone Doji (`+2`)
- **Neutral:** Doji (`body < 10%` of total candle range)

### Chart Patterns & Fast Evaluation
- **Double Bottom** (Bullish reversal: 2 swing lows within `2%`, neckline breakout)
- **Double Top** (Bearish reversal: 2 swing highs within `2%`, neckline breakdown)
- **Automatic Swing High/Low Support & Resistance Clustering**
- **Performance Optimization (`v2.0+`):** `_score_chart_pattern()` invokes `pattern_detector.chart.detect_all(df.tail(80))` directly, and `ConfluenceEngine.analyze(..., precomputed=True)` reuses causal indicators calculated once in `Backtester`.

---

## 4. Intraday Quality Gates (`ConfluenceEngine.passes_quality_filters`)
Shared identically by **AutoTrader** and **Backtester** before taking any directional intraday entry (`5m`, `15m`, `1h`):

| Rule | Condition | Action |
|---|---|---|
| **1D Counter-Trend Guard** | Intraday signal opposes Higher Timeframe (`1d`) trend (`Counter-trend setup` warning) | Requires **`Score >= 10/15` (`Grade A / A+`)** |
| **Chop / Ranging Filter** | `Sideways/Ranging` or `Volatile Chop` regime | Requires **`Score >= 9/15`** *(prevents chop whipsaws)* |
| **Extreme Volatility Filter** | `Extreme Volatility` regime | Requires **`Score >= 11/15`** |
| **MCX Morning Liquidity Gate** | Commodity before `14:00 IST` (pre-Europe/US overlap) | Requires **`Score >= 9/15`** |
| **MCX Pre-Close Cutoff** | Commodity at or after `22:45 IST` (ahead of `23:30` close) | New entries paused |

---

## 5. Weighted Index Constituent Breadth (`IndexBreadthEngine`)
- Analyzes heavyweight stocks for **`NIFTY`**, **`BANKNIFTY`**, and **`SENSEX`** (`VWAP`, `EMA 8/21`, `RSI`, `Day %`):
  - **Fakeout Filter:** Blocks `LONG` index trades if weighted breadth `<= -15%`, and blocks `SHORT` index trades if breadth `>= +15%`.
  - **Conviction Boost:** Upgrades Confluence by `+1` (`|breadth| >= 45%`) or `+2` (`|breadth| >= 65%`) when constituents strongly confirm.

---

## 6. AI News Sentiment (`SentimentAnalyzer`) & Market-Aligned Live Wiring
- **100% Free & Offline:** Uses `VADER` enhanced with 30+ financial keywords (`bullish`, `bearish`, `surge`, `plunge`, `breakout`, `upgrade`, `downgrade`, `outperform`, etc.).
- **Free RSS Feeds:** Yahoo Finance, Economic Times Markets, Moneycontrol, Livemint, BBC Business, CNBC.
- **Recency Weighting:** Headlines from last `6h = 3×`, `12h = 2×`, `48h = 1×`.
- **Market-Aligned AutoTrader & API Wiring (`v2.2`):**
  - **Indian Indices & Equities:** AutoTrader and `/api/stock/{symbol}/analysis` feed `get_market_mood("india")` (300s TTL cache) for Indices (`NIFTY`, `BANKNIFTY`, `SENSEX`) and 15m-cached per-ticker `SentimentAnalyzer.analyze(symbol)` with `"india"` fallback for NSE Stocks.
  - **MCX Commodities:** `CRUDEOIL`, `GOLD`, `SILVER`, `NATURALGAS` use `get_market_mood("global")`.
  - **Index Spot Futures Volume Enrichment (`FUTIDX`):** `DataFetcher._enrich_index_spot_volume()` + `AngelOneBroker.resolve_index_future()` populates zero-volume Indian index spot intraday candles (`^NSEI`, `^NSEBANK`, `^BSESN`) with timestamp-matched near-month futures volume (`NIFTY29DEC26FUT`, `BANKNIFTY29DEC26FUT`, `SENSEX26DECFUT` etc.) while keeping Spot OHLC prices untouched.
  - **Empirically Rejected Changes:** Multi-segment A/B backtesting showed that normalizing missing layers (`score × 15/12` or `15/13`) and forcing synthetic/lower-TF candlestick points degraded Profit Factor and Sharpe by inflating borderline setups into Grade A; both are intentionally kept disabled in favor of strict `≥ 1.2×` institutional Volume + real `FUTIDX` flow.
