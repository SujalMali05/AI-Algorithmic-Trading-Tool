"""
AlgoTrade AI - Auto-Trader Pro Terminal UI
Glassmorphic dark trading terminal with live Active Configuration bar,
Plotly analytics, segment-classified Running/Completed trades, and live console logs.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from datetime import datetime, timedelta, date
import pytz
import streamlit as st
import pandas as pd
import plotly.graph_objects as go

from ui.styles import CUSTOM_CSS, format_currency, format_pct
from core.auto_trader import AutoTrader, AutoTraderConfig, ALL_TRADING_CATEGORIES

IST = pytz.timezone("Asia/Kolkata")

st.set_page_config(
    page_title="AlgoTrade AI - Auto Trader Pro",
    page_icon="🤖",
    layout="wide",
)
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

# Advanced Terminal & Glassmorphism CSS
st.markdown("""
<style>
.hero-banner {
    background: linear-gradient(135deg, rgba(20, 26, 35, 0.95) 0%, rgba(14, 17, 23, 0.98) 100%);
    border: 1px solid rgba(0, 212, 170, 0.28);
    border-radius: 16px;
    padding: 20px 24px;
    margin-bottom: 14px;
    box-shadow: 0 8px 32px rgba(0, 0, 0, 0.45);
}
.hero-top {
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 12px;
}
.hero-title {
    font-size: 1.75rem;
    font-weight: 800;
    color: #FAFAFA;
    margin: 0;
    letter-spacing: -0.3px;
}
.hero-sub {
    color: #8B95A5;
    font-size: 0.88rem;
    margin-top: 4px;
}
.status-pill {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 6px 14px;
    border-radius: 999px;
    font-weight: 700;
    font-size: 0.82rem;
    letter-spacing: 0.6px;
}
.status-live {
    background: rgba(0, 212, 170, 0.14);
    color: #00D4AA;
    border: 1px solid rgba(0, 212, 170, 0.6);
    box-shadow: 0 0 14px rgba(0, 212, 170, 0.25);
}
.status-stopped {
    background: rgba(255, 107, 107, 0.14);
    color: #FF6B6B;
    border: 1px solid rgba(255, 107, 107, 0.5);
}
.dot-live {
    width: 9px;
    height: 9px;
    border-radius: 50%;
    background: #00D4AA;
    animation: pulse-green 1.6s infinite;
}
.dot-stopped {
    width: 9px;
    height: 9px;
    border-radius: 50%;
    background: #FF6B6B;
}
.cfg-strip {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-top: 14px;
    padding-top: 14px;
    border-top: 1px solid rgba(255, 255, 255, 0.07);
}
.cfg-pill {
    background: rgba(26, 31, 41, 0.9);
    border: 1px solid #2D3340;
    border-radius: 8px;
    padding: 5px 11px;
    font-size: 0.78rem;
    color: #CBD5E1;
}
.cfg-pill b {
    color: #00D4AA;
    font-weight: 700;
}
.terminal-box {
    background: #0B0E14;
    border: 1px solid #232834;
    border-radius: 12px;
    padding: 12px 14px;
    max-height: 390px;
    overflow-y: auto;
    font-family: 'Consolas', 'Courier New', monospace;
    font-size: 0.80rem;
    line-height: 1.55;
}
.log-row {
    padding: 5px 8px;
    border-bottom: 1px solid rgba(255, 255, 255, 0.04);
    border-radius: 4px;
}
.log-row:hover {
    background: rgba(255, 255, 255, 0.03);
}
.log-time { color: #64748B; }
.badge-trade { color: #00D4AA; font-weight: 700; }
.badge-scan  { color: #4ECDC4; font-weight: 700; }
.badge-info  { color: #94A3B8; font-weight: 700; }
.badge-warn  { color: #FFD93D; font-weight: 700; }
.badge-err   { color: #FF6B6B; font-weight: 700; }
.log-msg { color: #E2E8F0; }
</style>
""", unsafe_allow_html=True)


@st.cache_resource
def get_auto_trader() -> AutoTrader:
    """Persist a single AutoTrader background instance across Streamlit reruns."""
    return AutoTrader()


bot = get_auto_trader()


def _is_fno_symbol(symbol: str) -> bool:
    parts = str(symbol).strip().split()
    return len(parts) == 3 and parts[2] in ("CE", "PE") and parts[0] in (
        "NIFTY", "BANKNIFTY", "SENSEX", "FINNIFTY", "CRUDEOIL", "GOLD", "SILVER", "NATURALGAS"
    )


def _extract_expiry(notes: str) -> str:
    if not notes:
        return "-"
    for part in str(notes).split("|"):
        part = part.strip()
        if part.startswith("Expiry "):
            return part.replace("Expiry ", "").strip()
    return "-"


def _extract_flag(notes: str) -> str:
    txt = str(notes or "")
    if "[NEWS_REVERSAL]" in txt:
        return "📰 NEWS REVERSAL"
    if "[REVERSAL_GUARDIAN]" in txt:
        return "🔄 REVERSAL EXIT"
    if "[BREAKEVEN_LOCKED]" in txt:
        return "🛡️ BE LOCKED"
    if "MIS 3:15 PM" in txt:
        return "⏰ MIS SQ-OFF"
    if "Stop-Loss" in txt or "Target" in txt:
        return "🎯 SL / TARGET"
    if "[INTRADAY]" in txt:
        return "⚡ INTRADAY"
    if "[SWING]" in txt:
        return "🌊 SWING"
    return "📌 NORMAL"


def _format_running_df(positions):
    rows = []
    for idx, p in enumerate(positions):
        cap_used = p.entry_price * p.quantity
        curr_val = p.current_price * p.quantity
        risk_sl = abs(p.entry_price - p.stop_loss) * p.quantity if p.stop_loss > 0 else 0.0
        rows.append({
            "No.": idx + 1,
            "Type": "🎯 F&O" if _is_fno_symbol(p.symbol) else "📈 Equity",
            "Symbol": p.symbol,
            "Expiry": _extract_expiry(p.notes) if _is_fno_symbol(p.symbol) else "-",
            "Flag": _extract_flag(p.notes),
            "Side": p.side,
            "Qty": p.quantity,
            "Capital Used (₹)": round(cap_used, 2),
            "Current Value (₹)": round(curr_val, 2),
            "Entry (₹)": round(p.entry_price, 2),
            "Current (₹)": round(p.current_price, 2),
            "SL (₹)": round(p.stop_loss, 2),
            "Risk at SL (₹)": round(risk_sl, 2),
            "T1 (₹)": round(p.target_1, 2),
            "P&L (₹)": round(p.unrealized_pnl, 2),
            "P&L (%)": round(p.unrealized_pnl_pct, 2),
            "Grade": p.grade or "-",
            "Entry Time": p.entry_time[:16] if p.entry_time else "-",
        })
    return pd.DataFrame(rows)


def _format_completed_df(positions):
    rows = []
    for idx, p in enumerate(positions):
        cap_used = p.entry_price * p.quantity
        exit_val = p.exit_price * p.quantity
        ret_pct = (p.realized_pnl / cap_used * 100.0) if cap_used > 0 else 0.0
        rows.append({
            "No.": idx + 1,
            "Type": "🎯 F&O" if _is_fno_symbol(p.symbol) else "📈 Equity",
            "Symbol": p.symbol,
            "Expiry": _extract_expiry(p.notes) if _is_fno_symbol(p.symbol) else "-",
            "Side": p.side,
            "Qty": p.quantity,
            "Capital Used (₹)": round(cap_used, 2),
            "Exit Value (₹)": round(exit_val, 2),
            "Entry (₹)": round(p.entry_price, 2),
            "Exit (₹)": round(p.exit_price, 2),
            "Realized P&L (₹)": round(p.realized_pnl, 2),
            "Return (%)": round(ret_pct, 2),
            "Result": "WIN" if p.realized_pnl > 0 else ("LOSS" if p.realized_pnl < 0 else "FLAT"),
            "Grade": p.grade or "-",
            "Exit Time": p.exit_time[:16] if p.exit_time else "-",
            "Flag": _extract_flag(p.notes),
            "Notes": p.notes[:55] if p.notes else "",
        })
    return pd.DataFrame(rows)


def _parse_date_safe(ts_str: str):
    """Extract date object from 'YYYY-MM-DD HH:MM:SS' or ISO strings safely."""
    if not ts_str:
        return None
    try:
        return datetime.strptime(str(ts_str)[:10], "%Y-%m-%d").date()
    except Exception:
        return None


def _date_in_filter(d, date_mode: str, start_d: date, end_d: date, today_ist: date) -> bool:
    """Return True if date `d` matches the selected date filter mode."""
    if date_mode == "All Data":
        return True
    if d is None:
        return False
    if date_mode == "Today":
        return d == today_ist
    if date_mode == "Yesterday":
        return d == (today_ist - timedelta(days=1))
    if date_mode == "Last 7 Days":
        return (today_ist - timedelta(days=6)) <= d <= today_ist
    if date_mode == "This Month":
        return d.year == today_ist.year and d.month == today_ist.month
    if date_mode == "Custom Range":
        lo, hi = (start_d, end_d) if start_d <= end_d else (end_d, start_d)
        return lo <= d <= hi
    return True


def _is_close_order_note(notes: str) -> bool:
    txt = str(notes or "").lower()
    return "closure" in txt or "partial close" in txt or "closed" in txt


def _classify_order_event(order) -> str:
    """Human-readable event label for individual fills in the Execution & Profit Ledger."""
    txt = str(order.notes or "")
    low = txt.lower()
    if "partial close" in low or "partial" in low:
        return "💰 Partial Profit Booked"
    if "target" in low:
        return "🎯 Target Profit Booked"
    if "mis 3:15" in low or "square-off" in low:
        return "⏰ MIS 3:15 Sq-Off"
    if "[reversal_guardian]" in low or "[news_reversal]" in low or "reversal" in low:
        return "🔄 Reversal Guardian Exit"
    if "stop loss" in low or "stop-loss" in low:
        return "🛡️ BE / Stop-Loss Exit" if "[breakeven_locked]" in low else "🛑 Stop-Loss Hit"
    if "closure" in low or "closed" in low:
        return "📌 Trade Closed"
    return "🚀 Trade Executed"


def _matches_event_filter(event_filter: str, notes: str, pnl: float, is_open: bool, is_order: bool = False) -> bool:
    """Check whether a position or order matches the user's Activity / Event filter."""
    if event_filter == "All Events":
        return True
    txt = str(notes or "")
    low = txt.lower()
    is_close_order = _is_close_order_note(txt) if is_order else (not is_open)

    if event_filter == "Trade Executed (Entries)":
        return (not is_close_order) if is_order else True
    if event_filter == "Trade Closed (All Exits)":
        return is_close_order
    if event_filter == "Profit Booking (Wins & Partial T1/T2)":
        if is_order:
            return ("partial" in low or "target" in low or ("closure" in low and "stop loss" not in low and "stop-loss" not in low))
        return (not is_open and pnl > 0) or ("partial close" in low) or ("target" in low)
    if event_filter == "Stop-Loss / Losses":
        if is_order:
            return ("stop loss" in low or "stop-loss" in low)
        return (not is_open and pnl < 0) or ("stop loss" in low) or ("stop-loss" in low)
    if event_filter == "Breakeven & Trailing Locked":
        return ("[breakeven_locked]" in low) or ("runner" in low) or ("mid-lock" in low)
    return True


def _matches_segment_filter(seg_filter: str, symbol: str) -> bool:
    is_fno = _is_fno_symbol(symbol)
    if seg_filter == "F&O / Commodity Only":
        return is_fno
    if seg_filter == "Equity / MIS Only":
        return not is_fno
    return True


def _format_orders_ledger_df(orders) -> pd.DataFrame:
    rows = []
    for idx, o in enumerate(orders):
        px = o.filled_price if o.filled_price > 0 else o.price
        val = px * o.quantity
        rows.append({
            "No.": idx + 1,
            "Time": (o.fill_timestamp or o.timestamp)[:19],
            "Event": _classify_order_event(o),
            "Type": "🎯 F&O" if _is_fno_symbol(o.symbol) else "📈 Equity",
            "Symbol": o.symbol,
            "Side": o.side,
            "Qty": o.quantity,
            "Fill Price (₹)": round(px, 2),
            "Order Value (₹)": round(val, 2),
            "Commission (₹)": round(o.commission, 2),
            "Status": o.status,
            "Notes": o.notes[:75] if o.notes else "",
        })
    return pd.DataFrame(rows)


# ════════════════════════════════════════════════════════
# LIVE HERO BANNER + ACTIVE CONFIGURATION STRIP (Auto-refreshes every 10s)
# ════════════════════════════════════════════════════════
@st.fragment(run_every=10)
def render_hero_and_status():
    status = bot.status_summary
    cfg = bot.config
    sess = bot.get_market_session_mode()
    sess_badge = {
        "FULL_MARKET": "🟢 FULL MARKET (08:50–15:50 IST)",
        "COMMODITY_ONLY": "🛢️ COMMODITY ONLY (15:50–23:00 IST)",
        "CLOSED": "🌙 CLOSED (23:00–08:50 IST)",
    }.get(sess, "🌙 CLOSED")

    is_run = status["running"]
    pill_cls = "status-live" if is_run else "status-stopped"
    dot_cls = "dot-live" if is_run else "dot-stopped"
    state_txt = "LIVE AUTOPILOT" if is_run else "STANDBY"
    now_ist_str = datetime.now(IST).strftime("%d %b %Y · %H:%M:%S IST")

    mis_txt = f"ON ({getattr(cfg, 'mis_leverage', 5)}x · 3:15 PM Sq-Off)" if getattr(cfg, "mis_intraday_mode", True) else "OFF (CNC 1x)"
    demo_txt = "ON" if cfg.demo_24_7 else "OFF"

    st.markdown(f"""
    <div class="hero-banner">
        <div class="hero-top">
            <div>
                <div class="hero-title">🤖 AlgoTrade AI — Autonomous Trading Terminal</div>
                <div class="hero-sub">{now_ist_str} &nbsp;|&nbsp; Session: <b style="color:#4ECDC4;">{sess_badge}</b> &nbsp;|&nbsp; Auto-Refresh: <b style="color:#00D4AA;">10s</b></div>
            </div>
            <div class="status-pill {pill_cls}">
                <span class="{dot_cls}"></span> {state_txt}
            </div>
        </div>
        <div class="cfg-strip">
            <div class="cfg-pill">🌐 Universe: <b>{cfg.mode}</b></div>
            <div class="cfg-pill">🏆 Min Grade: <b>{cfg.min_grade}</b></div>
            <div class="cfg-pill">🕯️ Timeframe: <b>{getattr(cfg, 'timeframe', '15m')} + 1d</b></div>
            <div class="cfg-pill">⏱️ Interval: <b>{cfg.interval_seconds}s</b></div>
            <div class="cfg-pill">📦 Max Open: <b>{cfg.max_open_positions}</b></div>
            <div class="cfg-pill">📊 Daily Cap: <b>{status['daily_trades']}/{cfg.max_daily_trades}</b></div>
            <div class="cfg-pill">🎯 F&O Lots: <b>{cfg.lots_per_fno_trade}</b></div>
            <div class="cfg-pill">⚔️ F&O Strategy: <b>{getattr(cfg, "fno_exit_profile", "BOTH")}</b></div>
            <div class="cfg-pill">🔒 1/Asset: <b>{"ON" if getattr(cfg, "fno_max_one_per_underlying", True) else "OFF"}</b></div>
            <div class="cfg-pill">🔥 Index Breadth: <b>{"ON" if getattr(cfg, "enable_index_breadth", True) else "OFF"}</b></div>
            <div class="cfg-pill">⚡ MIS Intraday: <b>{mis_txt}</b></div>
            <div class="cfg-pill">🛡️ Reversal Guardian: <b>{"ON" if getattr(cfg, "enable_reversal_guardian", True) else "OFF"}</b></div>
            <div class="cfg-pill">🕒 24/7 Demo: <b>{demo_txt}</b></div>
            <div class="cfg-pill">🔄 Cycles: <b>{status['cycles']}</b> (Last: <b>{status['last_scan']}</b>)</div>
        </div>
    </div>
    """, unsafe_allow_html=True)

render_hero_and_status()

# ════════════════════════════════════════════════════════
# CONTROLS & STRATEGY CONFIGURATION
# ════════════════════════════════════════════════════════
col_ctrl, col_cfg = st.columns([1, 1.55], gap="medium")

with col_ctrl:
    with st.container(border=True):
        st.markdown("#### 🎮 Autopilot Controls")
        st.caption("Start/Stop background execution or trigger an immediate scan cycle.")
        b1, b2 = st.columns(2)
        with b1:
            if st.button("▶ Start Autopilot", type="primary", use_container_width=True, disabled=bot.is_running):
                bot.start()
                st.rerun()
        with b2:
            st.markdown('<div class="danger-btn">', unsafe_allow_html=True)
            if st.button("⏹ Stop Autopilot", type="primary", use_container_width=True, disabled=not bot.is_running):
                bot.stop()
                st.rerun()
            st.markdown('</div>', unsafe_allow_html=True)

        st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
        if st.button("⚡ Run 1 Scan Cycle Now", type="secondary", use_container_width=True):
            with st.spinner("Scanning Equity, Index F&O & Commodities..."):
                res = bot.run_cycle()
            st.success(f"Cycle complete (`{res['status']}`) — New: **{res['trades_placed']}** | Closed: **{res['closed']}**")

        if st.button("🔄 Force Refresh UI", type="secondary", use_container_width=True):
            st.rerun()

        f1, f2 = st.columns(2)
        with f1:
            if st.button("➕ Add ₹5L Funds", type="secondary", use_container_width=True):
                new_c = bot.paper_trader.add_funds(500000)
                st.toast(f"Added ₹5,00,000! Cash: {format_currency(new_c)}", icon="💰")
                st.rerun()
        with f2:
            if st.button("➕ Add ₹20L Funds", type="secondary", use_container_width=True):
                new_c = bot.paper_trader.add_funds(2000000)
                st.toast(f"Added ₹20,00,000! Cash: {format_currency(new_c)}", icon="💰")
                st.rerun()

        st.markdown(
            "<div style='margin-top:10px; font-size:0.78rem; color:#8B95A5;'>"
            "• <b>08:50–15:50 IST:</b> Equity + Index F&O + Commodities<br>"
            "• <b>15:50–23:00 IST:</b> Commodity-Only (Equity & Index paused)<br>"
            "• <b>15:15–15:30 IST:</b> Auto MIS Equity Square-Off</div>",
            unsafe_allow_html=True,
        )

with col_cfg:
    with st.container(border=True):
        st.markdown("#### ⚙️ Strategy & Risk Configuration")

        # ── Trading Universe Checkboxes (only ticked categories are active) ──
        st.markdown("**🎯 Trading Universe (Tick Categories to Activate)**")
        cur_active = getattr(bot.config, "active_categories", None)
        if cur_active is None:
            cur_active = (
                list(ALL_TRADING_CATEGORIES)
                if bot.config.mode == "ALL"
                else ([bot.config.mode] if bot.config.mode in ALL_TRADING_CATEGORIES else [])
            )
        cat_labels = {
            "NIFTY_OPTIONS": "NIFTY Options",
            "BANKNIFTY_OPTIONS": "BANKNIFTY Options",
            "SENSEX_OPTIONS": "SENSEX Options",
            "COMMODITIES": "Commodities (MCX)",
            "NSE_STOCKS": "NSE Stocks (MIS)",
        }
        u_cols = st.columns(5)
        cat_checks = {}
        for idx_u, cat_key in enumerate(ALL_TRADING_CATEGORIES):
            with u_cols[idx_u]:
                cat_checks[cat_key] = st.checkbox(
                    cat_labels[cat_key],
                    value=(cat_key in cur_active),
                    key=f"cat_chk_{cat_key}",
                )
        selected_cats = [k for k, checked in cat_checks.items() if checked]
        if not selected_cats:
            st.warning("⚠️ No category is ticked — Auto-Trader will not scan any new trades until at least 1 category is ticked.")

        c1, c2, c3 = st.columns(3)
        with c1:
            min_grade = st.selectbox(
                "Min Confluence Grade",
                ["A+", "A", "B"],
                index=["A+", "A", "B"].index(bot.config.min_grade),
            )
            lots_fno = st.number_input("Lots per F&O Trade", min_value=1, max_value=20, value=bot.config.lots_per_fno_trade)
        with c2:
            timeframe = st.selectbox(
                "Scan Timeframe",
                ["15m", "5m", "1d"],
                index=["15m", "5m", "1d"].index(getattr(bot.config, "timeframe", "15m")),
            )
            interval_sec = st.number_input("Scan Interval (sec)", min_value=30, max_value=3600, value=bot.config.interval_seconds, step=30)
        with c3:
            max_pos = st.number_input("Max Open Positions", min_value=1, max_value=25, value=bot.config.max_open_positions)
            max_daily = st.number_input("Max Daily Trades", min_value=1, max_value=50, value=bot.config.max_daily_trades)

        c4, c5, c6 = st.columns(3)
        with c4:
            fno_profiles = ["BOTH", "INTRADAY", "SWING"]
            cur_prof = getattr(bot.config, "fno_exit_profile", "BOTH")
            fno_exit_profile = st.selectbox(
                "F&O Exit Strategy",
                fno_profiles,
                index=fno_profiles.index(cur_prof) if cur_prof in fno_profiles else 0,
                help="BOTH: Intraday (-15/+15/+28%) on Weak/Grade B, Swing (-28/+35/+75%) on Strong/Grade A+",
            )
            mis_leverage = st.selectbox(
                "MIS Equity Leverage",
                [1, 2, 3, 5],
                index=[1, 2, 3, 5].index(getattr(bot.config, "mis_leverage", 5)) if getattr(bot.config, "mis_leverage", 5) in [1, 2, 3, 5] else 3,
            )
        with c5:
            fno_max_one_per_underlying = st.checkbox(
                "1 F&O per Asset",
                value=getattr(bot.config, "fno_max_one_per_underlying", True),
                help="Prevent opening multiple overlapping strikes on the same asset (e.g. Gold/Crude)",
            )
            enable_index_breadth = st.checkbox(
                "Index Breadth Filter",
                value=getattr(bot.config, "enable_index_breadth", True),
                help="Analyze constituent stocks (HDFC/ICICI/SBI/Reliance) to boost real moves & block fakeouts",
            )
        with c6:
            demo_24_7 = st.checkbox("24/7 Demo Mode", value=bot.config.demo_24_7)
            mis_intraday_mode = st.checkbox("MIS 3:15 PM Sq-Off", value=getattr(bot.config, "mis_intraday_mode", True))
            fno_intraday_square_off = st.checkbox(
                "F&O 3:25 PM & MCX 11:25 PM Sq-Off",
                value=getattr(bot.config, "fno_intraday_square_off", True),
            )
            enable_reversal_guardian = st.checkbox("Reversal Guardian", value=getattr(bot.config, "enable_reversal_guardian", True))

        if st.button("💾 Apply & Save Configuration", type="primary", use_container_width=True):
            if len(selected_cats) == len(ALL_TRADING_CATEGORIES):
                mode_summary = "ALL"
            elif len(selected_cats) == 0:
                mode_summary = "NONE"
            else:
                mode_summary = ", ".join(selected_cats)

            bot.save_config(AutoTraderConfig(
                mode=mode_summary,
                active_categories=selected_cats,
                min_grade=min_grade,
                timeframe=timeframe,
                interval_seconds=int(interval_sec),
                max_open_positions=int(max_pos),
                max_daily_trades=int(max_daily),
                lots_per_fno_trade=int(lots_fno),
                demo_24_7=demo_24_7,
                mis_intraday_mode=mis_intraday_mode,
                mis_leverage=int(mis_leverage),
                enable_reversal_guardian=enable_reversal_guardian,
                fno_exit_profile=fno_exit_profile,
                fno_max_one_per_underlying=fno_max_one_per_underlying,
                enable_index_breadth=enable_index_breadth,
                fno_intraday_square_off=fno_intraday_square_off,
            ))
            st.toast("Configuration saved permanently!", icon="✅")
            st.rerun()

st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)

# ════════════════════════════════════════════════════════
# LIVE PORTFOLIO, ANALYTICS, SEGMENT TABS & TERMINAL LOGS
# ════════════════════════════════════════════════════════
@st.fragment(run_every=10)
def render_live_portfolio_and_logs():
    snap = bot.paper_trader.get_portfolio_snapshot()
    open_pos = bot.paper_trader.get_open_positions()
    closed_pos = bot.paper_trader.get_closed_positions(limit=2000)
    all_orders = bot.paper_trader.get_orders(limit=2000)

    open_fno_all = [p for p in open_pos if _is_fno_symbol(p.symbol)]
    open_eq_all = [p for p in open_pos if not _is_fno_symbol(p.symbol)]
    closed_fno_all = [p for p in closed_pos if _is_fno_symbol(p.symbol)]
    closed_eq_all = [p for p in closed_pos if not _is_fno_symbol(p.symbol)]

    fno_pnl = sum(p.unrealized_pnl for p in open_fno_all) + sum(p.realized_pnl for p in closed_fno_all)
    eq_pnl = sum(p.unrealized_pnl for p in open_eq_all) + sum(p.realized_pnl for p in closed_eq_all)

    # Top Overall Portfolio KPI Row
    p1, p2, p3, p4, p5 = st.columns(5)
    p1.metric("Portfolio Value", format_currency(snap.total_value), f"Cash: {format_currency(snap.cash)}")
    p2.metric("Total Net P&L", format_currency(snap.total_pnl), format_pct(snap.total_pnl_pct))
    p3.metric("📈 Equity / MIS", f"{len(open_eq_all)} Run · {len(closed_eq_all)} Done", f"P&L: {format_currency(eq_pnl)}")
    p4.metric("🎯 F&O / Commodity", f"{len(open_fno_all)} Run · {len(closed_fno_all)} Done", f"P&L: {format_currency(fno_pnl)}")
    p5.metric("Win Rate", f"{snap.win_rate:.1f}%", f"Avg R: {snap.avg_r_multiple:.2f}R")

    st.markdown("<div style='height:10px'></div>", unsafe_allow_html=True)

    # ── INTERACTIVE DATA FILTER BAR (Date + Event + Segment + Symbol) ──
    today_ist = datetime.now(IST).date()
    with st.container(border=True):
        st.markdown("#### 🔍 Filter Trades, Executions & Profit Bookings")
        f_col1, f_col2, f_col3, f_col4 = st.columns([1.2, 1.5, 1.1, 1.2])
        with f_col1:
            date_mode = st.selectbox(
                "📅 Time Period",
                ["All Data", "Today", "Yesterday", "Last 7 Days", "This Month", "Custom Range"],
                index=0,
                key="at_filter_date",
            )
        with f_col2:
            event_filter = st.selectbox(
                "⚡ Trade Event",
                [
                    "All Events",
                    "Trade Executed (Entries)",
                    "Trade Closed (All Exits)",
                    "Profit Booking (Wins & Partial T1/T2)",
                    "Stop-Loss / Losses",
                    "Breakeven & Trailing Locked",
                ],
                index=0,
                key="at_filter_event",
            )
        with f_col3:
            seg_filter = st.selectbox(
                "🏷️ Segment",
                ["All Segments", "F&O / Commodity Only", "Equity / MIS Only"],
                index=0,
                key="at_filter_seg",
            )
        with f_col4:
            sym_search = st.text_input(
                "🔎 Symbol Search",
                value="",
                placeholder="e.g. NIFTY, GOLD, INFY",
                key="at_filter_sym",
            ).strip().upper()

        d_start = today_ist - timedelta(days=7)
        d_end = today_ist
        if date_mode == "Custom Range":
            dc1, dc2 = st.columns(2)
            with dc1:
                d_start = st.date_input("From Date", value=d_start, key="at_filter_d_from")
            with dc2:
                d_end = st.date_input("To Date", value=d_end, key="at_filter_d_to")

        # Apply filters precisely across Open Positions, Closed Positions & Order Executions
        def _pos_ok(p, is_open: bool) -> bool:
            if sym_search and sym_search not in p.symbol.upper():
                return False
            if not _matches_segment_filter(seg_filter, p.symbol):
                return False
            ts_ref = p.entry_time if is_open else (p.exit_time or p.entry_time)
            if not _date_in_filter(_parse_date_safe(ts_ref), date_mode, d_start, d_end, today_ist):
                return False
            pnl_val = p.unrealized_pnl if is_open else p.realized_pnl
            return _matches_event_filter(event_filter, p.notes, pnl_val, is_open=is_open, is_order=False)

        def _ord_ok(o) -> bool:
            if sym_search and sym_search not in o.symbol.upper():
                return False
            if not _matches_segment_filter(seg_filter, o.symbol):
                return False
            ts_ref = o.fill_timestamp or o.timestamp
            if not _date_in_filter(_parse_date_safe(ts_ref), date_mode, d_start, d_end, today_ist):
                return False
            return _matches_event_filter(event_filter, o.notes, 0.0, is_open=False, is_order=True)

        f_open = [p for p in open_pos if _pos_ok(p, is_open=True)]
        f_closed = [p for p in closed_pos if _pos_ok(p, is_open=False)]
        f_orders = [o for o in all_orders if _ord_ok(o)]

        f_open_eq = [p for p in f_open if not _is_fno_symbol(p.symbol)]
        f_open_fno = [p for p in f_open if _is_fno_symbol(p.symbol)]
        f_closed_eq = [p for p in f_closed if not _is_fno_symbol(p.symbol)]
        f_closed_fno = [p for p in f_closed if _is_fno_symbol(p.symbol)]

        # Filtered Summary KPI Strip
        f_wins = sum(1 for p in f_closed if p.realized_pnl > 0)
        f_losses = sum(1 for p in f_closed if p.realized_pnl < 0)
        f_wr = (f_wins / len(f_closed) * 100.0) if f_closed else 0.0
        f_profit_booked = sum(p.realized_pnl for p in f_closed if p.realized_pnl > 0)
        f_net_realized = sum(p.realized_pnl for p in f_closed)
        f_cap_traded = sum(p.entry_price * p.quantity for p in f_closed)
        f_unrealized = sum(p.unrealized_pnl for p in f_open)

        k1, k2, k3, k4 = st.columns(4)
        k1.metric(
            f"Filtered Open ({date_mode})",
            f"{len(f_open)} Running",
            f"Unrealized: {format_currency(f_unrealized)}",
        )
        k2.metric(
            f"Filtered Closed ({date_mode})",
            f"{f_wins}W / {f_losses}L ({len(f_closed)})",
            f"Win Rate: {f_wr:.1f}%",
        )
        k3.metric(
            "💰 Profit Booked (Wins & T1/T2)",
            format_currency(f_profit_booked),
            f"{f_wins} profitable closes",
        )
        k4.metric(
            "Filtered Net Realized P&L",
            format_currency(f_net_realized),
            f"Capital Traded: {format_currency(f_cap_traded)}",
        )

    st.markdown("<div style='height:10px'></div>", unsafe_allow_html=True)

    # FULL-WIDTH TRADES SECTION (Filtered Running, Completed, Ledger & Analytics)
    with st.container(border=True):
        tab_eq_run, tab_fno_run, tab_eq_done, tab_fno_done, tab_ledger, tab_chart = st.tabs([
            f"📈 Running Equity ({len(f_open_eq)})",
            f"🎯 Running F&O ({len(f_open_fno)})",
            f"✅ Done Equity ({len(f_closed_eq)})",
            f"🏁 Done F&O ({len(f_closed_fno)})",
            f"🧾 Execution & Profit Ledger ({len(f_orders)})",
            "📊 Capital & Analytics",
        ])

        with tab_eq_run:
            if f_open_eq:
                eq_cap = sum(p.entry_price * p.quantity for p in f_open_eq)
                eq_val = sum(p.current_price * p.quantity for p in f_open_eq)
                eq_risk = sum(abs(p.entry_price - p.stop_loss) * p.quantity for p in f_open_eq if p.stop_loss > 0)
                s1, s2, s3, s4 = st.columns(4)
                s1.metric("Capital Used", format_currency(eq_cap))
                s2.metric("Current Value", format_currency(eq_val))
                s3.metric("Max Risk at SL", format_currency(eq_risk))
                s4.metric("Unrealized P&L", format_currency(sum(p.unrealized_pnl for p in f_open_eq)))
                st.dataframe(_format_running_df(f_open_eq), use_container_width=True, hide_index=True, height=340)
            else:
                st.info("No running Equity / MIS trades match this filter.")

        with tab_fno_run:
            if f_open_fno:
                fno_cap = sum(p.entry_price * p.quantity for p in f_open_fno)
                fno_val = sum(p.current_price * p.quantity for p in f_open_fno)
                fno_risk = sum(abs(p.entry_price - p.stop_loss) * p.quantity for p in f_open_fno if p.stop_loss > 0)
                s1, s2, s3, s4 = st.columns(4)
                s1.metric("F&O Capital Used", format_currency(fno_cap))
                s2.metric("Current Value", format_currency(fno_val))
                s3.metric("Max Risk at SL", format_currency(fno_risk))
                s4.metric("Unrealized P&L", format_currency(sum(p.unrealized_pnl for p in f_open_fno)))
                st.dataframe(_format_running_df(f_open_fno), use_container_width=True, hide_index=True, height=340)
            else:
                st.info("No running F&O / Commodity trades match this filter.")

        with tab_eq_done:
            if f_closed_eq:
                wins = sum(1 for p in f_closed_eq if p.realized_pnl > 0)
                losses = sum(1 for p in f_closed_eq if p.realized_pnl < 0)
                tot_cap = sum(p.entry_price * p.quantity for p in f_closed_eq)
                c1, c2, c3, c4 = st.columns(4)
                c1.metric("Wins", f"{wins}")
                c2.metric("Losses", f"{losses}")
                c3.metric("Total Capital Traded", format_currency(tot_cap))
                c4.metric("Realized P&L", format_currency(sum(p.realized_pnl for p in f_closed_eq)))
                st.dataframe(_format_completed_df(f_closed_eq), use_container_width=True, hide_index=True, height=320)
            else:
                st.info("No completed Equity trades match this filter.")

        with tab_fno_done:
            if f_closed_fno:
                wins = sum(1 for p in f_closed_fno if p.realized_pnl > 0)
                losses = sum(1 for p in f_closed_fno if p.realized_pnl < 0)
                tot_cap = sum(p.entry_price * p.quantity for p in f_closed_fno)
                c1, c2, c3, c4 = st.columns(4)
                c1.metric("Wins", f"{wins}")
                c2.metric("Losses", f"{losses}")
                c3.metric("Total Capital Traded", format_currency(tot_cap))
                c4.metric("Realized P&L", format_currency(sum(p.realized_pnl for p in f_closed_fno)))
                st.dataframe(_format_completed_df(f_closed_fno), use_container_width=True, hide_index=True, height=320)
            else:
                st.info("No completed F&O / Commodity trades match this filter.")

        with tab_ledger:
            if f_orders:
                df_ledger = _format_orders_ledger_df(f_orders)
                entry_cnt = sum(1 for o in f_orders if not _is_close_order_note(o.notes))
                pb_cnt = sum(
                    1 for o in f_orders
                    if "partial" in str(o.notes or "").lower() or "target" in str(o.notes or "").lower()
                )
                sl_cnt = sum(
                    1 for o in f_orders
                    if "stop loss" in str(o.notes or "").lower() or "stop-loss" in str(o.notes or "").lower()
                )
                tot_comm = sum(o.commission for o in f_orders)
                l1, l2, l3, l4 = st.columns(4)
                l1.metric("Executed Entries", f"{entry_cnt}")
                l2.metric("Profit Bookings (T1/T2)", f"{pb_cnt}")
                l3.metric("Stop-Loss Exits", f"{sl_cnt}")
                l4.metric("Commissions (Filtered)", format_currency(tot_comm))

                st.dataframe(df_ledger, use_container_width=True, hide_index=True, height=320)
                csv_bytes = df_ledger.to_csv(index=False).encode("utf-8")
                st.download_button(
                    "📥 Export Filtered Ledger (CSV)",
                    data=csv_bytes,
                    file_name=f"algotrade_ledger_{date_mode.lower().replace(' ', '_')}.csv",
                    mime="text/csv",
                )
            else:
                st.info("No executions or profit bookings match this filter.")

        with tab_chart:
            ch_left, ch_right = st.columns(2)
            with ch_left:
                eq_val = sum(p.entry_price * p.quantity for p in open_eq_all)
                fno_val = sum(p.entry_price * p.quantity for p in open_fno_all)
                fig = go.Figure(data=[go.Pie(
                    labels=["Available Cash", "Equity / MIS Deployed", "F&O / Commodity Deployed"],
                    values=[max(snap.cash, 0), max(eq_val, 0), max(fno_val, 0)],
                    hole=0.58,
                    marker=dict(colors=["#2D3748", "#00D4AA", "#FFD93D"]),
                    textinfo="label+percent",
                )])
                fig.update_layout(
                    title="Capital Allocation",
                    paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="rgba(0,0,0,0)",
                    font=dict(color="#FAFAFA"),
                    height=330,
                    margin=dict(t=40, b=10, l=10, r=10),
                    showlegend=False,
                )
                st.plotly_chart(fig, use_container_width=True)

            with ch_right:
                if f_closed:
                    daily_map = {}
                    for p in f_closed:
                        d_str = (p.exit_time or p.entry_time or "")[:10]
                        if d_str:
                            daily_map[d_str] = daily_map.get(d_str, 0.0) + p.realized_pnl
                    dates_sorted = sorted(daily_map.keys())
                    vals = [round(daily_map[d], 2) for d in dates_sorted]
                    colors = ["#00D4AA" if v >= 0 else "#FF6B6B" for v in vals]
                    fig_bar = go.Figure(data=[go.Bar(x=dates_sorted, y=vals, marker_color=colors)])
                    fig_bar.update_layout(
                        title=f"Daily Realized P&L ({date_mode})",
                        paper_bgcolor="rgba(0,0,0,0)",
                        plot_bgcolor="rgba(0,0,0,0)",
                        font=dict(color="#FAFAFA"),
                        height=330,
                        margin=dict(t=40, b=30, l=20, r=20),
                        yaxis_title="P&L (₹)",
                    )
                    st.plotly_chart(fig_bar, use_container_width=True)
                else:
                    st.info("No closed trades in the selected filter to plot daily P&L.")

    st.markdown("<div style='height:10px'></div>", unsafe_allow_html=True)

    # LIVE ENGINE CONSOLE (LOGS) SECTION BELOW TRADES (Also respects Date + Level filter)
    with st.container(border=True):
        h_col, lvl_col, clr_col = st.columns([3.5, 1.3, 1.2])
        with h_col:
            st.markdown(f"#### 📜 Live Engine Console ({date_mode})")
        with lvl_col:
            log_lvl_filter = st.selectbox(
                "Log Level",
                ["ALL", "TRADE", "SCAN", "WARN", "ERROR"],
                index=0,
                label_visibility="collapsed",
                key="at_filter_log_lvl",
            )
        with clr_col:
            if st.button("🗑️ Clear Logs", type="secondary", use_container_width=True):
                bot.clear_logs()
                st.rerun()

        logs = bot.get_logs(limit=200)
        filtered_logs = []
        for entry in logs:
            if log_lvl_filter != "ALL" and entry["level"] != log_lvl_filter:
                continue
            if not _date_in_filter(_parse_date_safe(entry.get("time", "")), date_mode, d_start, d_end, today_ist):
                continue
            if sym_search and sym_search not in entry.get("message", "").upper():
                continue
            filtered_logs.append(entry)
            if len(filtered_logs) >= 60:
                break

        if filtered_logs:
            rows_html = []
            for entry in filtered_logs:
                lvl = entry["level"]
                cls = {
                    "TRADE": "badge-trade",
                    "SCAN": "badge-scan",
                    "WARN": "badge-warn",
                    "ERROR": "badge-err",
                }.get(lvl, "badge-info")
                t_short = entry["time"][11:] if len(entry["time"]) >= 19 else entry["time"]
                rows_html.append(
                    f'<div class="log-row">'
                    f'<span class="log-time">[{t_short}]</span> '
                    f'<span class="{cls}">{lvl}</span> '
                    f'<span class="log-msg">{entry["message"]}</span>'
                    f'</div>'
                )
            st.markdown(f'<div class="terminal-box">{"".join(rows_html)}</div>', unsafe_allow_html=True)
        else:
            st.info("No bot activity logs match this filter.")

render_live_portfolio_and_logs()
