# 🎯 03 — F&O & MCX Commodity Options Strategy

> **Source File:** [core/fno_engine.py](../core/fno_engine.py) · [core/broker_angelone.py](../core/broker_angelone.py) · [pages/6_🎯_FnO_Options.py](../pages/6_%F0%9F%8E%AF_FnO_Options.py)

---

## 1. Official 2026 Exchange Specifications (`ALL_FNO_SPECS`)

### Equity Index F&O (`INDEX_SPECS` — `NFO` / `BFO`)
| Symbol | Data Feed | Strike Step | Lot Size | Tick Size | Expiry Rule |
|---|---|---|---|---|---|
| **`NIFTY`** | Angel One `NFO` + Spot | `50` | **`65`** | `0.05` | Weekly **Tuesday / Scrip Master** |
| **`BANKNIFTY`** | Angel One `NFO` + Spot | `100` | **`30`** | `0.05` | Monthly **Last Tuesday / Scrip Master** |
| **`FINNIFTY`** | Angel One `NFO` + Spot | `50` | **`60`** | `0.05` | Monthly **Scrip Master** |
| **`SENSEX`** | Angel One `BFO` + Spot | `100` | **`20`** | `0.05` | Weekly **Thursday / Scrip Master** *(Jan 2027+ → `25`)* |

### MCX Commodity Options (`COMMODITY_SPECS` — Live `MCX FUTCOM` & `OPTFUT`)
| Commodity | Live Angel One Underlying | Strike Step | Lot Size (Quote Mult.) | Tick Size | Calibrated Fallback IV | Expiry Source |
|---|---|---|---|---|---|---|
| **`CRUDEOIL`** | `CRUDEOIL*FUT` (`MCX`) | `50` | **`100`** | **`0.10`** | `42.0%` | Angel One Scrip Master (`OPTFUT`) |
| **`GOLD`** | `GOLD*FUT` (`MCX`, `>= 4 DTE`) | `100` | **`100`** *(1kg per 10g quote)* | **`0.50`** | `18.0%` | Angel One Scrip Master (`OPTFUT`) |
| **`SILVER`** | `SILVER*FUT` (`MCX`, `>= 4 DTE`) | `500` | **`30`** | **`0.50`** | `28.0%` | Angel One Scrip Master (`OPTFUT`) |
| **`NATURALGAS`** | `NATURALGAS*FUT` (`MCX`) | `5` | **`1250`** | **`0.05`** | `55.0%` | Angel One Scrip Master (`OPTFUT`) |

*(All lot sizes resolve dynamically from Angel One's Scrip Master `get_lot_size()` first, falling back to verified 2026 exchange defaults. Orders and partial exits enforce strict whole-lot multiples.)*

---

## 2. Live Option Chain & Strike Selection (`FnOEngine`)

1. **Live Chain Priority (`data_source = "ANGELONE_LIVE"`):** Fetches live `ltp`, `opnInterest`, and `tradeVolume` via `SmartConnect.getMarketData("FULL")` and `SmartWebSocketV2` ticks across `NFO`, `BFO`, and `MCX` (`_fetch_angelone_live_chain()`). Black-Scholes supplies analytical `Delta`, `Theta`, `Gamma`, `Vega`, and unquoted tail-strike estimates only.
2. **PCR & Max Pain:**
   - `PCR = Total Put OI / Total Call OI` (`>= 1.20` Bullish, `<= 0.75` Bearish; guarded when `CE_OI == 0`).
   - **Conflict Filter (Indices):** Skips `LONG` Call buys if `PCR < 0.65`; skips `SHORT` Put buys if `PCR > 1.45`.
3. **Strike Selection:**
   - **`LONG` Signal:** `BUY` **ATM Call (`CE`)** — shifts **1 strike ITM** (`ATM - step`) if Index `DTE <= 2.0`.
   - **`SHORT` Signal:** `BUY` **ATM Put (`PE`)** — shifts **1 strike ITM** (`ATM + step`) if Index `DTE <= 2.0`.
   - **Minimum Premium & Tick Rounding:** Rejects illiquid contracts `< ₹0.50`; rounds all entry/SL/target premiums to official exchange ticks (`round_to_tick`).
   - **2-Second Socket Price Tracking:** Tracks exact option tokens (`CE`/`PE` across `NFO`/`BFO`/`MCX`) via `SmartWebSocketV2`, with `get_best_ltp()` + Black-Scholes deep-strike fallback in `_monitor_open_positions()`.
   - **1 F&O per Asset Lock & Whole-Lot Cash Cap:** Enforces single active contract per underlying and trims whole lots to stay within `90%` available cash.

---

## 3. Hybrid F&O Exit Strategy (`fno_exit_profile = "BOTH"`)

Both **Intraday** and **Swing** targets scale automatically by regime and grade (tuned for positive R:R):

| Profile | When Selected in `BOTH` | Stop-Loss (`SL`) | Target 1 (`T1`) | Target 2 (`T2`) | Target 3 (`Runner`) |
|---|---|---|---|---|---|
| **⚡ INTRADAY** | `Weak Trend` / `Sideways` / Grade `B` | **`-15%`** | **`+20%`** *(1.33R)* | **`+38%`** *(2.53R)* | **`5×` (`+400%`)** |
| **🌊 SWING** | `Strong Trend` or Grade `A` / `A+` | **`-28%`** | **`+35%`** *(1.25R)* | **`+75%`** *(2.68R)* | **`5×` (`+400%`)** |
