"""
AlgoTrade AI - Auto-Trader Pro Terminal UI
Glassmorphic dark trading terminal with live Active Configuration bar,
Plotly analytics, segment-classified Running/Completed trades, and live console logs.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from datetime import datetime
import pytz
import streamlit as st
import pandas as pd
import plotly.graph_objects as go

from ui.styles import CUSTOM_CSS, format_currency, format_pct
from core.auto_trader import AutoTrader, AutoTraderConfig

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
        c1, c2, c3 = st.columns(3)
        with c1:
            universes = ["ALL", "NIFTY_OPTIONS", "BANKNIFTY_OPTIONS", "SENSEX_OPTIONS", "COMMODITIES", "NSE_STOCKS"]
            mode = st.selectbox(
                "Trading Universe",
                universes,
                index=universes.index(bot.config.mode) if bot.config.mode in universes else 0,
            )
            min_grade = st.selectbox(
                "Min Confluence Grade",
                ["A+", "A", "B"],
                index=["A+", "A", "B"].index(bot.config.min_grade),
            )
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
            lots_fno = st.number_input("Lots per F&O Trade", min_value=1, max_value=20, value=bot.config.lots_per_fno_trade)
            fno_profiles = ["BOTH", "INTRADAY", "SWING"]
            cur_prof = getattr(bot.config, "fno_exit_profile", "BOTH")
            fno_exit_profile = st.selectbox(
                "F&O Exit Strategy",
                fno_profiles,
                index=fno_profiles.index(cur_prof) if cur_prof in fno_profiles else 0,
                help="BOTH: Intraday (-15/+15/+28%) on Weak/Grade B, Swing (-28/+35/+75%) on Strong/Grade A+",
            )
        with c5:
            mis_leverage = st.selectbox(
                "MIS Equity Leverage",
                [1, 2, 3, 5],
                index=[1, 2, 3, 5].index(getattr(bot.config, "mis_leverage", 5)) if getattr(bot.config, "mis_leverage", 5) in [1, 2, 3, 5] else 3,
            )
            fno_max_one_per_underlying = st.checkbox(
                "1 F&O per Asset",
                value=getattr(bot.config, "fno_max_one_per_underlying", True),
                help="Prevent opening multiple overlapping strikes on the same asset (e.g. Gold/Crude)",
            )
        with c6:
            demo_24_7 = st.checkbox("24/7 Demo Mode", value=bot.config.demo_24_7)
            mis_intraday_mode = st.checkbox("MIS 3:15 PM Sq-Off", value=getattr(bot.config, "mis_intraday_mode", True))
            enable_reversal_guardian = st.checkbox("Reversal Guardian", value=getattr(bot.config, "enable_reversal_guardian", True))

        if st.button("💾 Apply & Save Configuration", type="primary", use_container_width=True):
            bot.save_config(AutoTraderConfig(
                mode=mode,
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
    closed_pos = bot.paper_trader.get_closed_positions(limit=100)

    open_fno = [p for p in open_pos if _is_fno_symbol(p.symbol)]
    open_eq = [p for p in open_pos if not _is_fno_symbol(p.symbol)]
    closed_fno = [p for p in closed_pos if _is_fno_symbol(p.symbol)]
    closed_eq = [p for p in closed_pos if not _is_fno_symbol(p.symbol)]

    fno_pnl = sum(p.unrealized_pnl for p in open_fno) + sum(p.realized_pnl for p in closed_fno)
    eq_pnl = sum(p.unrealized_pnl for p in open_eq) + sum(p.realized_pnl for p in closed_eq)

    # KPI Row
    p1, p2, p3, p4, p5 = st.columns(5)
    p1.metric("Portfolio Value", format_currency(snap.total_value), f"Cash: {format_currency(snap.cash)}")
    p2.metric("Total Net P&L", format_currency(snap.total_pnl), format_pct(snap.total_pnl_pct))
    p3.metric("📈 Equity / MIS", f"{len(open_eq)} Run · {len(closed_eq)} Done", f"P&L: {format_currency(eq_pnl)}")
    p4.metric("🎯 F&O / Commodity", f"{len(open_fno)} Run · {len(closed_fno)} Done", f"P&L: {format_currency(fno_pnl)}")
    p5.metric("Win Rate", f"{snap.win_rate:.1f}%", f"Avg R: {snap.avg_r_multiple:.2f}R")

    st.markdown("<div style='height:10px'></div>", unsafe_allow_html=True)

    # FULL-WIDTH TRADES SECTION (Running & Completed with Capital Details)
    with st.container(border=True):
        tab_eq_run, tab_fno_run, tab_eq_done, tab_fno_done, tab_chart = st.tabs([
            f"📈 Running Equity ({len(open_eq)})",
            f"🎯 Running F&O ({len(open_fno)})",
            f"✅ Done Equity ({len(closed_eq)})",
            f"🏁 Done F&O ({len(closed_fno)})",
            "📊 Capital & Analytics",
        ])

        with tab_eq_run:
            if open_eq:
                eq_cap = sum(p.entry_price * p.quantity for p in open_eq)
                eq_val = sum(p.current_price * p.quantity for p in open_eq)
                eq_risk = sum(abs(p.entry_price - p.stop_loss) * p.quantity for p in open_eq if p.stop_loss > 0)
                s1, s2, s3, s4 = st.columns(4)
                s1.metric("Capital Used", format_currency(eq_cap))
                s2.metric("Current Value", format_currency(eq_val))
                s3.metric("Max Risk at SL", format_currency(eq_risk))
                s4.metric("Unrealized P&L", format_currency(sum(p.unrealized_pnl for p in open_eq)))
                st.dataframe(_format_running_df(open_eq), use_container_width=True, hide_index=True, height=340)
            else:
                st.info("No running Equity / MIS trades.")

        with tab_fno_run:
            if open_fno:
                fno_cap = sum(p.entry_price * p.quantity for p in open_fno)
                fno_val = sum(p.current_price * p.quantity for p in open_fno)
                fno_risk = sum(abs(p.entry_price - p.stop_loss) * p.quantity for p in open_fno if p.stop_loss > 0)
                s1, s2, s3, s4 = st.columns(4)
                s1.metric("F&O Capital Used", format_currency(fno_cap))
                s2.metric("Current Value", format_currency(fno_val))
                s3.metric("Max Risk at SL", format_currency(fno_risk))
                s4.metric("Unrealized P&L", format_currency(sum(p.unrealized_pnl for p in open_fno)))
                st.dataframe(_format_running_df(open_fno), use_container_width=True, hide_index=True, height=340)
            else:
                st.info("No running F&O / Commodity Option trades yet.")

        with tab_eq_done:
            if closed_eq:
                wins = sum(1 for p in closed_eq if p.realized_pnl > 0)
                losses = sum(1 for p in closed_eq if p.realized_pnl < 0)
                tot_cap = sum(p.entry_price * p.quantity for p in closed_eq)
                c1, c2, c3, c4 = st.columns(4)
                c1.metric("Wins", f"{wins}")
                c2.metric("Losses", f"{losses}")
                c3.metric("Total Capital Traded", format_currency(tot_cap))
                c4.metric("Realized P&L", format_currency(sum(p.realized_pnl for p in closed_eq)))
                st.dataframe(_format_completed_df(closed_eq), use_container_width=True, hide_index=True, height=300)
            else:
                st.info("No completed Equity trades yet.")

        with tab_fno_done:
            if closed_fno:
                wins = sum(1 for p in closed_fno if p.realized_pnl > 0)
                losses = sum(1 for p in closed_fno if p.realized_pnl < 0)
                tot_cap = sum(p.entry_price * p.quantity for p in closed_fno)
                c1, c2, c3, c4 = st.columns(4)
                c1.metric("Wins", f"{wins}")
                c2.metric("Losses", f"{losses}")
                c3.metric("Total Capital Traded", format_currency(tot_cap))
                c4.metric("Realized P&L", format_currency(sum(p.realized_pnl for p in closed_fno)))
                st.dataframe(_format_completed_df(closed_fno), use_container_width=True, hide_index=True, height=300)
            else:
                st.info("No completed F&O / Commodity trades yet.")

        with tab_chart:
            eq_val = sum(p.entry_price * p.quantity for p in open_eq)
            fno_val = sum(p.entry_price * p.quantity for p in open_fno)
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

    st.markdown("<div style='height:10px'></div>", unsafe_allow_html=True)

    # LIVE ENGINE CONSOLE (LOGS) SECTION BELOW TRADES
    with st.container(border=True):
        h_col, clr_col = st.columns([5, 1])
        with h_col:
            st.markdown("#### 📜 Live Engine Console (Activity Logs)")
        with clr_col:
            if st.button("🗑️ Clear Logs", type="secondary", use_container_width=True):
                bot.clear_logs()
                st.rerun()

        logs = bot.get_logs(limit=45)
        if logs:
            rows_html = []
            for entry in logs:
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
            st.info("No bot activity logged yet.")

render_live_portfolio_and_logs()
