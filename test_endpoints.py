import os
from config import API_KEY, PRIVATE_KEY_PATH
from api.client import RevolutXClient

client = RevolutXClient(API_KEY, PRIVATE_KEY_PATH, paper_trading=True)

test_paths = [
    "/api/1.0/market/instruments",
    "/api/1.0/accounts",
    "/api/1.0/market/BTC-USDT/ticker",
    "/api/1.0/market/BTC-USDT/candles",
    "/api/1.0/orders/active"
]

with open("test_endpoints.log", "w") as f:
    for p in test_paths:
        try:
            res = client._request('GET', p)
            f.write(f"SUCCESS {p}\n")
        except Exception as e:
            f.write(f"FAIL {p}: {e}\n")
