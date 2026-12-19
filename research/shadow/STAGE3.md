# Stage 3 — independent offline evidence ledger

Read [SHADOW.md](../../SHADOW.md), the [Stage 1 contract](README.md) and
[Stage 2 replay guide](STAGE2.md). This research module never participates in a
running controller. It preserves evidence, not commands for execution. Only
synthetic fixtures; no real patient data, clinical conclusions or automatic
experiments.

## Capturing and classifying an attempt

`ledger.capture(snapshot_raw, snapshot_anchor, request_raw, worker_path,
worker_anchor, reference_raw=None, reference_anchor=None, timeout_s=3.0)`
calls Stage 2 itself. The caller separately supplies an **assertion fixture**,
not an engine verdict or a controller trace. Its exact canonical JSON schema
has these fields:

- `schema`: `ai-iv.shadow.reference.v1`
- `source`: exactly `kind` = `SYNTHETIC_REFERENCE_ASSERTION`, lowercase
  40-hex producer commit and bounded ASCII `run_id`
- `snapshot_sha256`, `request_sha256`: exact identities of the Stage 1
  snapshot and matched comparison request
- `truth`: SATISFIED, VIOLATED or UNKNOWN for the exact all-admissible-models
  candidate hidden equilibrium enclosure proposition

The independent reference anchor is mandatory for eligibility. Its digest
checks integrity against the supplied anchor, not authenticity or proof of
an actual baseline computation. The same applies to source metadata. This
route does **not** establish comparability with the volume controller.

The immutable `Event` contains all retained evidence and separate axes:
Stage 1 eligibility + cause, Stage 2 evaluation + failure or engine evidence,
reference validation/context + truth, and final classification. For known
matched propositions GREEN means SATISFIED and either kind of RED means
VIOLATED. The outcome table is:

| Shadow result | Reference SATISFIED | Reference VIOLATED | Reference UNKNOWN |
| --- | --- | --- | --- |
| GREEN | AGREEMENT | DISAGREEMENT | INCONCLUSIVE |
| RED | DISAGREEMENT | AGREEMENT | INCONCLUSIVE |
| UNKNOWN | INCONCLUSIVE | INCONCLUSIVE | INCONCLUSIVE |

Missing, invalid, unanchored or mismatched reference assertions remain
INCONCLUSIVE; a Stage 1 NOT_COMPARABLE remains NOT_COMPARABLE, an ineligible
UNKNOWN remains INCONCLUSIVE and a worker failure is REPLAY_FAILED. These
conditions take precedence over the reference. No fabricated gate or witness.
Truth is about the proposition, not an equivalence of controller commands.
Reference assertions are test declarations; observed agreement/disagreement
counts are qualification fixtures, **not** measured controller performance.

If validated, the snapshot is retained as its canonical structured record
(complete original command stays literal text) with digest, matched request
and valid anchored reference assertion. Other inputs are retained only as
bounded identity metadata: type category, byte length if bytes, observed
digest for bounded bytes and supplied digest if valid. No oversized hashing,
unvalidated raw payloads or executable paths are stored. Invalid bytes cannot
be replayed verbatim from the ledger. Detached views are parsed anew; capture
does not mutate the original snapshot, request or reference. The existing
Stage 2 reply validator checks retained engine evidence consistency on reopen,
without rerunning the engine.

## Anchored ledger

The caller must maintain the latest trusted `Head(count, tail_sha256)`
independently of the ledger file. Explicit `GENESIS` is zero entries and 64
zero hex digits. `append(path, expected_head, event)` validates the existing
prefix against that anchor before replacing the file with the identical old
bytes plus a single JSONL entry. It returns a new immutable head only after
file and directory fsync. `verify(path, expected_head)` yields a frozen
`LedgerView` with the verified head, immutable entries and exact bytes. Do
not use an unverified file's tail as the trusted anchor.

Each entry contains schema `ai-iv.shadow.ledger.entry.v1`, sequence, predecessor
SHA-256, full event and entry SHA-256. The latter hashes the canonical
LF-terminated JSON envelope without the entry hash. The file is bounded to
256 entries, 65,536 bytes per line and 8 MiB total, and validation rejects
noncanonical JSON, wrong sequence/predecessor, malformed or inconsistent
evidence, missing/truncated/reordered records and a mismatched expected
head. A fully recomputed chain can still be self-consistent under a different
anchor; no authentication or immutable external timestamp is implied.

Use a trusted local POSIX directory. A separate persistent lock file guards
cooperating writers (nonblocking exclusive flock); the ledger is replaced
atomically via a flushed/fsynced temporary file and a directory fsync.
No silent repair, rollover or overwrite of a corrupt chain. Symlink and
nonregular ledger files are rejected. A pre-replacement storage failure
leaves the old ledger intact within this tested local-filesystem model. If
replacement succeeds but directory sync fails, COMMIT_UNCERTAIN carries the
candidate head. Retain the original capture and the independently held old
anchor; explicitly verify the old/candidate state and reconcile durability
before advancing the external anchor. Never blindly retry or claim the
candidate is durable from visibility alone. A crash or process interruption
may give no receipt; this is not a power-loss or malicious-filesystem proof.
No hostile-directory, noncooperating-writer, distributed or real-time
isolation claim. Entries are ordered by append, not external time; repeated
attempts may have equal contents.

## Qualification and replay

From the standalone directory:

    make test
    make sanitize

The Stage 3 tests execute actual Stage 2 workers, enumerate the independent
truth table, inspect provenance/witnesses/command preservation, append/reopen
every attempted record, calculate hashes from an independent serialization
expression and exercise corruption, rollback, record/file limits, competing
writer and injected storage fault cases. Both earlier stage evidence files
are preserved and replayed. Frozen Stage 3 JSON records observed outcome
counts and normalized event hashes; local binary digests are checked in live
records but normalized out of cross-toolchain evidence. Actual complete
entry hashes are tested against the independent oracle in each environment.
A stable no-launch subchain has an actual frozen file hash and head digest.
ASan/UBSan replay exercises the actual instrumented C++ worker, not a
sanitizer for Python or a filesystem crash-proofing tool.

Stage 4 remains necessary: no actual baseline exporter, executed baseline
trace equivalence, broader resource isolation, clinical safety, deployment
or control authority is qualified by this ledger.
