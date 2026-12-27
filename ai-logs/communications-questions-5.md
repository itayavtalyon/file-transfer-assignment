# Communications design questions, round 5

Chief Architect. Nothing new here is decided.

## How I read round 4

| Question | Reading |
|---|---|
| Q21 group size | A. The config is a packet count, `GROUP_DATA_PACKETS`, default 4. You wrote: "A, I agree. Let's start with 4 for now." |
| Q28 who learns group size | A, with your note: "but it must be sent early on, seeing as the folder structure is divided". |
| Q29 repair batch | A. One batch lists as many missing counters as fit in one datagram. |
| Q30 small message size | A. Exit non-zero with a clear error if the maximum cannot hold the header, the tag, and 1 byte of payload. |
| Q31 secret variable | A. `TRANSFER_SECRET`. |

## Your packet layout, 10:13

You wrote:

- session ID marks the session of the total transfer. Any other session is rejected while a session is in progress.
- group counter: group index / total number of groups.
- message in the group / total messages in the group.
- data or check.
- the data block: first the manifest, the directory listing, and then the data for each file: file ID, hash, and then the data.

This changes one earlier answer. On Q8 you chose A: one stream counter, and data packets carry a stream offset into the concatenated file bytes. The layout above names a file ID inside the data block instead. I am not treating either one as replaced until you say so.

## Q32. Stream offset or file ID

CONTEXT: Q8 A identifies data by a stream offset. Your layout puts a file ID, a hash, and the data in the data block.

OPTIONS:
A. Keep Q8 A. The data block is a stream offset and bytes. The manifest maps offsets to files.
B. Use your layout. Each data packet names the file ID, and the bytes belong to that file. A file that spans packets also needs a position inside the file, or the packet index must imply it.
C. Something else.

My recommendation: B, if the file ID is what you want in every data packet. Then each packet also needs the offset inside that file, unless a packet never holds bytes from two files and the index inside the group is not enough to place it. Say whether one packet may hold the end of one file and the start of the next.

Your answer: B, hash to ensure file integrity (once), and then use the index of the message for position.int

## Q33. Where the hash sits

CONTEXT: You wrote "file ID, hash, and then the data". A file hash covers the whole file, so it is known only after the file is read. Repeating it in every packet uses space in every datagram.

OPTIONS:
A. The hash is in the manifest only. Data packets carry the file ID, the offset in the file, and the bytes.
B. Every data packet of a file repeats that file's hash.
C. Something else.

My recommendation: A. The manifest is checked as a whole, and each file is checked against the manifest hash after its bytes arrive.

Your answ A, sending the hash just once.er:

## Q34. Group size before the manifest is complete

CONTEXT: On Q28 you chose A, and said the group size must be sent early, because the folder structure is divided into groups. The manifest can itself span several packets. If the group size is only inside the manifest, `target` may not know the grouping until the manifest is rebuilt.

Your layout puts "message in the group / total messages in the group" on each packet. That total is the group size, and it arrives with the first packet of the group.

OPTIONS:
A. Every packet carries the total number of messages in its group. `target` uses that. The manifest also records the configured group size.
B. The group size is only in the manifest, and the manifest is sent as its own first group with a fixed grouping that does not depend on the config.
C. Something else.

My recommendation: A. The first packet already says how many messages belong to its group.

Your answ A, and no need to record it in the manifester:

## Q35. What "total messages in the group" counts

CONTEXT: A group has data packets and one parity packet. The parity is the check.

OPTIONS:
A. The total counts data packets only. The check packet has its own marker, "data or check", and is not one of that total.
B. The total counts data packets plus the check packet.
C. Something else.

My recommendation: B. Then the check packet can be named by an index, and a missing check is visible.

Your answ Ber:

## Q36. Another session while one is in progress

CONTEXT: You said any other session is rejected while a session is in progress. A replay from an earlier run is another session. A restarted `source` could also start a new session while `target` still holds the old one.

OPTIONS:
A. `target` accepts the first authenticated session it completes, and rejects every other session until it exits. A restarted `source` cannot replace it.
B. `target` accepts the first session, and rejects others, unless the idle timeout has ended the old session. After that, a new session may start.
C. Something else.

My recommendation: A for the core. The core transfer is one run, and both sides exit. B matters for continuous service, which you left for later.

Your answ Ber:

## Q37. Header fields in the clear

CONTEXT: Q5 A keeps a small plaintext header, authenticated as associated data, and encrypts the payload. Your layout lists session ID, group index, total groups, message index, total messages, and data or check. The receiver needs these to place packets and to rebuild parity before it looks at file bytes.

OPTIONS:
A. All of those fields are the plaintext header, authenticated as associated data. The data block is encrypted.
B. Only the session ID is in the clear. The group and message counters are encrypted.
C. Something else.

My recommendation: A. It matches Q5 A, and `target` can group packets before decrypting the file bytes.

Your answ Aer:

## Q38. File ID and the manifest

CONTEXT: The manifest is the directory listing. It must include nested folders, empty folders, empty files, and names with spaces and non-ASCII characters. Permissions, owners, and timestamps are not required.

OPTIONS:
A. The manifest lists every path as UTF-8, its type (file or folder), its size, and, for a file, its file ID and SHA-256. File IDs are assigned by `source` in sorted path order, starting at 1. Folders have no file ID.
B. The manifest lists paths, and the file ID is the position in that list.
C. Something else.

My recommendation: A. The ID is explicit, and SHA-256 is in the standard library.

Your answ Aer:
