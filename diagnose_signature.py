import requests
import json
import time
import base64
from cryptography.hazmat.primitives import serialization
import nacl.signing
from urllib.parse import urlencode
from config import API_KEY, PRIVATE_KEY_PATH

def log(msg):
    with open("diagnose.log", "a") as f:
        f.write(f"{msg}\n")

log("Starting diagnostic...")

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

    def sign_request(self, method: str, path: str, query_string: str = "", body: str = "", format_type="newline"):
        timestamp = str(int(time.time() * 1000) - 1000)
        
        if format_type == "newline":
            message = f"{timestamp}\n{method.upper()}\n{path}\n{query_string}\n{body}"
            if not query_string and not body:
                message = f"{timestamp}\n{method.upper()}\n{path}\n"
            elif not body:
                message = f"{timestamp}\n{method.upper()}\n{path}\n{query_string}"
        else: # no separator
            message = f"{timestamp}{method.upper()}{path}{query_string}{body}"

        signed = self.private_key.sign(message.encode("utf-8"))
        return base64.b64encode(signed.signature).decode("utf-8"), timestamp, message

try:
    signer = RevolutSigner(PRIVATE_KEY_PATH)
    base_url = "https://revx.revolut.com"

    for fmt in ["newline", "none"]:
        path = "/api/1.0/market/instruments"
        method = "GET"
        signature, timestamp, msg = signer.sign_request(method, path, format_type=fmt)
        
        headers = {
            "X-Revx-API-Key": API_KEY,
            "X-Revx-Signature": signature,
            "X-Revx-Timestamp": timestamp,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        
        log(f"Testing format: {fmt}")
        log(f"Message: {msg.replace('\\n', '[NL]')}")
        
        try:
            resp = requests.get(base_url + path, headers=headers, timeout=10)
            log(f"Status: {resp.status_code}")
            log(f"Response: {resp.text[:200]}")
        except Exception as e:
            log(f"Request error: {e}")

except Exception as e:
    log(f"Script error: {e}")

log("Diagnostic finished.")
