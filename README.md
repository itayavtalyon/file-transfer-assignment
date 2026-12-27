# File Transfer over an Unreliable Channel

`source` sends a directory to `target` through the `transporter`, a UDP channel that loses, damages, repeats and reorders messages. The copy is exact, and the data is encrypted and authenticated end to end.

## Run

You need Docker Compose and the transporter image (`docker load -i transporter-1.0.tar`).

```bash
HOST_UID=$(id -u) HOST_GID=$(id -g) \
SOURCE_DIR=/path/to/source OUTPUT_DIR=/path/to/output \
docker compose up --build
```

Optional settings:

| Variable | Default | Meaning |
|---|---|---|
| `TRANSPORTER_MAX_MESSAGE_SIZE` | `1200` | Largest message in bytes, at least 74 |
| `TRANSFER_SECRET` | a public sample value | Secret shared by both sides |
| `GROUP_DATA_PACKETS` | `4` | Data packets per recovery packet |
| `TRANSPORTER_SEED` | `1` | Makes a run reproducible |

## Test

You need Python 3.12, `uv` and `just`.

```bash
just install
just lint
just typecheck
just test        # 55 tests, no Docker needed
just test-real   # real transfers through the transporter
```

## How it works

1. **Handshake.** The two sides agree on fresh encryption keys and prove that they know the shared secret.
2. **Manifest.** `source` lists every file and folder with its size and SHA-256.
3. **Transfer.** The manifest and all file contents travel as one stream of encrypted packets, in groups of four plus one recovery packet.
4. **Recovery.** `target` rebuilds one lost packet per group by itself, and asks for the rest.
5. **Completion.** `target` checks every file hash and confirms. Only then does `source` exit 0.

The full protocol is in [specs/communications.md](specs/communications.md).

## Design decisions

- **Standard cryptography.** X25519 for fresh keys, HMAC-SHA256 to authenticate the handshake, and ChaCha20-Poly1305 to encrypt every packet. A damaged or forged packet fails its check and is dropped.
- **Many groups in flight.** `source` does not wait for each group. It keeps up to 2048 packets (at most 2.5 MB) on the way. This was the largest speed gain: 42 MB went from 33.5 s with 256 packets to 8.4 s with 2048.
- **One recovery packet per group.** About 10% of messages are lost or damaged, so most groups can be repaired without asking for a resend. It is a simple XOR of the group's packets.
- **Short timers.** We measured delays of up to 68 ms and more than 40% of messages out of order. `target` asks for missing packets after 0.1 s, and `source` resends a silent group after 0.2 s.
- **Low memory.** Files are read and written as a stream, so memory does not grow with file size. Each side used about 20 MB during a 105 MB transfer.
- **Safe writes.** `target` writes to a temporary file and renames it only when its hash matches.
- **Clear end.** Both sides stop with an error after 30 seconds without progress. A wrong file hash fails at once, because a resend would carry the same bytes.
- **Sample secret.** `docker compose up` must work without setup, so there is a default secret in this repository. Anyone who knows it can impersonate either side. Set `TRANSFER_SECRET` for real use.

## Results

Measured through the real transporter with its default behavior, in Docker Desktop on an Apple silicon Mac. Times include container start. `verify.py` passed every run.

| Data | Message size | Time |
|---|---:|---:|
| Kit sample: 214 files, 3.4 MB | 1200 | 3.8 s |
| One file, 42 MB | 1200 | 8.2 s |
| One file, 105 MB | 1200 | 17.8 s |
| One file, 42 MB | 65507 | 5.3 s |
| One file, 2 MB | 300 | 4.4 s |
| 20,000 empty files and one 3 MB file | 1200 | 38 s |

When the transporter is killed during a transfer, both sides print `error: idle timeout` and exit 1.

## Known issues

**Limits**

- There is no resume. An outage of more than 30 seconds ends the transfer, and files that were already verified stay in the output.
- The window and timers are fixed, so a much slower channel would get needless resends.
- The whole manifest is held in memory, a few hundred bytes per file.
- A file that changes during the transfer makes the run fail.
- Symbolic links and special files are skipped with a warning.
- If the output disk ignores case, `A` and `a` overwrite each other without an error.
- When one side fails, only that side prints the reason. The other prints `error: idle timeout`.
- If a UDP port is already in use, the program ends in a Python traceback.

**Security**

- An observer can see the size and timing of a transfer, but not names or contents.
- An attacker on the channel can block a transfer, but cannot read or change the data.

**Not tested**

- Native Linux, transfers of several GB, a full output disk, and other transporter settings.

**With more time**

- The two bonuses: continuous service and multiple transporters.
- Reed-Solomon recovery, which can rebuild more than one lost packet per group.
- Window and timers that adapt to the channel, and resume after a failure.
