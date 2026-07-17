"""Cryptographic primitives — real, never hand-rolled (SEC-7).

Shared signing and hashing used by the artifact system (content hashing and
artifact signatures) and enterprise security (signed requests, audit-log
integrity). Everything delegates to the ``cryptography`` library and the
standard ``hashlib``/``hmac`` modules; nothing here invents an algorithm.

- Ed25519 keypairs and detached signatures over arbitrary bytes.
- HMAC-SHA256 for shared-secret signed requests (constant-time verify).
- SHA-256 content hashing (hex).
"""

from __future__ import annotations

import hashlib
import hmac

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)


def sha256_hex(data: bytes) -> str:
    """The SHA-256 hex digest of ``data`` — the content address."""
    return hashlib.sha256(data).hexdigest()


# -- Ed25519 --------------------------------------------------------------------

def generate_ed25519_keypair() -> tuple[str, str]:
    """A fresh keypair as ``(private_hex, public_hex)`` (raw 32-byte keys)."""
    private = Ed25519PrivateKey.generate()
    priv = private.private_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PrivateFormat.Raw,
        encryption_algorithm=serialization.NoEncryption())
    pub = private.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw)
    return priv.hex(), pub.hex()


def sign_bytes(private_hex: str, data: bytes) -> str:
    """Detached Ed25519 signature over ``data``, hex-encoded."""
    private = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(private_hex))
    return private.sign(data).hex()


def verify_bytes(public_hex: str, data: bytes, signature_hex: str) -> bool:
    """True iff ``signature_hex`` is a valid Ed25519 signature of ``data``."""
    try:
        public = Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_hex))
        public.verify(bytes.fromhex(signature_hex), data)
    except (InvalidSignature, ValueError):
        return False
    return True


# -- HMAC-SHA256 ----------------------------------------------------------------

def hmac_sign(secret: str, data: bytes) -> str:
    """HMAC-SHA256 of ``data`` under a shared secret, hex-encoded."""
    return hmac.new(secret.encode(), data, hashlib.sha256).hexdigest()


def hmac_verify(secret: str, data: bytes, signature_hex: str) -> bool:
    """Constant-time verification of an HMAC-SHA256 signature."""
    expected = hmac_sign(secret, data)
    return hmac.compare_digest(expected, signature_hex)
