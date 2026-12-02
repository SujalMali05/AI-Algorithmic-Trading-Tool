# 🛡️ 04 — Risk Management, Profit-Lock Ladder & Reversal Guardian

> **Source Files:** [core/risk_manager.py](../core/risk_manager.py) · [core/paper_trader.py](../core/paper_trader.py) · [core/auto_trader.py](../core/auto_trader.py) · [core/backtester.py](../core/backtester.py)

---

## 1. Position Sizing, Whole-Lot Enforcement & Risk Caps
- **Paper Execution Only (`trading_mode = "PAPER"`):** Zero live orders are ever transmitted to exchanges.
- **Modified Half-Kelly Criterion (`RiskManager`):**
  $$\text{Kelly} = W - \frac{1 - W}{R}, \quad \text{Position Fraction} = \frac{\text{Kelly}}{2}$$
  *(Clamped between `0.5%` and `5.0%` of capital; max risk per trade = `2%` of capital)*
- **Grade Multipliers:** `A+ = 1.5×`, `A = 1.0×`, `B = 0.5×`
- **Strict Exchange Whole-Lot Enforcement (`PaperTrader`):**
  - F&O and MCX entries and partial closes enforce exact whole multiples of the contract's `lot_size` (`NIFTY=65`, `BANKNIFTY=30`, `SENSEX=20`, `CRUDEOIL=100`, `GOLD=100`, `SILVER=30`, `NATURALGAS=1250`).
  - Single-lot F&O positions never split into fractional lots; hitting `T1` locks `SL` at breakeven (`Entry × 1.005` LONG / `Entry × 0.995` SHORT) and lets the full lot ride to `T2` / `T3`.
- **Equity MIS Leverage & ATR Levels:** Configurable `1×` to `5×` MIS leverage (default `1×` / `5×`); `SL = 2.5/2.0/1.5 × ATR(14)` with `T1 = 1.5R`, `T2 = 2.5R`, `T3 = 3.5R`.

---

## 2. 2-Second Socket Monitor & Progressive Profit-Lock Ladder
- **2-Second Real-Time Evaluation (`_monitor_live_ticks_fast`):** Evaluates live `SmartWebSocketV2` ticks every `2s` for instant SL/Target fills and `+15%` Breakeven locking without waiting for the main scan loop.
- **4-Stage Progressive Profit-Lock Ladder (`PaperTrader.update_prices`):**

| Stage | Trigger Condition | Qty Closed | New Stop-Loss (`SL`) | Protection Achieved |
|---|---|---|---|---|
| **Before `T1`** | `0%` up to `T1` | `0%` (Hold `100%`) | **Original SL** (`-15%` / `-28%` / ATR) | Full breathing room — **no early shakeouts** |
| **Stage 1 (`T1`)** | `Price >= T1` (`+20%` / `+35%`) | **33%** *(or whole lots >= 1)* | **`Entry × 1.005`** (`+0.5%`) | Covers `0.03%` brokerage — **zero loss possible** |
| **Mid-Lock** | `T1` cleared & `+22%` *(Intraday)* / `+55%` *(Swing)* | `0%` (Hold `67%`) | **`+10%`** *(Intraday)* / **`+22%`** *(Swing)* | Guarantees real profit before `T2` |
| **Stage 2 (`T2`)** | `Price >= T2` (`+38%` / `+75%`) | **50% of remaining** (~33%) | **`T1` Floor** (`Entry + 50% of T2 gain`) | Final `34%` Runner cannot exit below `T1` |
| **Stage 3 (`Runner`)** | Above `T2` (up to `T3 = 5×`) | Ride final **34%** | **Trailing `SL = Peak × 0.85`** (`-15%` trail) | Captures `+200%`–`+400%` rallies until a `15%` pullback |

*(Stop-Loss ratchets **strictly in the profitable direction** — never loosens.)*

---

## 3. Smart Reversal Guardian (`AutoTrader._run_reversal_guardian`)
1. **🛡️ Breakeven Lock:** At `>= +15%` unrealized profit, moves `SL` to `Entry ± 0.5%` (tick-rounded) and tags `[BREAKEVEN_LOCKED]`.
2. **🔄 Confirmed Opposite Confluence Exit:** Closes early if the underlying flips opposite with **Score `>= 9/15`** for **2 consecutive scan cycles** (`[REVERSAL_GUARDIAN]`).
3. **📰 Macro News Shock Exit:** If macro news (`|score| >= 0.55`) opposes the position **AND** opposite Confluence `>= 7/15`, closes immediately (`[NEWS_REVERSAL]`).

---

## 4. Real Exchange IST Schedule, Single-Bot Lock & Smart Cooldowns

| IST Time Window (Mon–Fri) | Session Mode | Active Segments |
|---|---|---|
| **`09:00 – 09:15 IST`** | `COMMODITY_ONLY` | **MCX Commodities** active; NSE/BSE Equity & Index F&O pre-open |
| **`09:15 – 15:30 IST`** | `FULL_MARKET` | NSE/BSE Equity + Index F&O (`NIFTY`, `BANKNIFTY`, `SENSEX`) + MCX Commodities |
| **`15:15 – 15:30 IST`** | `MIS_SQUARE_OFF` | Auto-closes **Equity MIS** stocks & blocks new Equity MIS entries |
| **`15:25 – 15:30 IST`** | `INDEX_FNO_SQ_OFF` | Auto-closes **`NIFTY`**, **`BANKNIFTY`**, **`SENSEX`** F&O positions & blocks new Index F&O entries *(prevents overnight open gap-downs)* |
| **`15:30 – 23:30 IST`** | `COMMODITY_ONLY` | NSE/BSE closed; fetches & trades **only MCX Commodities** |
| **`23:25 – 23:30 IST`** | `MCX_SQUARE_OFF` | Auto-closes **`CRUDEOIL`**, **`GOLD`**, **`SILVER`**, **`NATURALGAS`** Commodity positions & blocks new Commodity entries |
| **`23:30 – 09:00 IST` & Weekends** | `CLOSED` | Paused *(unless `24/7 Demo Mode` is enabled)* |

- **Smart Timeframe-Aware, Direction-Only SL Cooldown (`AutoTrader` & `Backtester`):**
  - **Durations:** `10 min` (`600s` / `2` bars) on `5m`, `15 min` (`900s` / `1` bar) on `15m`, `30 min` (`1800s`) on `1h`/`1d`.
  - **Direction-Only Scope:** Stop-Loss or Reversal exits key **`{UNDERLYING}:{LONG|SHORT}`** so same-direction re-whipsaws pause briefly while **opposite-direction reversals (`CE` ↔ `PE`) remain unblocked**.
  - **Grade `A / A+` Bypass:** Any setup scoring **`>= 10/15`** bypasses cooldown cleanly so major breakouts are never missed.
- **Cross-Process Bot Lock:** `data/autotrader.lock` guarantees only one `AutoTrader` execution loop runs across FastAPI and Streamlit servers.

---

## 5. Backtesting Studio Parity (`Backtester`)
- Precomputes causal indicators once (`precomputed=True`) + aligns higher-timeframe (`1d`) slices for `5m`/`15m`/`1h` runs.
- Enforces identical `passes_quality_filters()`, `33%` Target-1 partial booking, post-T1 `2.0×ATR` trailing stops (`TRAILING_STOP` / `BREAKEVEN_LOCK`), `2-bar` `REVERSAL_EXIT`, direction-only SL cooldowns, `Buy & Hold`/`Alpha` start-bar alignment, and daily-resampled `Sharpe` / `Sortino`.
