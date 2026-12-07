"""One-time setup of the update signing key. Needs: pip install -r requirements-dev.txt

    python tools/make_update_key.py C:\\somewhere\\safe\\update_key.pem

Then (1) paste the printed value into PUBLIC_KEY in updater.py, (2) store the whole .pem file as the
GitHub Actions secret UPDATE_SIGNING_KEY, (3) keep an offline backup. Never commit the .pem.
"""
import os
import sys

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def main(path: str) -> None:
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if os.path.abspath(path).startswith(repo + os.sep):
        sys.exit("Choose a location outside the repository.")
    key = Ed25519PrivateKey.generate()
    pem = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    with open(path, "xb") as f:  # never overwrite an existing key
        f.write(pem)
    public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    print(f'Private key: {path}\nPUBLIC_KEY = "{public.hex()}"')


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
