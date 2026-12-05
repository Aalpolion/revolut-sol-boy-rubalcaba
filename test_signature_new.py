import requests
import json
import time
import base64
from cryptography.hazmat.primitives import serialization
import nacl.signing
from urllib.parse import urlencode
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

    def sign_request(self, method: str, path: str, query_string: str = "", body: str = "") -> str:
        timestamp = str(int(time.time() * 1000) - 1000)
        
        message = f"{timestamp}\n{method.upper()}\n{path}\n{query_string}\n{body}"
        if not query_string and not body:
            message = f"{timestamp}\n{method.upper()}\n{path}\n"
        elif not body:
            message = f"{timestamp}\n{method.upper()}\n{path}\n{query_string}"

        print(f"--- MESSAGE TO SIGN ---\n{message.replace('\n', '\\n')}\n-----------------------")
        signed = self.private_key.sign(message.encode("utf-8"))
        return base64.b64encode(signed.signature).decode("utf-8"), timestamp

signer = RevolutSigner(PRIVATE_KEY_PATH)
base_url = "https://revx.revolut.com"

# Testing the ticker endpoint as in the logs
path = "/api/1.0/market/BTC-USDT/ticker"
method = "GET"

signature, timestamp = signer.sign_request(method, path)

headers = {
    "X-Revx-API-Key": API_KEY,
    "X-Revx-Signature": signature,
    "X-Revx-Timestamp": timestamp,
    "Content-Type": "application/json",
    "Accept": "application/json",
}

print(f"URL: {base_url + path}")
resp = requests.get(base_url + path, headers=headers)
print(f"STATUS: {resp.status_code}")
print(f"BODY: {resp.text}")
