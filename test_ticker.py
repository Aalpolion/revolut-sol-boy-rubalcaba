from api.client import RevolutXClient
from config import API_KEY, PRIVATE_KEY_PATH
import json

client = RevolutXClient(API_KEY, PRIVATE_KEY_PATH)
try:
    print("Testing get_ticker...")
    ticker = client.get_ticker("BTC/USDT")
    print(f"Ticker: {json.dumps(ticker, indent=2)}")
except Exception as e:
    print(f"Error: {e}")
