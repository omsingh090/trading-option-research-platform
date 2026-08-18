"""
kite_connector.py
Light wrapper around KiteConnect for fetching instruments and LTPs.
Requires: pip install kiteconnect
Configure API credentials via environment variables:
  KITE_API_KEY
  KITE_ACCESS_TOKEN

Usage:
  kc = KiteConnector()
  kc.load_instruments()  # caches to kite_instruments.csv
  token = kc.find_instrument_token(underlying='NIFTY', strike=18200, expiry='2024-07-25', option_type='CE')
  ltp = kc.get_ltp_by_token(token)
  # OR by tradingsymbol:
  token2 = kc.find_instrument_token(tradingsymbol='NIFTY24JUL18200CE')
"""
import os
import pandas as pd

try:
    from kiteconnect import KiteConnect
except Exception:
    KiteConnect = None  # handle gracefully in code

class KiteConnector:
    def __init__(self, api_key=None, access_token=None, cache_path='kite_instruments.csv'):
        if KiteConnect is None:
            raise ImportError("kiteconnect not installed. Run: pip install kiteconnect")
        self.api_key = api_key or os.environ.get('KITE_API_KEY')
        self.access_token = access_token or os.environ.get('KITE_ACCESS_TOKEN')
        if not self.api_key:
            raise ValueError("KITE_API_KEY not found in env and not passed to KiteConnector")
        if not self.access_token:
            raise ValueError("KITE_ACCESS_TOKEN not found in env and not passed to KiteConnector")
        self.kite = KiteConnect(api_key=self.api_key)
        self.kite.set_access_token(self.access_token)
        self.cache_path = cache_path
        self._instruments_df = None

    def load_instruments(self, exchange='NSE', force_refresh=False):
        """
        Load instruments for exchange from Kite and cache to CSV.
        Returns a DataFrame with columns including 'tradingsymbol','expiry','strike','instrument_token','name','segment'
        """
        if not force_refresh and os.path.exists(self.cache_path):
            try:
                df = pd.read_csv(self.cache_path, parse_dates=['expiry'], low_memory=False)
                self._instruments_df = df
                return df
            except Exception:
                pass
        # fetch from kite
        instruments = self.kite.instruments(exchange)
        df = pd.DataFrame(instruments)
        # normalize expiry column if present
        if 'expiry' in df.columns:
            df['expiry'] = pd.to_datetime(df['expiry'], errors='coerce').dt.date
        df.to_csv(self.cache_path, index=False)
        self._instruments_df = df
        return df

    def find_instrument_token(self, tradingsymbol=None, underlying=None, strike=None, expiry=None, option_type=None):
        """
        Search instruments DataFrame and return instrument_token or None.
        - tradingsymbol: exact match on tradingsymbol (preferred).
        - or filter by underlying (name/tradingsymbol contains), strike (int/float), expiry (date or 'YYYY-MM-DD'), option_type ('CE'/'PE').
        Examples:
            find_instrument_token(tradingsymbol='NIFTY24JUL18200CE')
            find_instrument_token(underlying='NIFTY', strike=18200, expiry='2024-07-25', option_type='CE')
        """
        if self._instruments_df is None:
            self.load_instruments()
        df = self._instruments_df
        if tradingsymbol:
            hit = df[df['tradingsymbol'] == tradingsymbol]
            if not hit.empty:
                return int(hit.iloc[0]['instrument_token'])
            # try uppercase match:
            hit2 = df[df['tradingsymbol'].str.upper() == tradingsymbol.upper()]
            if not hit2.empty:
                return int(hit2.iloc[0]['instrument_token'])
        # filter progressively
        mask = pd.Series([True] * len(df))
        if underlying:
            mask &= df['tradingsymbol'].str.contains(str(underlying), case=False, na=False) | df.get('name', '').astype(str).str.contains(str(underlying), case=False, na=False)
        if strike is not None:
            mask &= pd.to_numeric(df.get('strike', 0), errors='coerce') == float(strike)
        if expiry is not None:
            ex = pd.to_datetime(expiry).date()
            mask &= df.get('expiry').eq(ex)
        if option_type:
            mask &= df['tradingsymbol'].str.endswith(option_type, na=False)
        candidates = df[mask]
        if candidates.empty:
            return None
        return int(candidates.iloc[0]['instrument_token'])

    def get_ltp_by_token(self, instrument_token):
        """
        Returns last_price for given instrument token (int).
        Example returned dict: {'instrument_token': last_price, 'data': {...}}
        """
        if instrument_token is None:
            return None
        try:
            resp = self.kite.ltp([instrument_token])
            for k, v in resp.items():
                if isinstance(v, dict) and 'last_price' in v:
                    return {'instrument_token': int(k) if str(k).isdigit() else k, 'last_price': v['last_price'], 'data': v}
            return resp
        except Exception as e:
            return {'error': str(e)}

    def get_ltp_by_tradingsymbol(self, tradingsymbol, exchange_prefix='NSE'):
        """
        Fetch LTP by tradingsymbol like 'RELIANCE' or 'NIFTY24JUL18200CE'
        """
        if tradingsymbol is None:
            return None
        key = f"{exchange_prefix}:{tradingsymbol}"
        try:
            resp = self.kite.ltp(key)
            if key in resp and 'last_price' in resp[key]:
                return {'tradingsymbol': key, 'last_price': resp[key]['last_price'], 'data': resp[key]}
            for k, v in resp.items():
                if isinstance(v, dict) and 'last_price' in v:
                    return {'tradingsymbol': k, 'last_price': v['last_price'], 'data': v}
            return resp
        except Exception as e:
            return {'error': str(e)}
