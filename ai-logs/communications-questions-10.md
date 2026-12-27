# Communications design questions, round 10

Chief Architect. Nothing new here is decided.

## How I read round 9

| Question | Reading |
|---|---|
| Q63 second hash failure | A. Retry once. If the hash fails again, exit non-zero with a clear error. |
| Q64 partial bytes | Unclear. You wrote: "A, you can suffix files with the .partial extension". A keeps partial slices in memory. A `.partial` suffix is a file on disk. |
| Q65 completion timer | A, and output a warning. `target` exits 0 after the acknowledgement, or after 30 seconds of repeating completion. The warning is for the exit without an acknowledgement. |
| Q66 handshake | A. Public keys, session ID, MAC, then a confirmation from `source`. |
| Q67 repair | A. Group index, and the missing message indexes in that group. |
| Q68 links | C, with a warning. Skip symbolic links and special files. |

## Your code separation, 10:39

You wrote: "Code separation - lib for shared code, and then the unique code for the target and source in their own folder. Don't forget docker for each one."

## Q69. Where partial bytes are kept

CONTEXT: Q64 A keeps partial slices in memory, and writes the final file only when its hash matches. Your note allows a `.partial` suffix, which is a file on disk.

OPTIONS:
A. Keep partial slices in memory. Do not write `.partial` files.
B. Write partial bytes to disk, next to the final path, with the suffix `.partial`. Rename or replace it with the final file when the hash matches. If a source file is itself named with `.partial`, say what happens.
C. Write `.partial` files outside the output directory.
D. Something else.

My recommendation: B. It matches the suffix you named, and a large file does not have to fit in memory. A source name that ends in `.partial` can collide. If that matters, choose C.

Your answer: B

## Q70. Folder names

CONTEXT: You asked for a shared lib, and separate folders for `source` and `target`, plus Docker for each.

OPTIONS:
A. `src/lib/`, `src/source/`, and `src/target/`. `docker/source/Dockerfile` and `docker/target/Dockerfile`. `docker-compose.yml` at the repo root.
B. `lib/`, `source/`, and `target/` at the repo root. A Dockerfile in each of `source/` and `target/`.
C. Something else. Say the paths.

My recommendation: A. The Python packages stay under `src/`, which matches the strict project layout already started.

Your answer: A

## Q71. HKDF labels

CONTEXT: Q56 B derives two keys with HKDF-SHA256, and mixes in the pre-shared secret. The implementer needs the exact HKDF inputs.

OPTIONS:
A. Salt is the 8-byte session ID. Input key material is the X25519 shared secret followed by the pre-shared secret. Info is `source-to-target` for one key and `target-to-source` for the other. Each output is 32 bytes.
B. Another construction. Say it.

My recommendation: A.

Your answer: A

## Q72. Manifest JSON fields

CONTEXT: Q53 A says UTF-8 JSON entries with path, type, size, and for a file its ID and SHA-256 hex.

OPTIONS:
A. The manifest is a JSON object with one key, `entries`, whose value is a list. Each entry has `path`, `type` (`file` or `dir`), and `size`. A file entry also has `id` and `sha256`. A directory entry has size 0 and no `id` or `sha256`. Paths use `/` and are relative.
B. Another shape. Say it.

My recommendation: A.

Your answer: A
