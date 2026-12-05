from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

def generate_keys():
    """Generates an Ed25519 key pair and saves them to files."""
    private_key = ed25519.Ed25519PrivateKey.generate()
    public_key = private_key.public_key()

    # Save private key
    with open("revolut_private_key.pem", "wb") as f:
        f.write(private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption()
        ))
    
    # Save public key
    with open("revolut_public_key.pem", "wb") as f:
        f.write(public_key.public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo
        ))

    print("Keys generated successfully!")
    print("1. 'revolut_private_key.pem' - KEEP THIS SAFE. The bot needs it.")
    print("2. 'revolut_public_key.pem' - Upload the content of this file to Revolut X Dashboard when creating your API Key.")

if __name__ == "__main__":
    generate_keys()
