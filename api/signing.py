import base64
import time
from pathlib import Path
from nacl.signing import SigningKey
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.backends import default_backend

def sign_request(private_key_path: str, method: str, path: str, query: str = "", body: str = "") -> tuple[str, str]:
    pem_data = Path(private_key_path).read_bytes()
    private_key_obj = serialization.load_pem_private_key(
        pem_data, password=None, backend=default_backend()
    )
    raw_private = private_key_obj.private_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PrivateFormat.Raw,
        encryption_algorithm=serialization.NoEncryption()
    )
    timestamp = str(int(time.time() * 1000) - 2000)
    message = f"{timestamp}{method.upper()}{path}{query}{body}".encode('utf-8')
    signing_key = SigningKey(raw_private)
    signed = signing_key.sign(message)
    signature = base64.b64encode(signed.signature).decode()
    return timestamp, signature
