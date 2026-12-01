"""
AlgoTrade AI - F&O & Option Chain Page
Live Option Chain, OI/PCR/Max Pain Analytics, Greeks, and F&O Paper Trading
for NIFTY 50, BANK NIFTY, and FINNIFTY.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import streamlit as st
import plotly.graph_objects as go
import pandas as pd

from ui.styles import CUSTOM_CSS, signal_badge, grade_badge, format_currency
from core.fno_engine import FnOEngine, ALL_FNO_SPECS
from core.index_breadth_engine import IndexBreadthEngine
from core.data_fetcher import DataFetcher
from core.indicators import TechnicalIndicators
from core.regime_detector import RegimeDetector
from core.confluence_engine import ConfluenceEngine
from core.paper_trader import PaperTrader
from config.settings import PAPER_TRADING_CAPITAL

st.set_page_config(
    page_title="AlgoTrade AI - F&O Options",
    page_icon="🎯",
    layout="wide",
)
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

# Initialize session objects
if "fno_engine" not in st.session_state:
    st.session_state.fno_engine = FnOEngine()
if "paper_trader" not in st.session_state:
    st.session_state.paper_trader = PaperTrader(initial_capital=PAPER_TRADING_CAPITAL)

fno: FnOEngine = st.session_state.fno_engine
trader: PaperTrader = st.session_state.paper_trader

# ════════════════════════════════════════════════════════
# HEADER & CONTROLS
# ════════════════════════════════════════════════════════
col_title, col_idx, col_ref = st.columns([3, 1.5, 1])
with col_title:
    st.markdown("## 🎯 F&O & Commodity Option Chain")
    st.caption("NIFTY 50 · BANK NIFTY · SENSEX · FINNIFTY · CRUDEOIL · GOLD · SILVER · NATURALGAS")

with col_idx:
    selected_index = st.selectbox(
        "Select Index / Commodity",
        ["NIFTY", "BANKNIFTY", "SENSEX", "FINNIFTY", "CRUDEOIL", "GOLD", "SILVER", "NATURALGAS"],
        index=0,
    )

with col_ref:
    st.markdown("<br>", unsafe_allow_html=True)
    force_refresh = st.button("⟳ Refresh Chain", use_container_width=True)

# Fetch Option Chain
with st.spinner(f"Loading {selected_index} Option Chain..."):
    oc = fno.get_option_chain(selected_index, num_strikes=10, force_refresh=force_refresh)

# Source badge
source_label = (
    "🟢 Live NSE Option Chain"
    if oc.data_source == "NSE_LIVE"
    else "🟡 Live Spot + Black-Scholes Model (NSE API throttled/closed)"
)
st.caption(f"Data Source: {source_label} | Expiry: **{oc.expiry_date}** ({oc.days_to_expiry:.1f} days left) | Updated: {oc.timestamp}")

# ════════════════════════════════════════════════════════
# TOP METRICS ROW
# ════════════════════════════════════════════════════════
m1, m2, m3, m4, m5 = st.columns(5)
m1.metric(f"{selected_index} Spot", f"₹{oc.spot_price:,.2f}", f"ATM: {oc.atm_strike}")
m2.metric("India VIX", f"{oc.india_vix:.2f}")
m3.metric("PCR (OI)", f"{oc.pcr_oi:.2f}", oc.oi_sentiment)
m4.metric("Max Pain", f"{oc.max_pain_strike:,}")
m5.metric(
    "Key OI Walls",
    f"S: {oc.support_strikes[0] if oc.support_strikes else '-'}",
    f"R: {oc.resistance_strikes[0] if oc.resistance_strikes else '-'}",
)

st.markdown("---")

# ════════════════════════════════════════════════════════
# TABS: OPTION CHAIN | OI CHART | AI TRADE & EXECUTION
# ════════════════════════════════════════════════════════
tab_chain, tab_oi, tab_breadth, tab_trade = st.tabs([
    "📊 Live Option Chain",
    "📈 OI & Max Pain Chart",
    "🔥 Constituent Heatmap & Breadth",
    "🤖 AI F&O Trade & Paper Execution",
])

with tab_chain:
    st.markdown(f"#### {selected_index} Option Chain (Calls on Left | Strikes Center | Puts on Right)")
    df_display = oc.chain_df.copy()

    def _highlight_atm(row):
        if row["Strike"] == oc.atm_strike:
            return ["background-color: rgba(0, 212, 170, 0.18); font-weight: bold;"] * len(row)
        return [""] * len(row)

    cols_order = [
        "CE_OI", "CE_Chg_OI", "CE_IV", "CE_Delta", "CE_Theta", "CE_LTP",
        "Strike",
        "PE_LTP", "PE_Theta", "PE_Delta", "PE_IV", "PE_Chg_OI", "PE_OI",
    ]
    styled_df = df_display[cols_order].style.apply(_highlight_atm, axis=1).format({
        "CE_OI": "{:,}",
        "CE_Chg_OI": "{:+,}",
        "CE_IV": "{:.1f}%",
        "CE_Delta": "{:.2f}",
        "CE_Theta": "{:.1f}",
        "CE_LTP": "₹{:.2f}",
        "Strike": "{:,}",
        "PE_LTP": "₹{:.2f}",
        "PE_Theta": "{:.1f}",
        "PE_Delta": "{:.2f}",
        "PE_IV": "{:.1f}%",
        "PE_Chg_OI": "{:+,}",
        "PE_OI": "{:,}",
    })
    st.dataframe(styled_df, use_container_width=True, height=550)

with tab_oi:
    st.markdown("#### Open Interest Distribution (Call Resistance vs Put Support)")
    df_c = oc.chain_df
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=df_c["Strike"],
        y=df_c["CE_OI"],
        name="Call OI (Resistance)",
        marker_color="#FF6B6B",
    ))
    fig.add_trace(go.Bar(
        x=df_c["Strike"],
        y=df_c["PE_OI"],
        name="Put OI (Support)",
        marker_color="#00D4AA",
    ))
    fig.add_vline(x=oc.atm_strike, line_dash="dash", line_color="#FFD93D", annotation_text=f"ATM {oc.atm_strike}")
    fig.add_vline(x=oc.max_pain_strike, line_dash="dot", line_color="#4ECDC4", annotation_text=f"Max Pain {oc.max_pain_strike}")

    fig.update_layout(
        barmode="group",
        plot_bgcolor="#0E1117",
        paper_bgcolor="#0E1117",
        font=dict(color="#FAFAFA"),
        xaxis=dict(title="Strike Price", gridcolor="#1E2229"),
        yaxis=dict(title="Open Interest", gridcolor="#1E2229"),
        height=480,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    st.plotly_chart(fig, use_container_width=True)

with tab_trade:
    col_ai, col_manual = st.columns(2)

    with col_ai:
        st.markdown("#### 🧠 AI Confluence F&O Setup")
        spec = ALL_FNO_SPECS[selected_index]
        lot_size = spec["lot_size"]

        if st.button(f"🔍 Analyze {selected_index} Spot & Generate F&O Setup", use_container_width=True):
            with st.spinner("Running Regime + Confluence + Option Chain analysis..."):
                fetcher = DataFetcher()
                df_spot = fetcher.get_stock_data(spec["yf_symbol"], period="6mo", interval="1d")
                if not df_spot.empty:
                    df_ind = TechnicalIndicators.add_all_indicators(df_spot)
                    regime = RegimeDetector().detect(df_ind)
                    decision = ConfluenceEngine(capital=PAPER_TRADING_CAPITAL).analyze(
                        df=df_ind, symbol=spec["yf_symbol"]
                    )
                    setup = fno.recommend_option_trade(
                        index_symbol=selected_index,
                        spot_direction=decision.direction,
                        regime_name=regime.regime.value,
                        confluence_score=decision.confluence_score,
                        grade=decision.grade.value,
                        lots=1,
                    )
                    st.session_state["last_fno_analysis"] = (decision, regime, setup)

        if "last_fno_analysis" in st.session_state:
            decision, regime, setup = st.session_state["last_fno_analysis"]
            st.markdown(
                f"**Spot Signal:** {signal_badge(decision.signal.value)} &nbsp; "
                f"**Grade:** {grade_badge(decision.grade.value)} &nbsp; "
                f"**Score:** `{decision.confluence_score}/15`",
                unsafe_allow_html=True,
            )
            st.info(f"**Regime:** {regime.regime.value} ({regime.confidence:.0f}%) — Strategy: `{regime.recommended_strategy}`")

            if setup:
                st.success(f"**Recommended Contract:** `{setup.contract_name}` ({setup.action})")
                st.write(f"- **Strategy:** {setup.strategy_name}")
                st.write(f"- **Entry Premium:** ₹{setup.entry_premium:.2f} | **Qty:** {setup.quantity} ({setup.lots} Lot)")
                st.write(f"- **Stop-Loss:** ₹{setup.stop_loss_premium:.2f} | **T1:** ₹{setup.target_1_premium:.2f} | **T2:** ₹{setup.target_2_premium:.2f}")
                st.write(f"- **Greeks:** Delta `{setup.delta:.2f}` | Theta `{setup.theta:.2f}/day` | IV `{setup.iv:.1f}%`")

                if st.button(f"⚡ Execute AI Paper Trade ({setup.contract_name})", use_container_width=True):
                    order = trader.place_order(
                        symbol=setup.contract_name,
                        side=setup.action,
                        quantity=setup.quantity,
                        order_type="MARKET",
                        price=setup.entry_premium,
                        stop_loss=setup.stop_loss_premium,
                        target_1=setup.target_1_premium,
                        target_2=setup.target_2_premium,
                        grade=setup.grade,
                        confluence_score=setup.confluence_score,
                        notes=f"AI F&O | {setup.strategy_name} | Expiry {setup.expiry_date}",
                    )
                    if order.status == "FILLED":
                        st.success(f"✅ Paper Order FILLED: {setup.action} {setup.contract_name} x{setup.quantity} @ ₹{setup.entry_premium:.2f}")
                    else:
                        st.error(f"❌ Order rejected: {order.notes}")
            else:
                st.warning("No directional F&O trade recommended right now (Confluence is HOLD / Neutral).")

    with col_manual:
        st.markdown("#### 🛠️ Manual Option Chain Paper Order")
        strikes_list = oc.chain_df["Strike"].tolist()
        default_idx = strikes_list.index(oc.atm_strike) if oc.atm_strike in strikes_list else 0

        m_strike = st.selectbox("Strike Price", strikes_list, index=default_idx)
        c1, c2 = st.columns(2)
        with c1:
            m_type = st.selectbox("Option Type", ["CE", "PE"])
        with c2:
            m_side = st.selectbox("Side", ["BUY", "SELL"])

        m_lots = st.number_input("Lots", min_value=1, max_value=50, value=1)
        lot_size = ALL_FNO_SPECS[selected_index]["lot_size"]
        m_qty = int(m_lots * lot_size)

        row_m = oc.chain_df[oc.chain_df["Strike"] == m_strike].iloc[0]
        m_ltp = float(row_m[f"{m_type}_LTP"])
        m_cost = m_ltp * m_qty

        st.write(f"**Contract:** `{selected_index} {m_strike} {m_type}` | **Lot Size:** {lot_size} | **Total Qty:** {m_qty}")
        st.write(f"**Live LTP:** ₹{m_ltp:.2f} | **Est. Value:** {format_currency(m_cost)}")

        sl_pct = st.slider("Stop-Loss (%)", 10, 60, 25)
        tp_pct = st.slider("Target (%)", 15, 150, 40)

        if m_side == "BUY":
            m_sl = round(m_ltp * (1 - sl_pct / 100), 2)
            m_t1 = round(m_ltp * (1 + tp_pct / 100), 2)
        else:
            m_sl = round(m_ltp * (1 + sl_pct / 100), 2)
            m_t1 = round(max(m_ltp * (1 - tp_pct / 100), 0.5), 2)

        if st.button(f"🟢 Place {m_side} Paper Order", use_container_width=True):
            contract = f"{selected_index} {m_strike} {m_type}"
            order = trader.place_order(
                symbol=contract,
                side=m_side,
                quantity=m_qty,
                order_type="MARKET",
                price=m_ltp,
                stop_loss=m_sl,
                target_1=m_t1,
                notes=f"Manual F&O Paper Trade | Expiry {oc.expiry_date}",
            )
            if order.status == "FILLED":
                st.success(f"✅ FILLED: {m_side} {contract} x{m_qty} @ ₹{m_ltp:.2f} (SL: ₹{m_sl}, T1: ₹{m_t1})")
            else:
                st.error(f"❌ Order rejected: {order.notes}")

with tab_breadth:
    if IndexBreadthEngine.is_supported(selected_index):
        st.markdown(f"#### 🔥 {selected_index} Constituent Heatmap & Weighted Breadth")
        b_col1, b_col2 = st.columns([1.2, 3])
        with b_col1:
            b_tf = st.selectbox("Analysis Timeframe", ["15m", "5m", "1d"], index=0, key="breadth_tf")
        with b_col2:
            st.caption("Tracks the heavyweight stocks that mathematically drive the index (`VWAP`, `EMA 8/21`, `RSI 14`, and `Day % Change`).")

        if "breadth_engine" not in st.session_state:
            st.session_state.breadth_engine = IndexBreadthEngine()

        with st.spinner(f"Analyzing {selected_index} constituent stocks..."):
            b_res = st.session_state.breadth_engine.analyze(selected_index, interval=b_tf, force_refresh=force_refresh)

        if b_res and b_res.constituents:
            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Weighted Breadth", f"{b_res.weighted_score:+.1f}%", b_res.breadth_signal)
            k2.metric("Bullish Weight", f"{b_res.bullish_weight_pct:.1f}%")
            k3.metric("Bearish Weight", f"{b_res.bearish_weight_pct:.1f}%")
            k4.metric("Adv / Dec", f"{b_res.advancers} 🟢 / {b_res.decliners} 🔴")

            st.markdown("<br>", unsafe_allow_html=True)

            # Visual Heatmap Grid (4 tiles per row)
            cols_per_row = 4
            for i in range(0, len(b_res.constituents), cols_per_row):
                row_items = b_res.constituents[i:i + cols_per_row]
                cols = st.columns(cols_per_row)
                for col, c in zip(cols, row_items):
                    if c.change_pct >= 0.5:
                        bg = "rgba(0, 212, 170, 0.22)"
                        bd = "#00D4AA"
                    elif c.change_pct > 0:
                        bg = "rgba(0, 212, 170, 0.10)"
                        bd = "rgba(0, 212, 170, 0.45)"
                    elif c.change_pct <= -0.5:
                        bg = "rgba(255, 107, 107, 0.22)"
                        bd = "#FF6B6B"
                    else:
                        bg = "rgba(255, 107, 107, 0.10)"
                        bd = "rgba(255, 107, 107, 0.45)"

                    vwap_tag = "Above VWAP" if c.above_vwap else "Below VWAP"
                    col.markdown(
                        f"""
                        <div style="background:{bg}; border:1px solid {bd}; border-radius:10px;
                                    padding:12px; margin-bottom:10px; text-align:center;">
                            <div style="font-weight:700; color:#F8FAFC; font-size:0.92rem;">{c.name}</div>
                            <div style="color:#94A3B8; font-size:0.74rem;">Weight: {c.weight_pct:.1f}% · {vwap_tag}</div>
                            <div style="font-size:1.15rem; font-weight:800; color:#FFFFFF; margin:4px 0;">
                                ₹{c.price:,.2f} <span style="font-size:0.85rem;">({c.change_pct:+.2f}%)</span>
                            </div>
                            <div style="font-size:0.75rem; color:#CBD5E1;">RSI: {c.rsi} · Bias: <b>{c.bias}</b></div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

            df_b = pd.DataFrame([
                {
                    "Stock": c.name,
                    "Symbol": c.symbol,
                    "Index Weight (%)": c.weight_pct,
                    "LTP (₹)": c.price,
                    "Day Chg (%)": c.change_pct,
                    "VWAP": "✅ Above" if c.above_vwap else "❌ Below",
                    "EMA 8/21": "🟢 Bullish" if c.ema_bullish else "🔴 Bearish",
                    "RSI (14)": c.rsi,
                    "Score": c.stock_score,
                    "Bias": c.bias,
                }
                for c in b_res.constituents
            ])
            st.dataframe(df_b, use_container_width=True, hide_index=True)
        else:
            st.warning("Could not load constituent data right now.")
    else:
        st.info(f"Constituent Heatmap is available for **BANKNIFTY**, **NIFTY**, and **SENSEX** (selected: `{selected_index}`).")
