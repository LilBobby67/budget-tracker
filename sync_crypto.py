"""End-to-end encryption for sync. The server only ever sees ciphertext.

The password never leaves the device. Two unrelated values are derived from it: one is used to
sign in, the other unlocks the random key that encrypts the budget. A recovery key, shown once,
unlocks the same key if the password is forgotten.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import zlib
from typing import Tuple

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ITERATIONS = 600_000
_NONCE = 12


class WrongKey(Exception):
    """The data cannot be opened with this password or key, or it was tampered with."""


def derive(email: str, password: str) -> Tuple[str, bytes]:
    """Return (sign-in password for the server, key that never leaves the device)."""
    salt = ("budget-tracker/v1/" + email.strip().lower()).encode("utf-8")
    master = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)
    auth = hmac.new(master, b"sign-in", hashlib.sha256).hexdigest()
    return auth, hmac.new(master, b"unlock", hashlib.sha256).digest()


def new_data_key() -> bytes:
    return AESGCM.generate_key(bit_length=256)


def new_recovery_key() -> str:
    text = base64.b32encode(secrets.token_bytes(20)).decode("ascii")
    return "-".join(text[i:i + 4] for i in range(0, len(text), 4))


def recovery_unlock_key(recovery_key: str) -> bytes:
    cleaned = "".join(c for c in recovery_key.upper() if c.isalnum())
    return hashlib.sha256(b"budget-tracker/v1/recovery/" + cleaned.encode("ascii", "ignore")).digest()


def seal(key: bytes, data: bytes, purpose: str) -> str:
    nonce = os.urandom(_NONCE)
    return base64.b64encode(nonce + AESGCM(key).encrypt(nonce, data, purpose.encode())).decode("ascii")


def unseal(key: bytes, text: str, purpose: str) -> bytes:
    try:
        raw = base64.b64decode(text, validate=True)
        return AESGCM(key).decrypt(raw[:_NONCE], raw[_NONCE:], purpose.encode())
    except (InvalidTag, ValueError) as err:
        raise WrongKey() from err


def seal_budget(key: bytes, data: bytes, user_id: str) -> str:
    return seal(key, zlib.compress(data, 9), "budget/" + user_id)


def unseal_budget(key: bytes, text: str, user_id: str) -> bytes:
    return zlib.decompress(unseal(key, text, "budget/" + user_id))
