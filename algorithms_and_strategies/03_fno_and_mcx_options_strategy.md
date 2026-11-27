# 🎯 03 — F&O & MCX Commodity Options Strategy

> **Source File:** [core/fno_engine.py](../core/fno_engine.py) · [pages/6_🎯_FnO_Options.py](../pages/6_%F0%9F%8E%AF_FnO_Options.py)

---

## 1. Supported Contracts & Specifications

### Equity Index F&O (`INDEX_SPECS`)
| Symbol | Data Feed | Strike Step | Lot Size | Expiry Rule |
|---|---|---|---|---|
| **`NIFTY`** | `^NSEI` + NSE API | `50` | `75` | Weekly **Thursday** *(rolls to next week on expiry day)* |
| **`BANKNIFTY`** | `^NSEBANK` + NSE API | `100` | `30` | Weekly **Thursday** *(rolls to next week on expiry day)* |
| **`SENSEX`** | `^BSESN` | `100` | `20` | Weekly **Friday** *(rolls to next week on expiry day)* |
| **`FINNIFTY`** | `NIFTY_FIN_SERVICE.NS` + NSE API | `50` | `65` | Weekly **Thursday** *(rolls to next week on expiry day)* |

### MCX Commodity Options (`COMMODITY_SPECS` — Converted to INR `₹` via Live `USDINR=X`)
| Commodity | Global Feed | MCX Conversion Formula | Strike Step | Lot Size | Calibrated Base IV | MCX Expiry Calendar |
|---|---|---|---|---|---|---|
| **`CRUDEOIL`** | `CL=F` | `CL=F × USDINR` (`/bbl`) | `50` | `100` | **`42.0%`** | Monthly ~**17th** *(rolls if `<= 2 DTE`)* |
| **`GOLD`** | `GC=F` | `(GC=F / 31.1035) × 10 × USDINR` (`/10g`) | `100` | `10` | **`18.0%`** | Bi-monthly even months ~**5th** *(Fri if weekend)* |
| **`SILVER`** | `SI=F` | `(SI=F / 31.1035) × 1000 × USDINR` (`/kg`) | `500` | `5` | **`28.0%`** | `Mar, May, Jul, Sep, Dec` ~**5th** *(Fri if weekend)* |
| **`NATURALGAS`** | `NG=F` | `NG=F × USDINR` (`/mmBtu`) | `5` | `250` | **`55.0%`** | Monthly ~**23rd** *(rolls if `<= 2 DTE`)* |

---

## 2. Option Chain Analytics & Strike Selection (`FnOEngine`)

1. **Black-Scholes Greeks:** Computes `Delta`, `Gamma`, `Theta` (daily decay), and `Vega` for every strike in pure Python math.
2. **PCR & Max Pain:**
   - `PCR = Total Put OI / Total Call OI` (`>= 1.20` Bullish, `<= 0.75` Bearish).
   - **Conflict Filter (Indices):** Skips `LONG` Call buys if `PCR < 0.65` (heavy Call wall); skips `SHORT` Put buys if `PCR > 1.45` (heavy Put wall).
3. **Strike Selection:**
   - **`LONG` Signal:** `BUY` **ATM Call (`CE`)** — shifts **1 strike ITM** (`ATM - step`) if Index `DTE <= 2.0`.
   - **`SHORT` Signal:** `BUY` **ATM Put (`PE`)** — shifts **1 strike ITM** (`ATM + step`) if Index `DTE <= 2.0`.
   - **Minimum Premium Guard:** Rejects illiquid contracts priced `< ₹0.50`.
   - **Deep ITM/OTM Pricing Fallback:** If spot moves outside the `±12` strike table, `_monitor_open_positions()` prices the contract directly via `calculate_option_greeks()` so P&L never freezes.
   - **1 F&O per Asset Lock:** Prevents opening multiple overlapping strikes on the same underlying (`GOLD`, `CRUDEOIL`, etc.).

---

## 3. Hybrid F&O Exit Strategy (`fno_exit_profile = "BOTH"`)

Both **Intraday** and **Swing** strategies run together automatically:

| Profile | When Selected in `BOTH` | Stop-Loss (`SL`) | Target 1 (`T1`) | Target 2 (`T2`) | Target 3 (`Runner`) |
|---|---|---|---|---|---|
| **⚡ INTRADAY** | `Weak Trend` / `Sideways` / Grade `B` | **`-15%`** | **`+15%`** | **`+28%`** | **`5×` (`+400%`)** |
| **🌊 SWING** | `Strong Uptrend`/`Downtrend` or Grade `A` / `A+` | **`-28%`** | **`+35%`** | **`+75%`** | **`5×` (`+400%`)** |
