# Shadow Architecture

## Stage 1 — Phase 3A: immutable snapshots and the comparison contract

**Design record, approved December 19, 2026.** Baseline: PR #27 at
`0ad992fe75bd98a259dc4a20ed1467759f03ad9a`, incorporating qualified
PR #26 at `802215e23d2aec46d435af6937ca6274261f8c4b`.

### Objective and authority boundary

Observe independently, quantify uncertainty, record disagreements, never
interfere. The existing synthetic volume simulator, estimator, Precision
Spine, adaptive controller and safety monitor retain their original execution
path. Shadow research starts only from an exported, finished simulation or
standalone synthetic mathematical fixture. It receives immutable bytes through
an offline interface. It has no device, network, command, override, controller
state, history, configuration or safety-threshold write authority. Nothing in
this stage is a clinical or deployment claim, and no real patient input,
actuator connection, experimental probe, or intervention is permitted.

The eventual trace-equivalence obligation, for identical initial conditions,
input histories and seeds, is
`Trace(baseline, shadow absent) = Trace(baseline, shadow present)`, including
commands, state, decisions, estimation history and cumulative accounting.
Stage 1 establishes only the input/comparison boundary. Actual trace-equivalence
and shadow failure/resource isolation experiments belong to later stages.

### Stage 1 contract (v1)

Implement a small Python standard-library module under `research/shadow/`.
The offline boundary is independent of the C++ controller and exact research
engine; later stages can consume this contract from a separate process.

- Accept bounded, canonical UTF-8 JSON bytes (ASCII escapes, sorted keys,
  compact separators, terminal LF). Reject duplicate keys, floats, non-finite
  tokens, malformed structures, unknown fields, oversized/deep inputs and
  unsupported schema versions. Canonical rationals are reduced nonnegative
  strings with components <= 10^9, matching the exact engine domain.
- Bind identity to SHA-256 of the exact snapshot bytes. Require a separately
  supplied expected digest; reject absent or mismatched identity. Digest
  agreement is integrity relative to the caller's anchor, not authentication
  of the source commit, physical truth, or model provenance.
- Preserve schema, source kind, source commit identifier, run identifier,
  synthetic tick, observation validity and complete original simulated
  command for volume records. The command stays opaque to the research
  plane: decimal text and decision metadata are retained, not converted to
  mathematical drive, recomputed, or overwritten. Matched amount fixtures
  contain no controller command. Return detached views, never internal
  mutable references.
- The comparison request must reference the exact snapshot SHA-256 and agree
  with the entire declared proposition, units, input, target, quantifier,
  horizon and mathematical scope. A point-model statement is not equivalent
  to a universal claim. A matching contract is a precondition for evaluation,
  not a verification outcome.
- Only the standalone exact-linear-family, steady-state, abstract-amount
  synthetic fixtures are eligible in v1. Require explicit transfer signature
  provenance and optional independently supplied synthetic prior provenance.
  Verify bounded rational syntax and necessary nondegenerate signature/prior
  consistency; do not infer a signature from simulator telemetry.
  Finite catalogues (including completeness) and externally qualified kernel
  requests require separately specified contracts before eligibility; report
  unsupported scope, never accept an unqualified completeness/kernel flag.
- The volume-simulator representation and amount-based mathematical model
  do not yet share a qualified mapping. A valid volume snapshot is explicitly
  `NOT_COMPARABLE`, never a physical disagreement or safety verdict.
  Invalid or missing observations, malformed/digest-mismatched snapshots,
  malformed requests, incompatible identifiers, unsupported scopes, missing
  provenance and unsupported semantics are `UNKNOWN` with a stable reason.
  Well-formed but different declared comparison contexts are
  `NOT_COMPARABLE`. Only an exact matched supported fixture is
  `COMPARABLE` (syntactic/declared-domain eligibility only).
- Gate output contains status, reason, and snapshot identity when verified;
  it cannot contain a command, scheduling or authorization action, nor the
  mathematical GREEN/AMBER/RED classification. No engine call is made in
  this stage. Malformed inputs fail closed for research eligibility only.

### Qualification plan

Use deterministic tests for digest and canonical identity, immutability,
source provenance, missing/invalid observations, schema/size/depth limits,
duplicate keys and non-finite values, exact rational limits and prior
consistency, same- versus different-snapshot claims, proposition/units/horizon/
quantifier differences, unmatched signatures, unsupported catalogue/kernel
scopes, volume non-comparability and absence of command authority. Derive
machine-readable observed evidence from actual tests and commit a strict
replay snapshot. Add a dedicated dependency-free hosted CI workflow; preserve
all parent workflows and evidence. Keep the production build and sources
unchanged. Do not extrapolate these tests to clinical safety, physical
model equivalence, runtime fault isolation or complete noninterference.

### Forward sequence

Stage 2 (3B): separate replay engine adapter.
Stage 3 (3C): independent disagreement and failure evidence ledger.
Stage 4 (3D): trace equivalence and fault-injection qualification.
Stage 5 (3E): independent verification and hosted CI reconciliation.

Append each stage's design, scope and acceptance criteria to this living
record in a separate design commit **before** its implementation. Preserve
earlier design records and distinguish proposed, implemented and qualified
work. No merge, tag, release or deployment without author approval.

### Stage 1 implementation checkpoint

The standalone v1 boundary is implemented in
[`research/shadow/contract.py`](research/shadow/contract.py). Its
[wire contract and replay guide](research/shadow/README.md) describe the
immutable byte representation, bounded parser, exact comparison and
declared-source assumptions. Stage 1 contains no actual volume trace exporter,
engine invocation, disagreement ledger, or simulator/state integration.
Snapshot command payloads are synthetic wire fixtures, not observations from
executed controller traces. The independently supplied digest must be anchored
by the caller; the digest alone authenticates neither the source nor its
assumptions. The C++ engine must still independently validate arithmetic and
evaluate claims in Stage 2.

Observed local qualification (Python 3.14.6, macOS, two exact replays):

| Evidence | Observed |
| --- | ---: |
| Named individually asserted cases | 147 |
| Comparable declared fixtures | 9 |
| Not comparable | 6 |
| Unknown | 132 |
| Explicit immutability and detached-view checks | 8 |
| Single-byte bit-flip positions in the finite fixture | 654 |
| Mutation evaluations across both anchor modes | 1,308 |
| Mutations incorrectly eligible | 0 |

Evidence is captured in
[`stage1_evidence.json`](research/shadow/stage1_evidence.json)
(SHA-256 `2be931e8c44a094c66a864ac7fbc312d42ca57ad82cc81110ee5715c7dcbabad`).
The dedicated workflow runs the tests and compares the complete observed
JSON with the committed record. Hosted qualification must be observed
separately. This is bounded software-contract evidence only; it does not
establish full parser correctness, physical consistency, model evaluation,
or runtime noninterference.
