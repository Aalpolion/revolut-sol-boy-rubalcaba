import requests
import json
import time
import base64
from cryptography.hazmat.primitives import serialization
import nacl.signing
from urllib.parse import urlencode

# Load config/env
from config import API_KEY, PRIVATE_KEY_PATH

class RevolutSigner:
    def __init__(self, private_key_path):
        with open(private_key_path, "rb") as f:
            key = serialization.load_pem_private_key(f.read(), password=None)
            raw_bytes = key.private_bytes(
                encoding=serialization.Encoding.Raw,
                format=serialization.PrivateFormat.Raw,
                encryption_algorithm=serialization.NoEncryption()
            )
            self.private_key = nacl.signing.SigningKey(raw_bytes)

    def sign(self, method, path, query="", body=""):
        timestamp = str(int(time.time() * 1000) - 1000)
        message = f"{timestamp}{method}{path}{query}{body}"
        signed = self.private_key.sign(message.encode("utf-8"))
        return base64.b64encode(signed.signature).decode("utf-8"), timestamp

signer = RevolutSigner(PRIVATE_KEY_PATH)

base_url = "https://revx.revolut.com"

test_endpoints = [
    "/api/1.0/market/instruments",
    "/api/1.0/instruments",
    "/api/1.0/configuration/currencies",
    "/api/1.0/market/tickers",
    "/api/1.0/tickers"
]

print(f"Testing endpoints with API_KEY: {API_KEY[:5]}...")

for path in test_endpoints:
    signature, timestamp = signer.sign("GET", path)
    headers = {
        "X-Revx-API-Key": API_KEY,
        "X-Revx-Signature": signature,
        "X-Revx-Timestamp": timestamp,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    url = base_url + path
    try:
        resp = requests.get(url, headers=headers, timeout=5)
        print(f"[{resp.status_code}] {path} -> {resp.text[:100]}")
    except Exception as e:
        print(f"[ERR] {path} -> {e}")
