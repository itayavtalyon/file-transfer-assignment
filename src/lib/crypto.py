from __future__ import annotations

import hashlib
import hmac
import os
import struct
from collections.abc import Mapping
from dataclasses import dataclass

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

SAMPLE_SECRET: str = "sample-transfer-secret-not-for-production"
DIRECTION_SOURCE_TO_TARGET: int = 0
DIRECTION_TARGET_TO_SOURCE: int = 1
TAG_SIZE: int = 16
PUBLIC_KEY_SIZE: int = 32
MAC_SIZE: int = 32
SESSION_ID_SIZE: int = 8
KEY_SIZE: int = 32


class CryptoError(Exception):
    """Raised on cryptographic verification, key exchange, or decryption failure."""


@dataclass(frozen=True)
class SessionKeys:
    source_to_target: bytes
    target_to_source: bytes


def load_secret(env: Mapping[str, str] | None = None) -> bytes:
    source = os.environ if env is None else env
    raw = source.get("TRANSFER_SECRET", "")
    if not raw:
        raw = SAMPLE_SECRET
    return raw.encode("utf-8")


def generate_session_id() -> bytes:
    return os.urandom(SESSION_ID_SIZE)


def generate_keypair() -> tuple[X25519PrivateKey, bytes]:
    private_key = X25519PrivateKey.generate()
    public_bytes = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return private_key, public_bytes


def compute_handshake_mac(secret: bytes, header_and_pubkey: bytes) -> bytes:
    return hmac.new(secret, header_and_pubkey, hashlib.sha256).digest()


def verify_handshake_mac(secret: bytes, header_and_pubkey: bytes, mac: bytes) -> bool:
    if len(mac) != MAC_SIZE:
        return False
    expected = compute_handshake_mac(secret, header_and_pubkey)
    return hmac.compare_digest(expected, mac)


def derive_session_keys(
    private_key: X25519PrivateKey,
    peer_public_key_bytes: bytes,
    session_id: bytes,
    secret: bytes,
) -> SessionKeys:
    if len(peer_public_key_bytes) != PUBLIC_KEY_SIZE:
        raise CryptoError("invalid X25519 public key length")
    if len(session_id) != SESSION_ID_SIZE:
        raise CryptoError("invalid session ID length")
    try:
        peer_public_key = X25519PublicKey.from_public_bytes(peer_public_key_bytes)
        shared_secret = private_key.exchange(peer_public_key)
    except Exception as exc:
        raise CryptoError("unusable X25519 public key") from exc
    if shared_secret == b"\x00" * 32:
        raise CryptoError("low-order X25519 shared secret")

    ikm = shared_secret + secret
    s2t = HKDF(
        algorithm=hashes.SHA256(),
        length=KEY_SIZE,
        salt=session_id,
        info=b"source-to-target",
    ).derive(ikm)
    t2s = HKDF(
        algorithm=hashes.SHA256(),
        length=KEY_SIZE,
        salt=session_id,
        info=b"target-to-source",
    ).derive(ikm)
    return SessionKeys(source_to_target=s2t, target_to_source=t2s)


def build_nonce(direction: int, group_index: int, message_index: int) -> bytes:
    if direction not in (DIRECTION_SOURCE_TO_TARGET, DIRECTION_TARGET_TO_SOURCE):
        raise ValueError("direction must be 0 or 1")
    return struct.pack("!BIH5x", direction, group_index, message_index)


def encrypt_payload(key: bytes, nonce: bytes, plaintext: bytes, aad: bytes) -> bytes:
    cipher = ChaCha20Poly1305(key)
    return cipher.encrypt(nonce, plaintext, aad)


def decrypt_payload(key: bytes, nonce: bytes, ciphertext_and_tag: bytes, aad: bytes) -> bytes:
    cipher = ChaCha20Poly1305(key)
    try:
        return cipher.decrypt(nonce, ciphertext_and_tag, aad)
    except InvalidTag as exc:
        raise CryptoError("AEAD authentication failed") from exc
