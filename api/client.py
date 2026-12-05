import requests
import json
from .signing import sign_request


class RevolutXClient:
    """
    REST client for the Revolut X exchange API.

    Authentication: Ed25519 signature per request.
    Headers required by the API:
      X-Revx-Api-Key   – your API key from the dashboard
      X-Revx-Timestamp – Unix timestamp in milliseconds (str)
      X-Revx-Signature – base64(Ed25519(timestamp + METHOD + path + body))
    """

    # Correct Revolut X API base URL
    BASE_URL = "https://revx.revolut.com"

    def __init__(self, api_key: str, private_key_path: str, paper_trading: bool = False):
        self.api_key          = api_key
        self.private_key_path = private_key_path
        self.paper_mode       = paper_trading
        self.session          = requests.Session()

    # ─────────────────────────────────────────────────────────────────────────
    # Helpers
    # ─────────────────────────────────────────────────────────────────────────

    @staticmethod
    def _to_api_symbol(symbol: str) -> str:
        """
        Convert display symbol 'BTC/USD' to API format 'BTC-USD'.
        """
        return symbol.replace("/", "-")

    # ─────────────────────────────────────────────────────────────────────────
    # Internal request dispatcher
    # ─────────────────────────────────────────────────────────────────────────

    def _request(self, method: str, path: str, params: dict = None, data: dict = None) -> dict:
        """
        Internal request dispatcher.
        'path' must start with /api/1.0 (e.g., /api/1.0/market/instruments)
        """
        from urllib.parse import urlencode

        # 1. Prepare query string
        query_str = urlencode(params) if params else ""
        
        # 2. Build the actual URL (with '?' if there are params)
        url_path = f"{path}?{query_str}" if query_str else path
        url = self.BASE_URL + url_path

        # 3. Build body string (minified json without spaces after separators)
        body_str = json.dumps(data, separators=(",", ":")) if data else ""

        # 4. Sign the message: timestamp + METHOD + path + query + body (no separators)
        timestamp, signature = sign_request(
            self.private_key_path, method.upper(), path, query=query_str, body=body_str
        )

        headers = {
            "X-Revx-API-Key":   self.api_key,
            "X-Revx-Signature": signature,
            "X-Revx-Timestamp": timestamp,
            "Content-Type":     "application/json",
            "Accept":           "application/json",
        }

        response = self.session.request(
            method,
            url,
            data=body_str if data else None,
            headers=headers,
            timeout=10,
        )

        if not response.ok:
            # Ahora forzamos que se muestre siempre el error textual si falla, sin colapsar por JSON
            raise Exception(f"API Error {response.status_code} [{method} {path}]: {response.text}")

        try:
            return response.json()
        except Exception as e:
            raise Exception(f"Failed to parse JSON response: {response.text} | Error: {e}")

    # ─────────────────────────────────────────────────────────────────────────
    # Public & Market Data Endpoints
    # ─────────────────────────────────────────────────────────────────────────

    def get_ticker(self, symbol: str) -> dict | None:
        """
        Get latest ticker price for a symbol.
        Always calls GET /api/1.0/tickers with NO query params (API rejects ?symbols= with "No such pair"),
        then filters the response in Python to find the requested symbol.
        """
        all_tickers = self._request("GET", "/api/1.0/tickers")
        # all_tickers is a list or dict (e.g. {"data": [...]})
        tickers_list = all_tickers.get("data", all_tickers) if isinstance(all_tickers, dict) else all_tickers
        if not isinstance(tickers_list, list):
            return None
        for ticker in tickers_list:
            if ticker.get("symbol") == symbol or ticker.get("pair") == symbol:
                return ticker
        return None

    def get_candles(self, symbol: str, timeframe: str = "300", limit: int = 50) -> list:
        """
        Get historical candles for a symbol.
        Revolut X uses path symbol with hyphen (e.g. BTC-USD), interval in minutes, since/until.
        Tries: /api/1.0/candles with params, then /api/1.0/market/candles/{symbol} with interval.
        """
        # Map granularity seconds to minutes (e.g. 300 -> 5)
        interval_min = int(int(timeframe) / 60) if str(timeframe).isdigit() else 5
        interval_min = max(1, min(interval_min, 10080))
        symbol_path = symbol.replace("/", "-")  # BTC/USD -> BTC-USD for path
        import time
        until_ms = int(time.time() * 1000)
        since_ms = until_ms - (limit * interval_min * 60 * 1000)
        params_list = [
            {"symbol": symbol, "granularity": str(timeframe), "limit": str(limit)},
            {"interval": str(interval_min), "since": str(since_ms), "until": str(until_ms)},
        ]
        endpoints_to_try = [
            ("/api/1.0/candles", params_list[0]),
            (f"/api/1.0/market/candles/{symbol_path}", params_list[1]),
            (f"/api/1.0/market/candles/{symbol}", params_list[1]),
            (f"/api/1.0/market/{symbol_path}/candles", params_list[1]),
        ]
        last_error = None
        for endpoint, req_params in endpoints_to_try:
            try:
                resp = self._request("GET", endpoint, params=req_params)
                data = resp.get("data") if isinstance(resp, dict) else resp
                if isinstance(data, list):
                    return self._normalize_candles(data)
                if isinstance(resp, list):
                    return self._normalize_candles(resp)
                return []
            except Exception as e:
                last_error = e
                continue
        raise last_error or Exception("get_candles: all endpoints failed")

    def _normalize_candles(self, raw: list) -> list:
        """Convert API candle format to [start, open, high, low, close, volume] for engine."""
        out = []
        for c in raw:
            if isinstance(c, dict):
                out.append([
                    c.get("start", 0),
                    float(c.get("open", 0)),
                    float(c.get("high", 0)),
                    float(c.get("low", 0)),
                    float(c.get("close", 0)),
                    float(c.get("volume", 0)),
                ])
            elif isinstance(c, (list, tuple)) and len(c) >= 5:
                out.append(list(c))
            else:
                continue
        return out

    def get_order_book(self, symbol: str) -> dict:
        """
        Get order book snapshot.
        Endpoint: GET /api/1.0/market/order-book/BTC/USD
        """
        endpoint = f"/api/1.0/market/order-book/{symbol}"
        return self._request("GET", endpoint)

    def get_market_instruments(self) -> list:
        """
        Load market metadata from /api/1.0/currency-pairs.
        """
        resp = self._request("GET", "/api/1.0/currency-pairs")
        data = resp.get("data") if isinstance(resp, dict) else resp
        if isinstance(data, list):
            return data
        if isinstance(resp, list):
            return resp
        return []

    # ─────────────────────────────────────────────────────────────────────────
    # Authenticated Endpoints
    # ─────────────────────────────────────────────────────────────────────────

    def get_balances(self) -> list:
        """
        Get account balances.
        Endpoint: GET /api/1.0/balances
        """
        endpoint = "/api/1.0/balances"
        return self._request("GET", endpoint)

    def place_order(
        self,
        symbol: str,
        side: str,
        quantity: float,
        order_type: str = "MARKET",
        price: float = None,
        client_order_id: str = None,
    ) -> dict:
        endpoint = "/api/1.0/orders"
        api_symbol = self._to_api_symbol(symbol)
        payload: dict = {
            # API expects instrument like BTC-USD, while display can remain BTC/USD.
            "instrument": api_symbol,
            "side":       side.upper(),
            "type":       order_type.upper(),
            "quantity":   str(quantity),
        }
        if order_type.upper() == "LIMIT" and price is not None:
            payload["price"] = str(price)
        if client_order_id:
            payload["client_order_id"] = client_order_id

        return self._request("POST", endpoint, data=payload)

    def get_active_orders(self) -> list:
        endpoint = "/api/1.0/orders/active"
        return self._request("GET", endpoint)

    def get_order(self, order_id: str) -> dict:
        endpoint = f"/api/1.0/orders/{order_id}"
        return self._request("GET", endpoint)
