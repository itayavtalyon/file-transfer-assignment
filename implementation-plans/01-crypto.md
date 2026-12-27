# Implementation Plan 01: Cryptography (`src/lib/crypto.py`)

## Scope
Implement key exchange, handshake authentication, directional key derivation, nonce construction, and AEAD encryption/decryption using `cryptography`.

## Owned Files
- `src/lib/crypto.py`
- `tests/test_crypto.py`

## Dependencies
- None (standalone; depends only on Python 3.12 stdlib and `cryptography`).

## Public Interface
- `SAMPLE_SECRET: str = "sample-transfer-secret-not-for-production"`
- `DIRECTION_SOURCE_TO_TARGET: int = 0`
- `DIRECTION_TARGET_TO_SOURCE: int = 1`
- `TAG_SIZE: int = 16`
- `PUBLIC_KEY_SIZE: int = 32`
- `MAC_SIZE: int = 32`
- `SESSION_ID_SIZE: int = 8`
- `load_secret(env: Mapping[str, str] | None = None) -> bytes`
- `generate_session_id() -> bytes`
- `generate_keypair() -> tuple[X25519PrivateKey, bytes]`
- `compute_handshake_mac(secret: bytes, header_and_pubkey: bytes) -> bytes`
- `verify_handshake_mac(secret: bytes, header_and_pubkey: bytes, mac: bytes) -> bool`
- `derive_session_keys(private_key: X25519PrivateKey, peer_public_key_bytes: bytes, session_id: bytes, secret: bytes) -> SessionKeys`
  - Raises `CryptoError` if `peer_public_key_bytes` is not a usable X25519 public key (including all-zero/low-order outputs where X25519 exchange fails).
- `@dataclass(frozen=True) class SessionKeys: source_to_target: bytes; target_to_source: bytes`
- `build_nonce(direction: int, group_index: int, message_index: int) -> bytes`
- `encrypt_payload(key: bytes, nonce: bytes, plaintext: bytes, aad: bytes) -> bytes`
- `decrypt_payload(key: bytes, nonce: bytes, ciphertext_and_tag: bytes, aad: bytes) -> bytes` (raises `CryptoError` on authentication failure)

## Decided Requirements
- Pre-shared secret is read from `TRANSFER_SECRET`; missing or empty string falls back to `SAMPLE_SECRET`, UTF-8 encoded.
- Handshake MAC is HMAC-SHA256 keyed by the UTF-8 secret over `version || type || session_id || public_key` (42 bytes), compared in constant time.
- HKDF-SHA256: `salt = session_id` (8 bytes), `ikm = x25519_shared_secret || secret_bytes`, `length = 32`, `info = b"source-to-target"` and `b"target-to-source"`.
- Nonce: 12 bytes big-endian: `direction (1B) || group_index (4B) || message_index (2B) || 0x0000000000 (5B)`.
- AEAD: ChaCha20-Poly1305 with the 24-byte packet header as AAD.

## Must-Pass Tests (`tests/test_crypto.py`)
1. `load_secret` returns UTF-8 bytes of `TRANSFER_SECRET`, and falls back to `SAMPLE_SECRET` when unset or empty.
2. Handshake MAC verifies for valid input and rejects modified byte, wrong secret, or wrong length.
3. X25519 + HKDF produces identical `SessionKeys` on both sides, distinct keys per direction, and distinct keys for different `session_id` or `secret`.
4. Invalid/unusable X25519 public key (wrong length or low-order all-zero key) raises `CryptoError`.
5. `build_nonce` encodes direction, 4-byte group index, 2-byte message index, and 5 zero bytes in big-endian.
6. ChaCha20-Poly1305 round-trips plaintext + AAD, and raises `CryptoError` on tampered ciphertext, tampered tag, tampered AAD, or wrong nonce/key.

## Rework After the Review of 2026-12-27

The first version of this module was written before review decisions R1 through R4 (spec section 11). These parts had to change, and the code now does this:

- No code change. A control nonce is `build_nonce(direction, control_counter, 0)`. The 4-byte `group_index` field carries the counter.
- Add a test: the nonce of control counter `n` differs from the nonce of every data packet of group `n`.
