# Offline shadow research — Stage 1

Read the living [architecture and stage record](../../SHADOW.md) first.
This is standalone **synthetic research**, not a clinical interface or
a real-time observer. No model engine invocation, controller modification,
logging ledger, external access, hardware connection, or active experiment
is implemented.

## Wire contract

`Snapshot(raw, expected_sha256)` requires immutable, bounded canonical JSON
bytes and an expected SHA-256 independently supplied by the caller.
`canonical_bytes` supports fixture/export construction; it does not itself
validate snapshots. The digest is an integrity identifier, not a signature
or proof that caller declarations are true. The source commit and observation
validity are explicitly caller-declared metadata; there is not yet a
qualified baseline trace exporter. `detached_view()` returns an independently
parsed dictionary so edits do not modify the underlying bytes.

`compare(snapshot_raw, expected_sha256, request_raw)` returns only a frozen
`Comparison(status, reason, snapshot_sha256)`. It has no command authority.
A verified snapshot ID is retained for request/observation failures, but not
for malformed or unanchored snapshots. Snapshot validity takes precedence over
request parsing; legitimate volume records are always not comparable, even
if a supplied mathematical request is otherwise valid.

- `COMPARABLE`: caller-declared matched, nondegenerate exact-linear-family
  synthetic mathematical context, bound to the identical immutable record.
  No evaluation of the proposition has been performed.
- `NOT_COMPARABLE`: an unqualified volume/amount mapping, or differing valid
  mathematical contexts for the same snapshot.
- `UNKNOWN`: missing/invalid evidence, malformed input, unsupported schema,
  scope or semantics, or wrong identity. No fallback that accepts a
  malformed request.

Fixture builders in `test_contract.py` show both complete wire forms. A volume
record retains the simulated command metadata (decimal strings, confidence,
rationale, override flag, warning flags) without converting it to an
amount-based constant drive. A volume record cannot carry an amount claim.
Matched synthetic fixtures contain no command. Only the supported
steady-state, all-admissible-models proposition is accepted; no point-model,
finite-time or clinical interpretation is inferred. The exact signature and
optional independent synthetic prior are explicit declared provenance, not
inferred, authenticated or empirically verified. Necessary signature/prior
consistency is checked; engine arithmetic/execution remains a Stage 2 task.
Finite-catalogue and conditional-kernel scopes are deliberately rejected
pending their own comparability contracts.

## Replay

Python 3.10+; standard library only. From this directory:

    python3 -B test_contract.py > stage1_evidence.generated.json
    cmp stage1_evidence.json stage1_evidence.generated.json

The committed evidence is the observed output from named, individually
asserted local cases, immutable-copy checks and exhaustive single-byte
bit-flip tests over the declared canonical fixture (both stale and recomputed
anchors with the original request). The JSON includes source and fixture
SHA-256 digests. The hosted workflow must strictly replay the complete
snapshot, not just check a count. Failed assertions terminate the test.
The finite mutation campaign is not a cryptographic authentication proof
or an exhaustive adversarial-input qualification.

Stage 1 does **not** yet establish trace equivalence, timeout/resource
isolation, baseline comparability, mathematical disagreement or clinical
validity. Stages 2–5 remain future work; no source/build dependency on the
baseline controller or existing exact mathematical engine has been added.
