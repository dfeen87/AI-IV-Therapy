# Stage 2 — offline independent exact-linear replay

This is the implementation companion to [SHADOW.md](../../SHADOW.md) and
the Stage 1 [wire contract](README.md). It works only on caller-declared
synthetic abstract-amount fixtures; no clinical data, command generation,
hardware, active probing or controller linkage.

## API and authority

`replay(snapshot_raw, snapshot_anchor, request_raw, worker_path,
worker_anchor, timeout_s=3.0)` calls the existing Stage 1 `compare` first.
Only `COMPARABLE` reaches the worker. The caller separately supplies an
expected SHA-256 of the trusted local executable. The executor path is not
part of the snapshot or request. The bytes of the validated snapshot, not
any substituted request fields, determine the exact model query.

The immutable `ReplayResult` preserves the Stage 1 comparison, evaluation
status, matched request digest, verified worker digest (when available),
failure reason and optional frozen `EngineEvidence`:

- **NOT_EVALUATED:** Stage 1 did not establish comparability. No launch;
  no mathematical verdict. A simulator volume command is never used as
  an amount-based drive.
- **EVALUATED:** the worker replied successfully and its exact evidence
  passed the reply contract. Engine `UNKNOWN` is a real mathematical
  result, not the same as execution failure.
- **FAILED:** worker setup, process or protocol failed; no gate or witness
  is fabricated. Request and verified executable identity are still
  retained as applicable.

The result is a research value object; no ledger or baseline comparison
verdict has yet been implemented. A mathematical RED is a counterexample
or structural obstruction within the declared synthetic model, not a
clinical or control safety statement. Stage 2 does not compare a real
controller trajectory or interpret a command.

## Process protocol

Compile the standalone C++17 `replay_worker` against the unchanged
`verification_engine.cpp`. One request is written to stdin, followed by
EOF. Exactly 12 ASCII LF-terminated fields, at most 1,024 bytes:

1. `SHADOW_EXACT_LINEAR_V1`
2. snapshot SHA-256
3. request SHA-256
4. signature b
5. signature a_plus_b
6. signature determinant
7. abstract constant drive
8. target lower endpoint
9. target upper endpoint
10. `NONE` or `BOUNDED`
11. independent prior lower endpoint, or `-`
12. independent prior upper endpoint, or `-`

Rationals are reduced nonnegative components <= 10^9. The worker bounds
and independently parses the complete frame and calls only
`audit_exact_linear`. A malformed frame exits nonzero with no evidence.
The successful response is versioned `SHADOW_LINEAR_RESULT_V1`, followed
by the two input identities, gate, reason, scope, hidden lower/upper,
k21 lower/upper, gain ratio (all exact strings or absent via `-`),
structural and conditional flags, witness count and ordered witnesses.
The adapter checks framing, identity, gate/cause, scope, exact interval
and endpoint consistency, candidate/target relation and witness semantics.
A consistent reply from a separately anchored executable is not proof
of its build provenance; the independent test oracle supplies bounded
test evidence.

The supervisor uses a direct argv invocation, nonblocking POSIX pipes,
at most 4,096 stdout bytes and 2,048 stderr bytes, a bounded 64 MiB
executable hash, and a process deadline of 0.01–10 seconds. Timeout/output
violations terminate the child process group and attempt to reap the leader;
cleanup errors are explicit. Deadline excludes executable hashing and is
not a hard real-time bound on OS process creation or cleanup. No hostile
executable sandbox, TOCTOU defense, full resource isolation or runtime
noninterference is claimed. The verified local executable must be trusted
and unchanged between hashing and execution. Binary SHA-256 identifies
actual local bytes but is not a cross-toolchain build reproducibility claim.

## Reproducibility

Python 3.10+, POSIX macOS/Linux, Make, C++17 compiler, no new packages.
From this directory:

    make test
    make sanitize

The first command strictly replays Stage 1 and Stage 2 evidence. The
second runs the same Stage 2 campaign against the actual ASan/UBSan worker
and compares the same complete evidence JSON. All exact grid rows are
individually asserted against the independent Fraction oracle and hashed
in deterministic order; the evidence includes actual outcome counts and
named-case records. It also includes direct worker malformed inputs and
test-only worker fault outcomes. The binary digest is asserted against
the caller's anchor in each run but not frozen into platform-independent
evidence. Source and inherited engine hashes are included.

No finite test campaign is a proof of complete input, process or clinical
safety. Stage 3 will own the independent disagreement/failure ledger;
Stage 4 will own baseline trace equivalence and fault isolation qualification.
Finite catalogues and conditional kernel cases remain outside this route.
