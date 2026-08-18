## Zerodha Kite setup (optional, for live quotes)

This project supports an optional Zerodha Kite connector for live LTP polling (paper mode only).

Steps to obtain credentials:
1. Create a KiteConnect app in your Zerodha developer dashboard. Note your `api_key` and `api_secret`.
2. Generate a `request_token` by visiting the login URL provided by KiteConnect (interactive). Example:
   - `https://kite.trade/connect/login?v=3&api_key=<API_KEY>`
3. Exchange `request_token` for an `access_token` once you get the request token in the redirect:
   - Use the SDK in a Python REPL:
     ```python
     from kiteconnect import KiteConnect
     kite = KiteConnect(api_key="<API_KEY>")
     data = kite.generate_session("<REQUEST_TOKEN>", api_secret="<API_SECRET>")
     access_token = data["access_token"]
     ```
4. Set credentials as environment variables (recommended):
   - `export KITE_API_KEY=<API_KEY>`
   - `export KITE_ACCESS_TOKEN=<ACCESS_TOKEN>`
   Or paste them into the Streamlit UI when initializing the connector.
5. Note: Access tokens expire. For unattended use you will need to re-authenticate periodically. The app currently uses REST LTP polling. For real-time streaming see KiteTicker (future enhancement).

Run the Streamlit app:
```bash
pip install -r requirements.txt
streamlit run app_streamlit.py