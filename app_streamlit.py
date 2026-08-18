"""
app_streamlit.py (UPDATED)
Streamlit app with optional Zerodha Kite live quotes and scheduled mark-to-market (paper mode).
Run: streamlit run app_streamlit.py
"""
import streamlit as st
import pandas as pd
import datetime
import time
import threading

from data import get_spot
from backtest import BacktestEngine
from paper_trader import PaperTrader

# New: kite connector (optional)
try:
    from kite_connector import KiteConnector
    KITE_AVAILABLE = True
except Exception:
    KiteConnector = None
    KITE_AVAILABLE = False

st.title("NIFTY Options Research: Starter (with Kite live quotes)")

st.sidebar.header("Spot / Backtest inputs")
start = st.sidebar.date_input("Start date", datetime.date(2023,1,1))
end = st.sidebar.date_input("End date", datetime.date(2023,12,31))
symbol = st.sidebar.selectbox("Spot symbol for yfinance", ['^NSEI','^BSESN'])
if st.sidebar.button("Load spot"):
    df = get_spot(symbol, start=start.isoformat(), end=(end+datetime.timedelta(days=1)).isoformat())
    st.write(df.tail())
    st.session_state['spot'] = df

# Kite configuration
st.sidebar.markdown("---")
st.sidebar.header("Zerodha Kite (optional)")
st.sidebar.write("Provide Kite API key and access token or set env vars KITE_API_KEY and KITE_ACCESS_TOKEN.")
kite_api_key = st.sidebar.text_input("Kite API Key", value="", type="password")
kite_access_token = st.sidebar.text_input("Kite Access Token", value="", type="password")
if st.sidebar.button("Init Kite Connector"):
    if not KITE_AVAILABLE:
        st.error("kite_connector.py or kiteconnect SDK not available. Install kiteconnect and add kite_connector.py.")
    else:
        try:
            kc = KiteConnector(api_key=kite_api_key or None, access_token=kite_access_token or None)
            df_instruments = kc.load_instruments()
            st.session_state['kite'] = kc
            st.success(f"Loaded {len(df_instruments)} instruments (cached).")
        except Exception as e:
            st.error(f"Failed to init KiteConnector: {e}")

# Live quoting and mark-to-market
st.sidebar.markdown("---")
st.sidebar.header("Live quoting / Mark-to-market")
underlying = st.sidebar.text_input("Underlying (e.g., NIFTY)", value="NIFTY")
expiry = st.sidebar.date_input("Expiry (for lookups)", datetime.date.today())
strike = st.sidebar.number_input("Strike", value=18200)
opt_type = st.sidebar.selectbox("Option type", ['CE','PE'])
poll_interval = st.sidebar.number_input("Poll interval (s)", min_value=1, value=10)

start_live = st.sidebar.button("Start live MTM")
stop_live = st.sidebar.button("Stop live MTM")

# container for live table
live_container = st.empty()

def live_worker(stop_flag, kc, tradingsymbol=None, token=None, interval=10):
    """
    Poll LTP and update session_state['live_quotes'] with timestamp, ltp.
    """
    while not stop_flag['stop']:
        now = datetime.datetime.utcnow()
        result = None
        if token:
            result = kc.get_ltp_by_token(token)
        elif tradingsymbol:
            result = kc.get_ltp_by_tradingsymbol(tradingsymbol)
        else:
            result = {'error': 'no instrument specified'}
        entry = {'timestamp': now.isoformat(), 'result': result}
        # append to session_state store
        if 'live_quotes' not in st.session_state:
            st.session_state['live_quotes'] = []
        st.session_state['live_quotes'].append(entry)
        # update UI
        display_df = pd.DataFrame([{
            'time': e['timestamp'],
            'last_price': (e['result'].get('last_price') if isinstance(e['result'], dict) else None),
            'raw': str(e['result'])
        } for e in reversed(st.session_state['live_quotes'][-20:])])
        live_container.write(display_df)
        time.sleep(interval)

# start / stop handling
if start_live:
    if 'kite' not in st.session_state:
        st.warning("Initialize Kite connector first.")
    else:
        kc = st.session_state['kite']
        token = kc.find_instrument_token(underlying=underlying, strike=strike, expiry=expiry, option_type=opt_type)
        trad_sym = None
        if token is None:
            st.warning("Could not find instrument_token by filters; try using exact tradingsymbol.")
        # start background thread
        stop_flag = {'stop': False}
        st.session_state['live_stop_flag'] = stop_flag
        t = threading.Thread(target=live_worker, args=(stop_flag, kc, trad_sym, token, poll_interval), daemon=True)
        st.session_state['live_thread'] = t
        t.start()
        st.success("Started live mark-to-market thread (check live table).")

if stop_live:
    if 'live_stop_flag' in st.session_state:
        st.session_state['live_stop_flag']['stop'] = True
        st.success("Stopping live thread (may take up to poll interval).")
    else:
        st.info("No live thread running.")

# show recent live quotes if any
if 'live_quotes' in st.session_state:
    st.subheader("Recent live quotes (cached)")
    recent = st.session_state['live_quotes'][-20:]
    df_recent = pd.DataFrame([{'ts': r['timestamp'], 'last_price': r['result'].get('last_price') if isinstance(r['result'], dict) else None, 'raw': str(r['result'])} for r in recent])
    st.write(df_recent)

# Backtest demo (unchanged)
st.sidebar.markdown("---")
st.sidebar.header("Run example short-straddle (historical CSV)")
entry = st.sidebar.date_input("Entry date", datetime.date(2023,6,1))
expiry_bt = st.sidebar.date_input("Expiry date", datetime.date(2023,6,29))
if st.sidebar.button("Run demo backtest"):
    uploaded = st.file_uploader("Options CSV", type=['csv'])
    if uploaded:
        opts = pd.read_csv(uploaded, parse_dates=['date','expiry'])
        if 'spot' not in st.session_state:
            st.warning("Load spot data first.")
        else:
            spots = st.session_state['spot']
            bt = BacktestEngine(spots_df=spots, options_df=opts)
            pnl, trades = bt.run_short_straddle(entry, expiry_bt)
            st.line_chart(pnl['pnl'])
            st.write(trades)
            # persist to paper trader as demonstration
            pt = PaperTrader()
            for _, r in trades.iterrows():
                pt.place_order("NIFTY", r['exit_date'], r['strike'], 'STRADDLE', 'sell', 1, r['collected_premium'], fees=0.0, notes='backtest')
            st.write(pt.get_trades())
