from __future__ import annotations

import pytest

from lib.crypto import (
    DIRECTION_SOURCE_TO_TARGET,
    DIRECTION_TARGET_TO_SOURCE,
    SAMPLE_SECRET,
    CryptoError,
    build_nonce,
    compute_handshake_mac,
    decrypt_payload,
    derive_session_keys,
    encrypt_payload,
    generate_keypair,
    generate_session_id,
    load_secret,
    verify_handshake_mac,
)


def test_load_secret_uses_env_and_falls_back_when_missing_or_empty() -> None:
    assert load_secret({}) == SAMPLE_SECRET.encode("utf-8")
    assert load_secret({"TRANSFER_SECRET": ""}) == SAMPLE_SECRET.encode("utf-8")
    assert load_secret({"TRANSFER_SECRET": "s3cr3t-שלום"}) == "s3cr3t-שלום".encode()


def test_handshake_mac_verifies_and_rejects_tampering() -> None:
    secret = b"shared-secret"
    body = b"\x01\x01" + generate_session_id() + b"A" * 32
    mac = compute_handshake_mac(secret, body)
    assert len(mac) == 32
    assert verify_handshake_mac(secret, body, mac) is True
    assert verify_handshake_mac(b"wrong", body, mac) is False
    assert verify_handshake_mac(secret, body[:-1] + b"B", mac) is False
    assert verify_handshake_mac(secret, body, mac[:-1]) is False


def test_x25519_hkdf_derives_matching_directional_keys() -> None:
    s_priv, s_pub = generate_keypair()
    t_priv, t_pub = generate_keypair()
    session_id = generate_session_id()
    secret = b"pre-shared"

    s_keys = derive_session_keys(s_priv, t_pub, session_id, secret)
    t_keys = derive_session_keys(t_priv, s_pub, session_id, secret)

    assert s_keys == t_keys
    assert len(s_keys.source_to_target) == 32
    assert len(s_keys.target_to_source) == 32
    assert s_keys.source_to_target != s_keys.target_to_source

    other_session_keys = derive_session_keys(s_priv, t_pub, generate_session_id(), secret)
    assert other_session_keys != s_keys

    other_secret_keys = derive_session_keys(s_priv, t_pub, session_id, b"other")
    assert other_secret_keys != s_keys


def test_derive_session_keys_rejects_unusable_public_key() -> None:
    priv, _ = generate_keypair()
    session_id = generate_session_id()
    with pytest.raises(CryptoError):
        derive_session_keys(priv, b"short", session_id, b"secret")
    with pytest.raises(CryptoError):
        derive_session_keys(priv, b"\x00" * 32, session_id, b"secret")


def test_build_nonce_layout() -> None:
    nonce = build_nonce(DIRECTION_SOURCE_TO_TARGET, 0x01020304, 0x0506)
    assert nonce == bytes([0, 1, 2, 3, 4, 5, 6, 0, 0, 0, 0, 0])
    nonce_rev = build_nonce(DIRECTION_TARGET_TO_SOURCE, 0, 1)
    assert nonce_rev == bytes([1, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0])


def test_chacha20_poly1305_roundtrip_and_tamper_detection() -> None:
    s_priv, s_pub = generate_keypair()
    t_priv, t_pub = generate_keypair()
    keys = derive_session_keys(s_priv, t_pub, b"12345678", b"sec")
    _ = t_priv, s_pub
    nonce = build_nonce(DIRECTION_SOURCE_TO_TARGET, 1, 1)
    aad = b"H" * 24
    pt = b"hello world"
    ct = encrypt_payload(keys.source_to_target, nonce, pt, aad)
    assert len(ct) == len(pt) + 16
    assert decrypt_payload(keys.source_to_target, nonce, ct, aad) == pt

    # Tampered ciphertext
    bad_ct = bytes([ct[0] ^ 1]) + ct[1:]
    with pytest.raises(CryptoError):
        decrypt_payload(keys.source_to_target, nonce, bad_ct, aad)

    # Tampered AAD
    with pytest.raises(CryptoError):
        decrypt_payload(keys.source_to_target, nonce, ct, b"X" * 24)

    # Wrong direction key
    with pytest.raises(CryptoError):
        decrypt_payload(keys.target_to_source, nonce, ct, aad)
