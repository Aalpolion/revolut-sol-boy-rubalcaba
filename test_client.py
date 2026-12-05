import requests
from config import API_KEY, PRIVATE_KEY_PATH
from api.client import RevolutXClient

with open("test_out.txt", "w") as f:
    try:
        client = RevolutXClient(API_KEY, PRIVATE_KEY_PATH, paper_trading=True)
        res = client.get_ticker("BTC/USDT")
        f.write(f"TICKER SUCCESS: {res}\n")
    except Exception as e:
        f.write(f"ERROR: {e}\n")

    try:
        res = client.get_market_instruments()
        f.write(f"INSTRUMENTS SUCCESS: {res}\n")
    except Exception as e:
        f.write(f"INSTRUMENTS ERROR: {e}\n")
