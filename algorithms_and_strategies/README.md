# 📚 AlgoTrade AI — Algorithms & Strategies Master Index

> **Location:** `S:\AI Algorithmic Trading Tool\algorithms_and_strategies\`  
> **Purpose:** Complete, living technical reference of every algorithm, strategy rule, risk formula, and exit ladder implemented in **AlgoTrade AI**.

---

## 🗺️ System Decision Pipeline

```
  [09:15–15:30 IST: Full Market]        [09:00–09:15 & 15:30–23:30 IST: Commodity Only]
                 │                                       │
                 └───────────────────┬───────────────────┘
                                     ▼
                1. Angel One SmartAPI (WS V2 + REST) / DataFetcher (5m/15m + 1d)
                                     │
                                     ▼
                2. Market Regime Detector + Index Constituent Breadth
                                     │
                                     ▼
                3. Multi-Timeframe Indicators & Chart Patterns
                                     │
                                     ▼
                4. AI News Sentiment (Finance VADER NLP)
                                     │
                                     ▼
                5. 15-Point Confluence Engine + Quality Gates (HTF / Chop / MCX Window)
                                     │
                                     ▼
                6. Live NSE/BSE/MCX Option Chain & Whole-Lot Strike Selector
                                     │
                                     ▼
                7. Risk Manager (Half-Kelly / Whole-Lot Cap / 1-per-Asset / Smart Cooldown)
                                     │
                                     ▼
                8. 2s Live Socket Monitor + Progressive Profit-Lock Ladder + Reversal Guardian
```

---

## 📂 Detailed Strategy Documents

| File | What It Covers | Linked Code |
|---|---|---|
| **[01_market_regime_and_indicators.md](01_market_regime_and_indicators.md)** | Angel One + `DataFetcher` feeds, `ADX(14)`, `ATR(14)`, `BB(20,2)`, `EMA(8,21,55,200)`, `RSI`, `MACD`, `SuperTrend`, `OBV`, `VWAP`, and Regime Classification | [regime_detector.py](../core/regime_detector.py), [indicators.py](../core/indicators.py), [data_fetcher.py](../core/data_fetcher.py) |
| **[02_confluence_scoring_and_patterns.md](02_confluence_scoring_and_patterns.md)** | 15-Point Confluence Matrix, `A+`/`A`/`B`/`C` Grading, **Intraday Quality Gates**, Index Breadth Boost/Filter, Patterns & AI Sentiment | [confluence_engine.py](../core/confluence_engine.py), [index_breadth_engine.py](../core/index_breadth_engine.py), [pattern_detector.py](../core/pattern_detector.py) |
| **[03_fno_and_mcx_options_strategy.md](03_fno_and_mcx_options_strategy.md)** | `NIFTY`, `BANKNIFTY`, `SENSEX`, `FINNIFTY` + MCX `CRUDEOIL`, `GOLD`, `SILVER`, `NATURALGAS` live Angel One chains, 2026 Lot/Tick specs & Hybrid `BOTH` (`INTRADAY` `-15/+20/+38%` + `SWING` `-28/+35/+75%`) | [fno_engine.py](../core/fno_engine.py), [broker_angelone.py](../core/broker_angelone.py) |
| **[04_risk_exit_and_reversal_guardian.md](04_risk_exit_and_reversal_guardian.md)** | Half-Kelly Sizing, Strict Exchange Whole-Lots, 2s WebSocket SL/Target Monitor, Progressive Profit-Lock Ladder, Reversal Guardian, **Smart Direction-Only Cooldown (`10m`/`15m`)**, Real IST Hours & Backtester Parity | [risk_manager.py](../core/risk_manager.py), [paper_trader.py](../core/paper_trader.py), [auto_trader.py](../core/auto_trader.py), [backtester.py](../core/backtester.py) |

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
| **v1.6** | `2026-11-28` | **Weighted Index Constituent Breadth Engine** ([index_breadth_engine.py](../core/index_breadth_engine.py)): Analyzes `BANKNIFTY` (12 banks), `NIFTY`, & `SENSEX` heavyweights (`VWAP`, `EMA 8/21`, `RSI`, `Day %`) to boost confirmed moves (`+1/+2`), block low-breadth fakeouts, and power the **Live Constituent Heatmap** |
| **v1.7** | `2026-11-30` | **Angel One SmartAPI + Live WebSocket V2 Integration** ([broker_angelone.py](../core/broker_angelone.py)): Real-time `SmartWebSocketV2` streaming + REST quotes/candles (`PAPER` execution only), Scrip Master resolution (`160k+` instruments), and 2-second WebSocket SL/Target/Breakeven monitor |
| **v1.8** | `2026-11-30` | **FastAPI + React 19 Pro Terminal** ([api/main.py](../api/main.py), [frontend/](../frontend/)): Real-time `/ws/live` 2s streaming UI, `₹X.XX L` / `Cr` currency formatting, compact lot-count cells (`60 qty (3 lots × 20)`), sticky full-viewport sidebar, and cross-process single-bot lock (`data/autotrader.lock`) |
| **v1.9** | `2026-12-01` | **Strict NSE/BSE/MCX Exchange Parity & Real Market Hours**: Official 2026 whole-lot multiples & tick sizes (`0.05`/`0.10`/`0.50`) enforced across entries & partial exits (`PaperTrader`); exact exchange hours (`09:15–15:30 IST` Full Market, `09:00–09:15 & 15:30–23:30 IST` Commodity-Only) |
| **v2.0** | `2026-12-01` | **Exact Live MCX Futures & Options Feed**: Replaced Yahoo USD/INR conversions & synthetic strikes with Angel One `MCX FUTCOM` futures (`GOLD`, `SILVER`, `CRUDEOIL`, `NATURALGAS`), live `ANGELONE_LIVE` option chains (`NFO`/`BFO`/`MCX`), and `0.55s` serialized `getCandleData` rate-limit protection |
| **v2.1** | `2026-12-01` | **Accuracy, R:R & Backtesting Studio Overhaul** ([confluence_engine.py](../core/confluence_engine.py), [backtester.py](../core/backtester.py), [auto_trader.py](../core/auto_trader.py)): Added `passes_quality_filters()` (1D counter-trend `<10/15` block, Chop/Ranging `<9/15` block, MCX `<14:00 IST` `<9/15` & `22:45 IST` cutoff), `INTRADAY` option R:R upgrade (`+20% T1 / +38% T2`), smart timeframe-aware same-direction SL cooldown (`10m` on `5m`, `15m` on `15m`, `Grade A` bypass), and fast causal `precomputed=True` Backtester with T1 partial + `2.0×ATR` trail + `REVERSAL_EXIT` + aligned `Buy & Hold`/daily `Sharpe` |
| **v2.2** | `2026-12-02` | **Scheduled Auto Square-Offs for Index F&O & MCX Commodities** ([auto_trader.py](../core/auto_trader.py), [AutoTrader.tsx](../frontend/src/pages/AutoTrader.tsx)): Added automatic square-off at **`15:25 IST` (`3:25 PM`)** for `NIFTY`/`BANKNIFTY`/`SENSEX` and **`23:25 IST` (`11:25 PM`)** for MCX Commodities (`CRUDEOIL`, `GOLD`, `SILVER`, `NATURALGAS`) via both the 2s socket loop & scan cycles to prevent overnight gap-down losses |
