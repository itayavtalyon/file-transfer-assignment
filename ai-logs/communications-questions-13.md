# Communications design questions, round 13

Chief Architect. Nothing new here is decided.

## How I read round 12

| Question | Reading |
|---|---|
| Q76 | A. If any source path ends in `.partial.partial`, `source` exits non-zero with a clear error. |
| Q77 | A. The packet type numbers listed in round 12. Version 1. |
| Q78 | A. Parity XORs the ciphertext and the tag together. |
| Q79 | A. The handshake layout listed in round 12. |

Two encoding details are still open. After these, I expect to write the communications spec from your answers.

## Q80. Bytes of the pre-shared secret

CONTEXT: `TRANSFER_SECRET`, or the sample secret, is text. HMAC and HKDF need bytes.

OPTIONS:
A. Encode the secret as UTF-8 bytes.
B. Treat the secret as hex and decode it.
C. Something else.

My recommendation: A.

Your answer: A

## Q81. The payload length field

CONTEXT: Q46 A includes a 2-byte payload length. Data and check datagrams are a fixed size. Control datagrams may be shorter.

OPTIONS:
A. The field is the number of bytes after the header, including the 16-byte tag. For data and check, that number is `TRANSPORTER_MAX_MESSAGE_SIZE` minus the 24-byte header.
B. The field is the plaintext slice length, before encryption.
C. Something else.

My recommendation: A. The receiver can read it before decrypting, and it matches the bytes on the wire.

Your answer: A
