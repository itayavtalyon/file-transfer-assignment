# Communications design questions, round 6

Chief Architect. Nothing new here is decided.

## How I read round 5

| Question | Reading |
|---|---|
| Q32 identity | B. Use the file ID. You wrote: "hash to ensure file integrity (once), and then use the index of the message for position." |
| Q33 hash | A. Send the hash just once, in the manifest. |
| Q34 group size early | A. Every packet carries the total number of messages in its group. You added: no need to record it in the manifest. |
| Q35 total messages | B. The total counts data packets plus the check packet. |
| Q36 other session | B. Reject another session while one is in progress. After the idle timeout ends the old session, a new session may start. |
| Q37 header | A. Session ID, group index, total groups, message index, total messages, and data or check are the plaintext header, authenticated as associated data. The data block is encrypted. |
| Q38 manifest | A. UTF-8 path, type, size, and for a file its ID and SHA-256. IDs start at 1, in sorted path order. Folders have no file ID. |

## Q39. How the message index becomes a byte position

CONTEXT: You said to use the index of the message for position. The index in your layout is the message index inside its group. A file can span several groups. Packets can arrive out of order, and some can be missing. If one packet can hold the end of one file and the start of the next, the index alone does not say where the split is.

OPTIONS:
A. One data packet holds bytes of one file only. The position in the file is the number of earlier data packets of that same file, times the payload size. The manifest size says where the file ends. A short packet is allowed only at the end of a file.
B. One data packet may hold bytes of more than one file. Then each packet also carries the file offset, or a list of pieces.
C. The position is a global packet number, computed from the group index and the message index. The manifest records the first global packet number of each file.
D. Something else.

My recommendation: C. The group index and the message index are already in the header, so the global number is known even when earlier packets are missing. A works only if the receiver can count earlier packets of that file, which it cannot do while some are missing, unless every packet of the file is the same size and the file's first packet is known.

Your answer: C

## Q40. How the manifest is marked

CONTEXT: The data block starts with the manifest, then the file data. A manifest packet is not a file.

OPTIONS:
A. Manifest packets use file ID 0. File data uses the IDs from the manifest, starting at 1.
B. A header flag says whether the data block is manifest or file data.
C. Something else.

My recommendation: A. It needs no new header field.

Your answer: A

## Q41. What the parity covers

CONTEXT: The check packet is XOR parity. The header is plaintext and authenticated. The payload is encrypted. Packets in a group can have different lengths, because the last packet of a file can be short.

OPTIONS:
A. XOR the encrypted payloads, after padding each one with zeros to the largest payload in the group. The check packet carries the padded parity. The original lengths come from the manifest sizes, or from a length in each packet.
B. XOR the whole datagram, header included, after padding.
C. Something else.

My recommendation: A. The header of a rebuilt packet can be reconstructed from the group index and the missing message index, so the parity does not need to carry it. The length of a rebuilt payload still has to be known. See Q42.

Your answer: A, padding where needed, but a message can carry data of a few files so they should all be the same lengthlens

## Q42. The length of a rebuilt packet

CONTEXT: If a missing packet was shorter than the padded parity, the receiver must know the real length before it can check the authentication tag.

OPTIONS:
A. Every data packet carries its payload length in the plaintext header.
B. The length is computed from the manifest, because only the last packet of a file is short, and the file size is in the manifest.
C. Something else.

My recommendation: A. It works for manifest packets too, before the manifest is known.

Your ans Every message should be the same size, except for the last message that should be padded.excsshwer:

## Q43. The nonce counter

CONTEXT: Q24 A derives the nonce from the direction and a packet counter. The packet identity is now the group index plus the message index.

OPTIONS:
A. The nonce is the direction, the group index, and the message index. A repair resends the same packet with the same nonce and the same ciphertext.
B. Each retransmission uses a new counter, so the nonce changes.
C. Something else.

My recommendation: A. The same packet keeps the same nonce, and two different packets never share a group index and message index in one direction.

Yo Aur answer:

## Q44. Control messages

CONTEXT: Handshake, ACK, REPAIR, completion, and completion acknowledgement also travel as datagrams. They need a type, and they need authentication.

OPTIONS:
A. The plaintext header has a packet type: handshake, data, check, ACK, REPAIR, completion, completion acknowledgement. Control payloads are encrypted and authenticated with the session key, except the handshake, which is authenticated with the pre-shared secret.
B. Control messages use a separate format.
C. Something else.

My recommendation: A. One header parser handles every datagram.

Yo Aur answer:

## Q45. Unsafe paths

CONTEXT: A manifest path could be absolute, or contain `..`, and could write outside the output directory. The assignment does not mention this. Names with spaces and non-ASCII characters are required.

OPTIONS:
A. `target` rejects an absolute path, a path containing `..`, and a duplicate path. It exits non-zero with a clear error.
B. `target` writes the path as given.
C. Something else.

My recommendation: A. A modified manifest must not write outside the output directory.

Yo Aur answer:

## Q46. Field sizes

CONTEXT: The implementer needs the width of each header field.

OPTIONS:
A. Version 1 byte. Type 1 byte. Session ID 8 bytes. Group index 4 bytes. Total groups 4 bytes. Message index 2 bytes. Total messages in group 2 bytes. Payload length 2 bytes. All integers big-endian.
B. Other widths. Say them.
C. Something else.

My recommendation: A. Two bytes for the message index is enough, because the group size is a small config. Four bytes for the group index covers a large directory.

Yo Aur answer:
