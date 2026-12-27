# Communications design questions

These questions are for the protocol between `source` and `target`. Nothing here is decided. Write your choice under each question, for example `Q1 B`.

The assignment says the transporter is unreliable and insecure, carries UDP datagrams in both directions, and drops any datagram larger than `TRANSPORTER_MAX_MESSAGE_SIZE`. It does not say whether datagrams can be reordered, duplicated, corrupted, or injected. `source` and `target` may talk only through the transporter, and they start with no shared secret described in the kit.

Your starting idea, from this conversation: encrypt the communication; send metadata with hashes and counters; add redundancy, either RAID-like parity or pieces of the previous and next packets; send a burst of everything plus redundancy; let the receiver rebuild what it can and then ask for what is still missing.

## Q1. Where this repository lives

CONTEXT: You asked for a new directory and a new repo. I created `/Users/itay/Code/file-transfer-assignment` and initialized git. I have not committed.

OPTIONS:
A. Keep it at `/Users/itay/Code/file-transfer-assignment`.
B. Move it somewhere else (say where).

My recommendation: A, unless you want the submission folder next to the kit.

Your answer: A

## Q2. Which faults the protocol must survive

CONTEXT: "Unreliable" can mean loss only, or also reordering and duplication. "Insecure" can mean eavesdropping only, or also modification and injection. A hash detects corruption. Encryption alone does not stop an attacker from changing ciphertext unless the cipher authenticates it. Retransmission must be safe if the same packet arrives twice.

OPTIONS:
A. Defend against loss, reordering, duplication, corruption, eavesdropping, modification, and injection.
B. Defend against loss, reordering, and duplication, and encrypt for eavesdropping, but do not treat modification or injection as required.
C. Defend against loss only, plus encryption.

My recommendation: A. The interview is about design decisions, and an insecure channel is the case where authentication matters. Handling duplicates and reordering costs little once packets have counters.

Why: a design that assumes loss only can accept a corrupted or forged packet as data.
Future impact: A forces an authenticated cipher, a replay rule, and idempotent writes.

Your answer: A

## Q3. How the two sides get a shared key

CONTEXT: They can exchange data only through the transporter. The kit gives no shared secret. An unauthenticated key exchange lets someone in the middle agree to one key with `source` and another with `target`.

OPTIONS:
A. Put one pre-shared key in both images, read from an environment variable that compose sets for `source` and `target`. If the variable is missing, use a fixed key written in the repo, and say so in the README.
B. Do an ephemeral Diffie-Hellman exchange over the transporter, and accept that it is not authenticated unless a secret is also shared.
C. Do Diffie-Hellman, and authenticate it with a pre-shared secret from an environment variable.
D. Use a pre-shared key only, with no fallback key in the repo. If the key is missing, both sides fail.

My recommendation: C if the graders can pass a secret, otherwise A. C gives forward secrecy and still authenticates the exchange. A is simpler and fits a 3-hour limit, but a key in the repo is not a secret from anyone who has the repo.

Why: encryption without an authenticated key setup does not protect the data from an active attacker.
Future impact: the handshake becomes the first protocol messages, and those messages must survive loss too.

Your answer: C, since we write both the receiver and the sendercontricontr

## Q4. Which cipher

CONTEXT: The payload should be confidential and authenticated. Python can use the standard library only for hashes, but authenticated encryption needs a library such as `cryptography`.

OPTIONS:
A. ChaCha20-Poly1305, with a fresh nonce per packet.
B. AES-256-GCM, with a fresh nonce per packet.
C. Encrypt with AES-CTR or ChaCha20, and add a separate HMAC.

My recommendation: A. It is authenticated encryption, and it does not depend on AES hardware.

Why: one misuse of a nonce breaks GCM badly, and a separate HMAC is easier to get wrong than an AEAD.
Future impact: the packet header must carry the nonce, or both sides must derive the nonce from the counter.

Y Aour answer:

## Q5. What is encrypted

CONTEXT: The receiver needs counters and packet type to place data and to ask for missing packets. If those fields are encrypted, they still have to be authenticated. If they are plaintext, an observer sees the transfer shape.

OPTIONS:
A. Encrypt and authenticate the payload. Keep a small plaintext header (version, type, session, counter), and include that header as authenticated data.
B. Encrypt the whole packet, including counters, and put only a session id in the clear.
C. Encrypt file bytes only. Leave metadata, hashes, and retransmission requests in the clear.

My recommendation: A. The receiver can read the counter before decrypting, and the header cannot be changed without failing authentication.

Why: C leaves names and structure visible, and it lets an attacker edit requests.
Future impact: the header layout becomes part of the spec.

Y Aour answer:

## Q6. How a burst works

CONTEXT: You want the sender to send everything plus redundancy, then let the receiver rebuild and ask for what it still needs.

OPTIONS:
A. `source` sends the manifest and all data packets, plus redundancy packets, as one burst. `target` then sends one request listing the packets it still cannot rebuild. Repeat until `target` has everything, or until the failure limit.
B. Split the transfer into fixed groups. Send one group plus its redundancy, repair that group, then send the next group.
C. Send everything once, and let `target` request missing packets continuously while `source` is still sending.

My recommendation: A for the core assignment. It matches the burst idea. B is better if a burst is huge and memory is tight, and it can be a later refinement.

Why: C mixes the two phases you wanted to separate.
Future impact: A needs a rule for a lost request, and a rule for the end of a burst.

Y B, so the redundancy can be per group as well and not the entire payload we need to send. We also do not know the size. kwredunreduour answer:

## Q7. What redundancy to send

CONTEXT: You mentioned RAID-like parity, and also sending part of the previous and next packets.

OPTIONS:
A. XOR parity over fixed groups of packets. One parity packet repairs one missing packet in its group.
B. Reed-Solomon parity, so a group can lose more than one packet and still be rebuilt.
C. Each packet also carries a copy of the tail of the previous packet and the head of the next packet.
D. A and C together.
E. No redundancy in the first burst. Rely only on retransmission.

My recommendation: A. It repairs isolated losses cheaply. Retransmission covers the cases where a whole group is lost. B is stronger but more code for a 3-hour task. C helps only if packets are partly damaged, and authenticated encryption already rejects a damaged packet as a whole.

Why: a UDP datagram is delivered whole or not at all, unless the transporter corrupts bytes. Partial copies do not recover a dropped datagram unless the neighbor datagram arrived.
Future impact: the group size and the parity count become spec co A, but I would like to see trade off between XOR and Reed-Solomon. betwnstants.

Your answer:

## Q8. What a packet identifies

CONTEXT: The directory has nested folders, empty folders, empty files, and names with spaces and non-ASCII characters. A file can be larger than one datagram.

OPTIONS:
A. Number every packet in one stream. The manifest lists paths, types, sizes, and file hashes. Data packets carry a stream offset into the concatenated file bytes.
B. Give each file its own packet numbers. Folders are manifest entries only.
C. Send each file as its own transfer, one after another, each with its own burst and repair.

My recommendation: A. One counter space makes gaps easy to name in a repair request. Paths travel as UTF-8 bytes in the manifest.

Why: B and C multiply the completion rules.
Future impact: the manifest itself must be packetized and repaire A. effifolwd like data.

Your answer:

## Q9. How `source` knows the target has everything

CONTEXT: `source` exits 0 only after it knows the target has everything. Both containers then exit on their own. Acknowledgements can be lost.

OPTIONS:
A. `target` sends a completion message that includes the manifest hash, and repeats it until it sees a completion acknowledgement or its own exit timer ends. `source` exits 0 after it receives that completion message and has sent the acknowledgement.
B. `target` sends completion once. `source` treats silence after the last repair as success.
C. `target` writes a marker file. Not allowed, because the two sides may communicate only through the transporter.

My recommendation: A. A lost completion message is retried, and a lost acknowledgement does not make `source` claim success early.

Why: B can exit 0 when the completion message was lost, or hang.
Future impact: exit timing and the retry limi At must be specified.

Your answer:

## Q10. When both sides give up

CONTEXT: If the transfer cannot complete, both containers must stop within a bounded time, exit non-zero, and print a clear error. The assignment gives no timeout value.

OPTIONS:
A. Each side has an idle timeout, reset whenever it receives an authenticated packet. After that timeout with no progress, it exits non-zero.
B. Each side has a total deadline from start.
C. Both an idle timeout and a longer total deadline.

My recommendation: C. Idle catches a dead transporter. The total deadline catches a transfer that keeps receiving duplicates but never finishes.

Why: one timer leaves one of those cases unbounded.
Future impact: the two durations are spec constants, and they must fit the graders' time limit, w Ahich we do not know.

Your answer:

## Q11. Bonus scope

CONTEXT: Bonuses count only if the core works. Continuous service mirrors later adds, changes, and removals. Multiple transporters use `TRANSPORTER_INSTANCES=N`.

OPTIONS:
A. Design the core only. Leave both bonuses out, and list them as not done.
B. Design the core so continuous service can be added later, but do not specify the bonus now.
C. Include continuous service in this spec.
D. Include multiple transporters in this spec.

My recommendation: B. The core protocol should not paint us into a corner, but the 3-hour limit says correctness first.

Why: continuous sync adds deletion, change detection, and a long-running lifetime, which change the completion rule.
Future impact: if you pick C or D, the grill gets lon Bger before any code.

Your answer:

## Q12. Strict Python

CONTEXT: You asked for a strict Python project. I set Python 3.12 or newer, Ruff, and mypy strict. No code yet.

OPTIONS:
A. Keep that: typed package under `src/`, pytest, Ruff, mypy strict.
B. Also require a lockfile and `uv`.
C. Something else (say what "strict" should include).

My recommendation: B. `uv` is already installed on your Mac, and a lockfile makes the Dock B + just. We must ensure test coverage, and strict python code. We will start with the tests that ensure the promises on each component are fulfilled.cover build repeatable.

Your answer:
