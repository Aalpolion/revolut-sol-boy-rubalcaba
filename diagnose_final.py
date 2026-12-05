from api.client import RevolutXClient
from config import API_KEY, PRIVATE_KEY_PATH
import json

client = RevolutXClient(API_KEY, PRIVATE_KEY_PATH)

endpoints = [
    "/api/1.0/instruments",
    "/api/1.0/pairs",
    "/api/1.0/symbols",
    "/api/1.0/market/instruments"
]

print("--- DIAGNOSING INSTRUMENTS ENDPOINTS ---")
for endpoint in endpoints:
    try:
        print(f"\nTesting: {endpoint}")
        # We bypass internal methods to test paths directly via client._request
        response = client._request("GET", endpoint)
        print(f"SUCCESS [{endpoint}]")
        # Print first few items if it's a list
        if isinstance(response, list):
            print(f"Sample: {json.dumps(response[:2], indent=2)}")
        else:
            print(f"Response: {json.dumps(response, indent=2)}")
    except Exception as e:
        print(f"FAILED [{endpoint}]: {e}")

print("\n--- TESTING SYMBOL FORMATS ON /api/1.0/tickers ---")
formats = ["BTC-USDT", "BTCUSDT", "BTC-USD", "BTC/USDT"]
for fmt in formats:
    try:
        print(f"Testing format: {fmt}")
        params = {"symbols": fmt}
        res = client._request("GET", "/api/1.0/tickers", params=params)
        print(f"RESULT [{fmt}]: {json.dumps(res, indent=2)}")
    except Exception as e:
        print(f"ERROR [{fmt}]: {e}")
