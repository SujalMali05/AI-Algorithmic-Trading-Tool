"""
Page 8: Broker API Setup & Live Feed (Angel One SmartAPI)
Provides a 100% local, password-masked credential vault (saved only to
gitignored `data/angelone_credentials.json`) and live SmartAPI connection,
TOTP login, Scrip Master sync, WebSocket V2 streaming, and quote testing.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from datetime import datetime, timedelta
import pandas as pd
import streamlit as st

from core.broker_angelone import (
    CREDENTIALS_FILE,
    SCRIP_MASTER_FILE,
    get_angelone_broker,
)
from ui.styles import CUSTOM_CSS

st.set_page_config(
    page_title="Broker API — AlgoTrade AI",
    page_icon="🔌",
    layout="wide",
)
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

broker = get_angelone_broker()
saved_creds = broker.load_credentials()
session_info = broker.get_session_info()

# ── Header ───────────────────────────────────────────────────────────────
st.markdown(
    """
    <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px;">
        <div>
            <h1 style="margin:0;">🔌 Angel One SmartAPI — Local Vault & Live Feed</h1>
            <p style="color:#94a3b8;margin-top:4px;">
                Credentials are stored <b>strictly on your local machine</b> in a gitignored file and never sent to chat or GitHub.
            </p>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# ── Status Strip ─────────────────────────────────────────────────────────
col_s1, col_s2, col_s3, col_s4 = st.columns(4)
with col_s1:
    vault_status = "Saved Locally" if broker.has_credentials() else "Not Configured"
    st.metric("Local Vault", vault_status)
with col_s2:
    conn_status = (
        f"Connected ({session_info.get('client_code')})"
        if session_info.get("logged_in")
        else "Disconnected"
    )
    st.metric("SmartAPI Session", conn_status)
with col_s3:
    mode_label = (
        "PAPER (Live Data + Virtual Orders)"
        if session_info.get("trading_mode", "PAPER") == "PAPER"
        else "LIVE (Disabled Safety)"
    )
    st.metric("Execution Mode", mode_label)
with col_s4:
    ws_label = "Streaming" if session_info.get("ws_connected") else "Idle"
    st.metric("WebSocket V2", ws_label)

st.divider()

# ── Security Notice ──────────────────────────────────────────────────────
st.info(
    "🔒 **Zero-Leak Security:** Every secret field below uses `type='password'` masking and writes directly to "
    f"`{CREDENTIALS_FILE}`, which is excluded by `.gitignore`. Never paste your API Key, PIN, or TOTP Secret into any chat.",
    icon="🛡️",
)

# ── Section 1: Credential Vault Form ─────────────────────────────────────
left_col, right_col = st.columns([1.15, 1])

with left_col:
    st.subheader("1️⃣ Enter & Save Angel One Credentials (Local Only)")

    with st.form("angelone_credentials_form", clear_on_submit=False):
        api_key_input = st.text_input(
            "SmartAPI Key",
            value=saved_creds.get("api_key", ""),
            type="password",
            placeholder="Paste your Angel One SmartAPI Key",
        )
        client_code_input = st.text_input(
            "Angel One Client Code / User ID",
            value=saved_creds.get("client_code", ""),
            type="password",
            placeholder="e.g., A123456",
        )
        pin_input = st.text_input(
            "4-Digit Angel One PIN",
            value=saved_creds.get("pin", ""),
            type="password",
            max_chars=6,
            placeholder="4-digit MPIN",
        )
        totp_input = st.text_input(
            "TOTP Secret Key (Base32 string from SmartAPI Enable TOTP)",
            value=saved_creds.get("totp_secret", ""),
            type="password",
            placeholder="Base32 TOTP secret (spaces automatically stripped)",
        )

        trading_mode = st.radio(
            "Trading Mode",
            options=["PAPER", "LIVE"],
            index=0 if saved_creds.get("trading_mode", "PAPER") == "PAPER" else 1,
            horizontal=True,
            help="PAPER uses real-time Angel One market data while executing all orders virtually via PaperTrader.",
        )
        if trading_mode == "LIVE":
            st.warning(
                "⚠️ Live real-money order placement is currently locked to Paper Verification first. "
                "Keep **PAPER** selected while validating your SmartAPI feed."
            )

        btn_col1, btn_col2 = st.columns(2)
        with btn_col1:
            save_clicked = st.form_submit_button(
                "💾 Save Credentials Locally", use_container_width=True, type="primary"
            )
        with btn_col2:
            delete_clicked = st.form_submit_button(
                "🗑️ Wipe Local Credentials", use_container_width=True
            )

        if save_clicked:
            if not all([api_key_input.strip(), client_code_input.strip(), pin_input.strip(), totp_input.strip()]):
                st.error("Please fill in all 4 fields before saving.")
            else:
                broker.save_credentials(
                    api_key=api_key_input,
                    client_code=client_code_input,
                    pin=pin_input,
                    totp_secret=totp_input,
                    trading_mode="PAPER" if trading_mode == "PAPER" else "PAPER",
                )
                st.success("✅ Credentials saved securely to local gitignored vault! (Paper Mode active)")
                st.rerun()

        if delete_clicked:
            broker.stop_websocket()
            if broker.delete_credentials():
                st.success("🗑️ Local credential file deleted.")
                st.rerun()
            else:
                st.info("No saved credential file found.")

# ── Section 2: Connection, TOTP Test & Scrip Master ──────────────────────
with right_col:
    st.subheader("2️⃣ Authenticate & Sync Instrument Master")

    c1, c2 = st.columns(2)
    with c1:
        if st.button("🔐 Test Login (TOTP)", use_container_width=True, type="primary"):
            with st.spinner("Generating TOTP & authenticating with SmartAPI..."):
                ok, msg = broker.login()
            if ok:
                st.success(f"✅ {msg}")
            else:
                st.error(f"❌ {msg}")

    with c2:
        if st.button("📥 Sync Scrip Master", use_container_width=True):
            with st.spinner("Downloading OpenAPIScripMaster.json..."):
                ok, count = broker.sync_scrip_master(force=True)
            if ok:
                st.success(f"✅ Synced {count:,} instruments locally!")
            else:
                st.error("❌ Failed to sync Scrip Master. Check internet connection.")

    if session_info.get("logged_in"):
        prof = session_info.get("profile") or {}
        st.success(
            f"**Active Session:** `{session_info.get('client_code')}` · "
            f"Name: `{prof.get('name', 'Verified')}` · "
            f"Last Login: `{session_info.get('last_login_at')}`"
        )

    st.markdown("---")
    st.markdown("**3️⃣ WebSocket V2 Real-Time Tick Stream**")
    ws_c1, ws_c2 = st.columns(2)
    with ws_c1:
        if st.button("📡 Start Index WebSocket Feed", use_container_width=True):
            # ExchangeType 1 = NSE CM (NIFTY 26000, BANKNIFTY 26009), 3 = BSE CM (SENSEX 99919000)
            tokens = [
                {"exchangeType": 1, "tokens": ["26000", "26009"]},
                {"exchangeType": 3, "tokens": ["99919000"]},
            ]
            ok, msg = broker.start_websocket(tokens)
            if ok:
                st.success(f"✅ {msg}")
            else:
                st.error(f"❌ {msg}")
    with ws_c2:
        if st.button("⏹️ Stop WebSocket Feed", use_container_width=True):
            broker.stop_websocket()
            st.info("WebSocket stream stopped.")

    ticks = broker.get_all_live_ticks()
    if ticks:
        st.caption("Latest Live WebSocket Ticks:")
        st.dataframe(pd.DataFrame(list(ticks.values())), use_container_width=True, hide_index=True)

st.divider()

# ── Section 3: Scrip Search & Live Quote Tester ──────────────────────────
st.subheader("4️⃣ Live Quote & Historical Candle Tester")

q_col1, q_col2, q_col3 = st.columns([1.2, 1.8, 1])
with q_col1:
    exch_choice = st.selectbox("Exchange", ["NSE", "NFO", "BSE", "BFO"], index=0)
with q_col2:
    search_query = st.text_input(
        "Search Symbol in Scrip Master (e.g., RELIANCE-EQ, HDFCBANK-EQ, NIFTY)",
        value="NIFTY",
    )
with q_col3:
    st.write("")
    st.write("")
    run_search = st.button("🔎 Search Scrips", use_container_width=True)

if run_search and search_query.strip():
    matches = broker.search_scrips(search_query, exchange=exch_choice, limit=15)
    if matches:
        df_matches = pd.DataFrame(matches)[
            [c for c in ("token", "symbol", "name", "exch_seg", "instrumenttype", "lotsize", "expiry") if c in matches[0]]
        ]
        st.dataframe(df_matches, use_container_width=True, hide_index=True)
    else:
        st.warning("No matches found. Click **Sync Scrip Master** above if you haven't synced yet.")

st.markdown("**Test Live LTP & 15m Candles (`SmartConnect`)**")
t_c1, t_c2, t_c3, t_c4 = st.columns([1, 1.5, 1.2, 1])
with t_c1:
    test_exch = st.selectbox("Test Exchange", ["NSE", "NFO", "BSE", "BFO"], index=0, key="test_exch")
with t_c2:
    test_symbol = st.text_input("Trading Symbol", value="NIFTY", key="test_sym")
with t_c3:
    test_token = st.text_input("Symbol Token", value="26000", key="test_tok")
with t_c4:
    st.write("")
    st.write("")
    fetch_btn = st.button("⚡ Fetch Live Quote", use_container_width=True)

if fetch_btn:
    if not broker.is_logged_in:
        st.error("Please click **Test Login (TOTP)** first.")
    else:
        ltp = broker.get_ltp(test_exch, test_symbol, test_token)
        if ltp is not None:
            st.success(f"**{test_exch}:{test_symbol}** (Token `{test_token}`) Live LTP: **₹{ltp:,.2f}**")
        else:
            st.warning("Could not fetch LTP for that symbol/token pair.")

        now = datetime.now()
        from_dt = (now - timedelta(days=5)).strftime("%Y-%m-%d 09:15")
        to_dt = now.strftime("%Y-%m-%d %H:%M")
        candles = broker.get_historical_candles(test_exch, test_token, "15m", from_dt, to_dt)
        if not candles.empty:
            st.caption(f"Last {min(10, len(candles))} 15-minute candles from Angel One:")
            st.dataframe(candles.tail(10), use_container_width=True)
