"""Shared crypto primitives: sha256, Ed25519, HMAC."""

from jeevs.security.crypto import (
    generate_ed25519_keypair,
    hmac_sign,
    hmac_verify,
    sha256_hex,
    sign_bytes,
    verify_bytes,
)


def test_sha256_is_stable() -> None:
    assert sha256_hex(b"hello") == sha256_hex(b"hello")
    assert sha256_hex(b"a") != sha256_hex(b"b")
    assert len(sha256_hex(b"x")) == 64


def test_ed25519_sign_verify() -> None:
    priv, pub = generate_ed25519_keypair()
    sig = sign_bytes(priv, b"message")
    assert verify_bytes(pub, b"message", sig) is True
    assert verify_bytes(pub, b"tampered", sig) is False


def test_ed25519_wrong_key() -> None:
    priv, _ = generate_ed25519_keypair()
    _, other_pub = generate_ed25519_keypair()
    sig = sign_bytes(priv, b"m")
    assert verify_bytes(other_pub, b"m", sig) is False


def test_verify_malformed_signature() -> None:
    _, pub = generate_ed25519_keypair()
    assert verify_bytes(pub, b"m", "not-hex") is False


def test_hmac_sign_verify() -> None:
    sig = hmac_sign("secret", b"payload")
    assert hmac_verify("secret", b"payload", sig) is True
    assert hmac_verify("wrong", b"payload", sig) is False
    assert hmac_verify("secret", b"tampered", sig) is False
