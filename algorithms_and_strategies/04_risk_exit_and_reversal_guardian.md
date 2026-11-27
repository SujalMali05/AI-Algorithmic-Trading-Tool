# 🛡️ 04 — Risk Management, Profit-Lock Ladder & Reversal Guardian

> **Source Files:** [core/risk_manager.py](../core/risk_manager.py) · [core/paper_trader.py](../core/paper_trader.py) · [core/auto_trader.py](../core/auto_trader.py)

---

## 1. Position Sizing & Risk Caps (`RiskManager`)

- **Modified Half-Kelly Criterion:**
  $$\text{Kelly} = W - \frac{1 - W}{R}, \quad \text{Position Fraction} = \frac{\text{Kelly}}{2}$$
  *(Clamped between `0.5%` and `5.0%` of capital; max risk per trade = `2%` of capital)*
- **Grade Multipliers:** `A+ = 1.5×`, `A = 1.0×`, `B = 0.5×`
- **Equity MIS Leverage:** Configurable `1×` to `5×` (default `5×`, capped at `90%` of available cash).
- **Equity ATR Stop-Loss & Targets:**
  - `Strong Trend`: `SL = 2.5 × ATR(14)` | `Weak Trend`: `2.0 × ATR(14)` | `Ranging`: `1.5 × ATR(14)`
  - Targets: `T1 = 1.5R`, `T2 = 2.5R`, `T3 = 3.5R`

---

## 2. Shakeout-Free Progressive Profit-Lock Ladder (`PaperTrader.update_prices`)

Applied to **all** trades (Intraday F&O, Swing F&O, Commodities, and Equity):

| Stage | Trigger Condition | Qty Closed | New Stop-Loss (`SL`) | Protection Achieved |
|---|---|---|---|---|
| **Before `T1`** | `0%` up to `T1` | `0%` (Hold `100%`) | **Original SL** (`-15%` / `-28%` / ATR) | Full breathing room — **no early shakeouts** |
| **Stage 1 (`T1`)** | `Price >= T1` (`+15%` / `+35%`) | **33%** | **`Entry × 1.005`** (`+0.5%`) | Covers `0.03%` brokerage — **zero loss possible** |
| **Mid-Lock** | `T1` cleared & `+22%` *(Intraday)* / `+55%` *(Swing)* | `0%` (Hold `67%`) | **`+10%`** *(Intraday)* / **`+22%`** *(Swing)* | Guarantees real profit before `T2` |
| **Stage 2 (`T2`)** | `Price >= T2` (`+28%` / `+75%`) | **50% of remaining** (~33%) | **`T1` Floor** (`Entry + 50% of T2 gain`) | Final `34%` Runner cannot exit below `T1` |
| **Stage 3 (`Runner`)** | Above `T2` (up to `T3 = 5×`) | Ride final **34%** | **Trailing `SL = Peak × 0.85`** (`-15%` trail) | Captures `+200%`–`+400%` rallies until a `15%` pullback |

*(Stop-Loss ratchets **upward only** — never moves down.)*

---

## 3. Smart Reversal Guardian (`AutoTrader._run_reversal_guardian`)

Protects open positions against sudden macro news shocks (wars, central bank rate decisions, OPEC announcements):
1. **🛡️ Breakeven Lock:** At `>= +15%` unrealized profit, moves `SL` to `Entry + 0.5%` and appends `[BREAKEVEN_LOCKED]`.
2. **🔄 Confirmed Opposite Confluence Exit:** Closes early if the underlying flips to the opposite direction with **Score `>= 9/15`** for **2 consecutive scan cycles** (`[REVERSAL_GUARDIAN]`).
3. **📰 Macro News Shock Exit:** Checks global/macro news every 5 minutes; if `|macro_score| >= 0.55` against the position **AND** opposite Confluence Score `>= 7/15`, closes immediately (`[NEWS_REVERSAL]`).

---

## 4. IST Market Schedule & Operational Guards

| IST Time Window (Mon–Fri) | Session Mode | Active Segments |
|---|---|---|
| **`08:50 – 15:50 IST`** | `FULL_MARKET` | Equity + Index F&O (`NIFTY`, `BANKNIFTY`, `SENSEX`) + MCX Commodities |
| **`15:15 – 15:30 IST`** | `MIS_SQUARE_OFF` | Auto-closes **Equity MIS** stocks only *(never touches F&O or Commodities)*; blocks new Equity MIS entries |
| **`15:50 – 23:00 IST`** | `COMMODITY_ONLY` | Equity & Index F&O **paused**; fetches & trades **only MCX Commodities** |
| **`23:00 – 08:50 IST` & Weekends** | `CLOSED` | Paused *(unless `24/7 Demo Mode` is enabled)* |

- **30-Minute Re-Entry Cooldown:** Any auto-closed symbol cannot be re-entered for `1800 seconds` (`30 min`).
- **Persistent Config:** Saved to `data/autotrader_config.json` across restarts.
