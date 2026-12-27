# Communications design questions, round 4

Chief Architect. Nothing new here is decided. Your round 3 answers are in `ai-logs/communications-questions-3.md`.

## How I read round 3

| Question | Reading |
|---|---|
| Q20 who repeats | A. `target` repeats the ACK or the REPAIR until `source` sends the next group, or the missing packets. |
| Q21 group size | Not a letter. You wrote: "Let's look at the givens - message size and one parity pack. Group size should be a config so it can be adjusted based on the losses. Is there any industry common knowledge for how many read data items can be protected by one parity one?" |
| Q22 handshake loss | A. Both sides repeat handshake messages until the other side answers. |
| Q23 handshake auth | A. HMAC-SHA256, keyed by the pre-shared secret, over the public key and the session id. |
| Q24 nonce | A. Derive the nonce from the direction and the counter. One key per direction. |
| Q25 repair request | A, with your change: "one request at a time, and once some repairs are sent, send the next batch". |
| Q26 timeouts | A. Idle timeout 30 seconds. Repeat interval 1 second. |
| Q27 coverage | B. Measure coverage and print it, with no minimum. |

## Q21 continued. One parity packet and the group size

One XOR parity packet can rebuild exactly one missing packet in its group. That is the same limit as RAID 4 and RAID 5: one parity block in a stripe recovers one failed member. There is no industry rule that says how many data items belong with that one parity. RAID 5 arrays commonly use a handful of data disks plus one parity disk, often around 3 to 7 data disks, because each extra data disk saves capacity and raises the chance that a second failure hits the same stripe. That tradeoff is a choice, not a standard.

For this protocol the same tradeoff applies:

- A larger group sends less parity, one extra packet per group, and is more likely to lose two packets in the group. Two losses cannot be rebuilt by XOR, so they wait for a repair request.
- A smaller group sends more parity, and rebuilds more of the isolated losses before asking.

If each packet is lost on its own with probability p, the chance that a group of k data packets plus its parity has two or more losses grows quickly with k. I do not know the transporter's loss rate, because the graders replace its settings.

You said the group size should be a config, so it can be adjusted based on the losses. The graders do not promise to pass a new variable. A config can still have a default in the repo.

OPTIONS:
A. `GROUP_DATA_PACKETS` sets the number of data packets per group. Default 4. Both sides read the same variable. If it is missing, both use 4. The parity packet is extra, so one group is 4 data packets and 1 parity packet.
B. Same config, default 8.
C. Same config, and you name the default.
D. The group size is not a packet count. Say what the config means.

My recommendation: A. Four data packets plus one parity is inside the usual RAID 5 range, and it keeps the parity overhead at one fifth of the group. It is a starting value, and the config lets you change it after seeing losses.

A second point: you chose Q15 B, derive the group from `TRANSPORTER_MAX_MESSAGE_SIZE`. A packet-count config does not use that value. The message size still sets how many file bytes fit in one packet.

OPTIONS:
A. The config is a packet count. `TRANSPORTER_MAX_MESSAGE_SIZE` only sets the payload size of one packet.
B. The config is a byte size for the group. The packet count is that byte size divided by the payload bytes in one datagram, and at least 1.
C. Something else.

My recommendation: A, because you asked for a config of the group and described one parity protecting data items. B keeps the earlier Q15 B.

Your answer: A, I agree. Let's start with 4 for now. wag

## Q28. How both sides learn the group size

CONTEXT: If the group size is a config, `target` must use the same grouping as `source`. The graders might set the variable on one service and not the other, or on neither.

OPTIONS:
A. `source` puts the group size in the manifest. `target` uses the value in the manifest, and ignores its own environment variable.
B. Both sides read the environment variable, and fail if they disagree. They cannot see each other's environment, so a disagreement shows up only as a failed transfer.
C. Something else.

My recommendation: A. The manifest is authenticated, and one side decides the grouping.

Your answ A, but it must be sent early on, seeing as the folder structure is divideddivistruer:

## Q29. How large one repair batch is

CONTEXT: You chose Q25 as A, one request at a time, and after some repairs are sent, the next batch. A request is one datagram, so the batch cannot be larger than the datagram.

OPTIONS:
A. One batch lists as many missing packet counters as fit in one datagram, after the header and the authentication tag. The next batch is the remaining missing counters, in counter order.
B. One batch is a fixed number of missing counters, smaller than the datagram. Say the number.
C. Something else.

My recommendation: A. It sends the largest batch the datagram allows, and the order is fixed.

Y A our answer:

## Q30. When the message size is too small

CONTEXT: Every datagram has a header and a 16-byte authentication tag. If `TRANSPORTER_MAX_MESSAGE_SIZE` is smaller than that overhead, no packet can be sent. The graders choose the maximum.

OPTIONS:
A. If the maximum is too small for the header, the tag, and at least 1 byte of payload, both sides exit non-zero with a clear error before sending.
B. If the maximum is too small, send anyway and let the transporter drop the packets, then fail on the idle timeout.
C. Something else.

My recommendation: A. The failure is immediate and the error names the limit.

Y Aour answer:

## Q31. The name of the secret variable

CONTEXT: You chose Q13 B. The secret comes from an environment variable, or from a sample secret in the repo.

OPTIONS:
A. `TRANSFER_SECRET`.
B. Another name. Say it.
C. Something else.

My recommendation: A.

Y Aour answer:
