# 📚 AlgoTrade AI — Algorithms & Strategies Master Index

> **Location:** `S:\AI Algorithmic Trading Tool\algorithms_and_strategies\`  
> **Purpose:** Complete, living technical reference of every algorithm, strategy rule, risk formula, and exit ladder implemented in **AlgoTrade AI**.

---

## 🗺️ System Decision Pipeline

```
  [08:50–15:50 IST: Full Market]        [15:50–23:00 IST: Commodity Only]
                 │                                       │
                 └───────────────────┬───────────────────┘
                                     ▼
                    1. Data Fetcher (15m/5m + 1d + USDINR)
                                     │
                                     ▼
                    2. Market Regime Detector (ADX + ATR + BB)
                                     │
                                     ▼
                    3. Multi-Timeframe Indicators & Patterns
                                     │
                                     ▼
                    4. AI News Sentiment (Finance VADER NLP)
                                     │
                                     ▼
                    5. 15-Point Confluence Engine (Grade A+ / A / B)
                                     │
                                     ▼
                    6. F&O / MCX Option Chain & Strike Selector
                                     │
                                     ▼
                    7. Risk Manager (Half-Kelly / MIS Leverage / 1-per-Asset)
                                     │
                                     ▼
                    8. Progressive Profit-Lock Ladder + Reversal Guardian
```

---

## 📂 Detailed Strategy Documents

| File | What It Covers | Linked Code |
|---|---|---|
| **[01_market_regime_and_indicators.md](01_market_regime_and_indicators.md)** | `ADX(14)`, `ATR(14)`, `BB(20,2)`, `EMA(8,21,55,200)`, `RSI`, `MACD`, `SuperTrend`, `OBV`, `VWAP`, and Regime Classification | [regime_detector.py](../core/regime_detector.py), [indicators.py](../core/indicators.py) |
| **[02_confluence_scoring_and_patterns.md](02_confluence_scoring_and_patterns.md)** | 15-Point Confluence Matrix, `A+`/`A`/`B`/`C` Grading, Candlestick & Chart Patterns, AI Sentiment | [confluence_engine.py](../core/confluence_engine.py), [pattern_detector.py](../core/pattern_detector.py), [sentiment_analyzer.py](../core/sentiment_analyzer.py) |
| **[03_fno_and_mcx_options_strategy.md](03_fno_and_mcx_options_strategy.md)** | `NIFTY`, `BANKNIFTY`, `SENSEX`, `FINNIFTY` + MCX `CRUDEOIL`, `GOLD`, `SILVER`, `NATURALGAS` Option Chain, Expiry Calendar, IVs & Hybrid `BOTH` (`INTRADAY` + `SWING`) | [fno_engine.py](../core/fno_engine.py) |
| **[04_risk_exit_and_reversal_guardian.md](04_risk_exit_and_reversal_guardian.md)** | Half-Kelly Sizing, MIS `5x` Leverage, `3:15 PM` Sq-Off, Shakeout-Free Progressive Profit-Lock Ladder (`T1`/`Mid`/`T2`/`34% Runner`), Reversal Guardian & Cooldowns | [risk_manager.py](../core/risk_manager.py), [paper_trader.py](../core/paper_trader.py), [auto_trader.py](../core/auto_trader.py) |

---

## 📝 Strategy & Feature Changelog

| Version | Date | Key Addition / Improvement |
|---|---|---|
| **v1.0** | `2026-11-23` | Core 6-layer Confluence Engine, Regime Detector, Pattern Detector, VADER Sentiment, SQLite Paper Trader, Backtester, Streamlit UI |
| **v1.1** | `2026-11-26` | F&O Option Chain (`NIFTY`, `BANKNIFTY`, `FINNIFTY`, `SENSEX`) + Autonomous `AutoTrader` + `15m`/`5m` Intraday Multi-Timeframe Scan + `10s` UI Auto-Refresh |
| **v1.2** | `2026-11-26` | Equity Intraday `MIS 5x` Leverage + `15:15–15:30 IST` MIS Auto Square-Off + Persistent `autotrader_config.json` |
| **v1.3** | `2026-11-26` | MCX Commodity Option Chain (`CRUDEOIL`, `GOLD`, `SILVER`, `NATURALGAS`) in INR (`₹`) via `USDINR=X`, Calibrated Commodity IVs (`42%`/`55%`/`18%`/`28%`), Official MCX Expiry Calendar, IST Schedule (`08:50–15:50` Full, `15:50–23:00` Commodity-Only) |
| **v1.4** | `2026-11-26` | Smart Reversal Guardian (`+15%` Breakeven Lock + 2-Cycle Opposite Confluence + Macro News Shock Exit) + History Event `Flag` column |
| **v1.5** | `2026-11-27` | Hybrid F&O Exit Strategy (`BOTH`: `INTRADAY` `-15/+15/+28%` + `SWING` `-28/+35/+75%`) + `1 F&O per Asset` Lock + Deep-ITM Black-Scholes Fallback + Shakeout-Free 4-Stage Progressive Profit-Lock Ladder (`34%` Trailing Runner) |
