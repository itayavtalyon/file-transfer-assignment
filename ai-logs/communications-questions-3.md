# Communications design questions, round 3

Chief Architect. Nothing new here is decided. Your round 2 answers are in `ai-logs/communications-questions-2.md`. Some letters were typed into the middle of a line again. Correct any reading that is wrong.

## How I read round 2

| Question | Reading |
|---|---|
| Q7 redundancy | C. Use XOR parity now, and leave Reed-Solomon as a known issue if time runs short. |
| Q13 secret | B. Read the secret from an environment variable, and fall back to a secret in the repo. Mark the repo secret as a sample, not a real secret. The README says we know storing a secret in the repo is a bad idea, and that this shortcut is for the assignment. |
| Q14 Diffie-Hellman | A. X25519 from `cryptography`. The A is in the recommendation line. |
| Q15 group size | B. A number of data packets derived from `TRANSPORTER_MAX_MESSAGE_SIZE`. The B is in the recommendation line. |
| Q16 group end | C, plus your note: "and then an ACK or REPAIR requests are sent repeatedly until target responds with the next group or with the missing packets." |
| Q17 idle timeout | A. Duplicates do not reset the timer. Only new authenticated data, or a new authenticated control message, resets it. |
| Q18 just | A. A `justfile` with recipes for install, lint, type-check, unit tests, and the real transfer test. Use `uv` and a lockfile. |
| Q19 replay | A. A random session id from the handshake. Packets from another session are dropped. A counter already accepted in this session is ignored. |

You did not correct the round 1 readings, so those stand.

## Q20. Who repeats the ACK or the REPAIR

CONTEXT: On Q16 you chose C and added: "ACK or REPAIR requests are sent repeatedly until target responds with the next group or with the missing packets." `target` is the side that knows whether the group is complete. `source` is the side that sends the next group, or the missing packets. So the repeated ACK or REPAIR comes from `target`, and the response comes from `source`. The sentence says "until target responds".

OPTIONS:
A. `target` repeats the ACK if the group is complete, or the REPAIR if packets are still missing. It repeats until `source` sends the next group, or the missing packets. `source` sends the whole group, then waits.
B. `source` repeats something. Say what, and what stops the repeats.
C. Something else.

My recommendation: A. It matches C, and it survives a lost ACK or a lost REPAIR, because `target` keeps sending it.

Your answer: A

## Q21. The rule that turns the message size into a group size

CONTEXT: You chose Q15 B: the number of data packets in a group is derived from `TRANSPORTER_MAX_MESSAGE_SIZE`. That value limits one datagram. It does not say how many packets a group has. A smaller datagram holds less file data, so the same directory becomes more packets. The derivation still needs a rule.

OPTIONS:
A. Use one fixed packet count for every group, and use `TRANSPORTER_MAX_MESSAGE_SIZE` only to size each packet's payload. This is Q15 A, which you did not choose.
B. Pick a target group size in bytes, and set the packet count to that byte size divided by the payload bytes in one datagram. A smaller datagram then makes a group of more packets, not fewer.
C. Set the packet count to a fixed multiple of the datagram limit, for example the limit divided by a constant. Say the constant.
D. Something else. Say the rule.

My recommendation: B, with the target group size still to be chosen. It keeps the amount of data protected by one parity packet about the same when the datagram limit changes. A fixed packet count makes one parity packet cover less data when datagrams are small.

Your answer: Let's look at the givens - message size and one parity pack. Group size should be a config so it can be adjusted based on the losses. Is there any industry common knowledge for how many read data "items" can be protected by one parity one?protknowlkinduindbaadjconfish

## Q22. How the handshake survives loss

CONTEXT: The first messages are the X25519 public keys, authenticated with the pre-shared secret. Any of those datagrams can be lost. Until the handshake finishes, neither side has the session key.

OPTIONS:
A. `source` repeats its handshake message on a timer until it receives `target`'s authenticated handshake reply. `target` repeats its reply until it receives the first authenticated data packet, or an authenticated handshake confirmation from `source`.
B. Each side sends its handshake message once. A loss then fails the transfer when the idle timeout ends.
C. Something else.

My recommendation: A. One lost handshake datagram should not en Ad the transfer.

Your answer:

## Q23. How the pre-shared secret authenticates the handshake

CONTEXT: An unauthenticated X25519 exchange lets someone in the middle agree to one key with each side. The pre-shared secret has to prove that each public key came from the other side.

OPTIONS:
A. Each handshake message carries the sender's X25519 public key and a MAC, using HMAC-SHA256 keyed by the pre-shared secret, over that public key and the session id. A message with a bad MAC is dropped.
B. Derive the session key from both the X25519 shared secret and the pre-shared secret, and do not MAC the handshake messages. A wrong secret then fails later, when the first encrypted packet fails authentication.
C. Something else.

My recommendation: A. A bad handshake is rejected at once, and the reason can be logged. B also binds the secret into the key, and it can be added as well, but it does not say which mess Aage was forged.

Your answer:

## Q24. The nonce for each packet

CONTEXT: ChaCha20-Poly1305 needs a nonce that is never reused with the same key. The packet already has a counter.

OPTIONS:
A. Derive the nonce from the direction and the packet counter. Do not send the nonce. Each direction uses its own key, derived from the session key, so the two directions cannot reuse a nonce.
B. Send a random nonce in each packet header.
C. Something else.

My recommendation: A. The counter is already authenticated, and a random no Ance can repeat.

Your answer:

## Q25. What a repair request contains

CONTEXT: After a group, `target` asks for the packets it still cannot rebuild. The request itself is a datagram, so it has a size limit, and it can be lost.

OPTIONS:
A. The request names the group and lists the missing packet counters. If the list does not fit in one datagram, `target` sends it as several request packets, and repeats the ones that are still needed.
B. The request names the group and a bitmap of missing packets in that group.
C. The request asks for the whole group again.
D. Something else.

My recommendation: A. It names exactly what is missing. A bitmap is smaller when many packets are missing, and it needs a rule for Like A, but one request at a time, and once some repairs are sent, send the next batchbasometarequ the bit order.

Your answer:

## Q26. The timeout values

CONTEXT: You chose an idle timeout, and duplicates do not reset it. The assignment gives no duration, and each grader run has a time limit we do not know.

OPTIONS:
A. Idle timeout 30 seconds. Repeat interval for handshake, ACK, REPAIR, and completion: 1 second.
B. Idle timeout 10 seconds. Repeat interval 500 milliseconds.
C. Other values. Say them.
D. Read both values from environment variables, with defaults you name.

My recommendation: A. One second is short enough to recover a lost control packet, and 30 seconds is long enough for a slow burst without waiting out a long grader limit. These are guesses, because t Ahe grader limit is unknown.

Your answer:

## Q27. Coverage

CONTEXT: You asked for test coverage, and to start with tests that check the promises of each component. You did not name a coverage number.

OPTIONS:
A. Require a minimum line coverage, and fail the test run below it. Say the number.
B. Measure coverage and print it, with no minimum.
C. No coverage tool. The component tests are the check.
D. Something else.

My recommendation: B. A minimum can push tests toward lines instead of promises. The component tests you as Bked for are the real check.

Your answer:
