# Communications design questions, round 2

Chief Architect. Nothing new here is decided. Your round 1 answers are in `ai-logs/communications-questions.md`. Several answers were typed into the middle of a line, so I read the letter that landed there. Correct any reading that is wrong.

## How I read round 1

| Question | Reading |
|---|---|
| Q1 repo location | A. Keep `/Users/itay/Code/file-transfer-assignment`. |
| Q2 faults | A. Loss, reordering, duplication, corruption, eavesdropping, modification, and injection. |
| Q3 shared key | C. Diffie-Hellman, authenticated by a pre-shared secret. Your note: "since we write both the receiver and the sender". Extra text "contricontr" is unread. |
| Q4 cipher | A. ChaCha20-Poly1305. |
| Q5 what is encrypted | A. Encrypt the payload. Keep a small plaintext header and authenticate it as associated data. |
| Q6 burst | B. Fixed groups. Your note: "so the redundancy can be per group as well and not the entire payload we need to send. We also do not know the size." Extra text "kwredunredu" is unread. |
| Q7 redundancy | A, XOR parity, but you asked to see the tradeoff between XOR and Reed-Solomon. Not closed. |
| Q8 packet identity | A. One stream counter. Extra text "effifolwd" is unread. |
| Q9 completion | A. Target repeats completion until ack or its exit timer. |
| Q10 give up | A. Idle timeout only. |
| Q11 bonus | B. Design the core so continuous service can be added later. Do not specify the bonus now. |
| Q12 strict Python | B, plus just. Your note: "We must ensure test coverage, and strict python code. We will start with the tests that ensure the promises on each component are fulfilled." |

## Q7 continued. XOR parity or Reed-Solomon

CONTEXT: You chose A and asked for the tradeoff. A group is a fixed set of data packets, which matches your Q6 B. The receiver knows which packets are missing, because each packet has a counter. A lost datagram is an erasure, not a damaged packet whose position is unknown.

XOR parity:
- One parity packet is the XOR of the data packets in the group. Packets are padded to the same length before the XOR, and the real lengths come from the header or the manifest.
- It rebuilds the group only when exactly one packet of that group is missing and the parity packet arrived.
- If two or more packets of the group are missing, the parity does not help. Those packets wait for a repair request.
- Cost: one extra packet per group, a few lines of XOR, no library.
- Weak when losses come in bursts, or when the loss rate is high enough that two losses in one group are common.

Reed-Solomon:
- The sender adds m parity packets for a group of k data packets.
- If at most m packets of the group are missing, and the missing positions are known, the receiver rebuilds them. Extra parity buys tolerance of more losses.
- Cost: more code, or a library such as `reedsolo`. More CPU. m extra packets per group.
- Stronger when a group can lose several packets before the repair round.

Both still need retransmission. Neither rebuilds a group that lost more packets than its parity can cover. Repair requests still have to survive loss.

OPTIONS:
A. XOR parity, one parity packet per group. Repair requests cover groups that lost more than one packet.
B. Reed-Solomon, with m parity packets per group. You would still need to choose m, or a rule for m.
C. XOR now, and leave Reed-Solomon as a known issue if time runs short.
D. Something else.

My recommendation: A. It matches the RAID-like parity you named, it is small enough for the time limit, and the repair round already covers groups that lose more than one packet. Choose B if you want one group to survive several losses before asking again.

Your answer: C

## Q13. Where the pre-shared secret lives

CONTEXT: You chose Q3 C: Diffie-Hellman authenticated by a pre-shared secret. The graders run `docker compose up` and nothing else before it. They set `SOURCE_DIR`, `OUTPUT_DIR`, `HOST_UID`, and `HOST_GID`, and they pass `TRANSPORTER_MAX_MESSAGE_SIZE`. They do not promise to pass a secret. Because we write both sides, both images can contain the same secret. Anyone who has the repo can read a secret stored there. That secret still stops an attacker who can only use the transporter, and who does not have the repo. It does not stop someone who has the repo.

OPTIONS:
A. Put one fixed secret in the repo, and have compose pass it to `source` and `target`. Say in the README that it is shared because the graders cannot be given a secret out of band.
B. Read the secret from an environment variable. If it is missing, use the fixed secret from the repo.
C. Read the secret from an environment variable only. If it is missing, both sides fail.
D. Something else.

My recommendation: B. A grader who sets the variable gets a secret that is not in the repo. A grader who does not set it still gets a working authenticated exchange.

Your answer: B, but let's mark the one in the repo as a sample secret and not a real one so we don't get flagged. Add to the readme that we know that storing secrets in the repo is a bad idea, but some shortcuts were taken for the assignment.assignmassiideisecrsam

## Q14. Which Diffie-Hellman

CONTEXT: Q3 C needs a key exchange. Python's standard library does not include X25519. The `cryptography` library does, and Q4 already needs a library for ChaCha20-Poly1305.

OPTIONS:
A. X25519 from `cryptography`.
B. Finite-field Diffie-Hellman from the standard library.
C. Something else.

My recommendation: A. It is the usual choice, and the library is already required for the A cipher.

Your answer:

## Q15. How big a group is

CONTEXT: You chose Q6 B, fixed groups, and said we do not know the size of the transfer. `TRANSPORTER_MAX_MESSAGE_SIZE` is known to both sides, but the directory size is not known to the target until the manifest arrives. A group can be a fixed number of packets, or a fixed number of bytes.

OPTIONS:
A. A fixed number of data packets per group, the same for every run. Parity is computed over that group.
B. A number of data packets derived from `TRANSPORTER_MAX_MESSAGE_SIZE`, so a small datagram limit makes smaller groups.
C. One group is the whole transfer, which is the Q6 A you did not choose.
D. Something else. Say the rule.

My recommendation: A, with the count written in the spec after you pick it. The last group may be shorter. B ties group size to the datagram limit, which does not tell us how many packets the director By needs.

Your answer:

## Q16. How the receiver knows a group has ended

CONTEXT: With groups, `target` should rebuild what it can and then ask for what is still missing in that group. If the marker that ends a group is lost, `target` may wait, or may ask too early.

OPTIONS:
A. Each data packet carries its group number and the group's packet count. `target` starts repair when it has waited an idle interval, or when a later group's packet arrives.
B. `source` sends an explicit end-of-group packet, and repeats it.
C. `source` sends the whole group, then waits for the repair request before sending the next group.
D. Something else.

My recommendation: C for the core. It keeps the burst and the repair as separate phases, group by group. A lost repair request is resent by `target` when it hears nothing. A and B can pipeline groups, which is faster and harder to  C , and then an ACK or REPAIR requests are sent repeatedly until target responds with the next group or with the missing packets.resprepeatereperequspecify.

Your answer:

## Q17. The idle timeout, after choosing idle only

CONTEXT: You chose Q10 A, an idle timeout, and not C, which also had a total deadline. The recommendation for C said: idle catches a dead transporter, and a total deadline catches a transfer that keeps receiving duplicates but never finishes. With idle only, a stream of authenticated duplicates resets the timer, and both sides can run until the grader's time limit.

OPTIONS:
A. Keep idle only. Duplicates do not reset the timer. Only a packet that adds new authenticated data, or a new authenticated control message, resets it.
B. Keep idle only, and let any authenticated packet reset it. Accept that duplicates can postpone failure.
C. Reconsider, and use both an idle timeout and a longer total deadline.
D. Something else.

My recommendation: A if you want to stay with idle only. It keeps the failure bounded when the channel only repeats old packets. C is still the safer bound if you want both cases  Acovered by separate timers.

Your answer:

## Q18. What "just" adds

CONTEXT: You answered Q12 as B plus just. `just` is installed at `/opt/homebrew/bin/just`. You also said to start with tests that check the promises of each component, and to keep coverage and strict Python.

OPTIONS:
A. Add a `justfile` with recipes for install, lint, type-check, unit tests, and the real transfer test. Use `uv` and a lockfile.
B. Use `uv` and a lockfile, and do not add `just`.
C. Something else.

My recommendation: A. The recipes give one command for each chec Ak the README must describe.

Your answer:

## Q19. Session and replay

CONTEXT: Q2 A includes injection and replay. A recorded packet from an earlier run must not be accepted as new data. The transporter starts empty, but an attacker on the path can replay.

OPTIONS:
A. The handshake creates a random session id. Packets from another session are dropped. Inside a session, a counter that was already accepted is a duplicate and is ignored.
B. No session id. Rely on counters only.
C. Something else.

My recommendation: A. Counters alone do not separate two runs if A an old packet is replayed.

Your answer:
