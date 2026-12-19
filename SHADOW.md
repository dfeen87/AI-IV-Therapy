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

## Stage 2 — Phase 3B: independent shadow replay engine

**Design record, December 19, 2026.** Stage 1 is qualified at
`e24c8d9aee3ccc54373194b837034f43f43ba053`; its hosted
[push replay](https://github.com/dfeen87/AI-IV-Therapy/actions/runs/50509666317),
[PR replay](https://github.com/dfeen87/AI-IV-Therapy/actions/runs/50509672319),
[push repository CI](https://github.com/dfeen87/AI-IV-Therapy/actions/runs/50509666283)
and [PR repository CI](https://github.com/dfeen87/AI-IV-Therapy/actions/runs/50509672338)
all passed. Preserve its source, tests, evidence and acceptance criteria.

### Authority and replay protocol

Build a standalone C++17 exact-linear worker under `research/shadow/`,
linking only the previously qualified identifiability verification engine.
A Python standard-library replay adapter receives immutable Stage 1 snapshot
and request bytes, an independently supplied snapshot anchor, and an
operator-selected **local trusted research executable** plus its expected
SHA-256. The executable is not chosen by a snapshot. Never spawn a worker
before the existing Stage 1 gate returns `COMPARABLE`. A volume record,
invalid/unsupported observation, wrong identity or different proposition
remains not evaluated; do not map volume commands to mathematical drive.

Derive the worker query from the verified snapshot (not untrusted request
fields): exact signature, independent prior or none, abstract constant drive,
and target interval. Use one bounded, versioned, newline-delimited ASCII
request per separate process, with canonical rational strings and exact
snapshot and request SHA-256 identifiers. The worker independently parses
and bounds all fields and invokes only `audit_exact_linear`. No model
selection, controller linkage, active probe, clinical interpretation, or
command authority. The parent has no feedback channel to the baseline.

The versioned bounded reply echoes both identities and carries the engine's
actual gate, cause, scope, exact hidden enclosure, k21 interval, structural
gain ratio, no-common-constant-drive flag, conditional-kernel flag and
witness IDs. Never synthesize a GREEN/RED from process status. Validate reply
shape, canonical nonnegative rationals, identity, supported gate/cause
combinations, scope and internal evidence consistency; e.g. interval order,
gain ratio, candidate enclosure, target relation, structural obstruction and
endpoint witnesses. Reject unexpected fields/scopes (no AMBER in this
exact-linear route). Preserve engine UNKNOWN as an evaluated mathematical
outcome, distinct from failure to evaluate. Finite-catalogue and conditional
kernel replay remain unsupported until separate contracts qualify them.

### Isolation and failure semantics

- Explicit eligibility, independent of mathematical outcome:
  `NOT_EVALUATED` (contract not comparable or unknown), `EVALUATED`
  (validated actual worker result, including engine UNKNOWN), or `FAILED`
  (execution/protocol/identity error). Failure has no mathematical gate or
  witness. No decision is sent to the baseline. Retain Stage 1 status/cause,
  snapshot and matched request digest, verified worker digest if available,
  and a stable replay failure reason. Return an immutable value record;
  Stage 3 will implement a durable independent ledger.
- Bound executable hashing, request bytes, stdout/stderr capture and
  configured process deadline. Direct argv invocation, no shell,
  nonblocking pipe supervision, kill/reap on deadline or output violation.
  Missing/wrong binary anchor, launch errors, timeout, nonzero or signal
  exit, unexpected diagnostics, malformed or stale reply, oversized output,
  and I/O failures fail closed for research eligibility. The trusted binary
  digest is integrity relative to its independently supplied anchor; it does
  not attest build provenance, prevent filesystem replacement, or sandbox
  a hostile executable. This POSIX offline supervisor is not a real-time
  scheduling guarantee, hostile-code sandbox or full resource isolation proof.
- No controller, runtime/API, existing engine, Stage 1 parser, or baseline
  workflow changes. No patient inputs, real device/pump, actual treatment,
  automatic probe, live observer or release.

### Qualification plan

Re-run Stage 1 strict evidence unchanged. Compile the production worker with
strict warning flags and exercise the independent C++ entry boundary directly
(malformed, overlong, noncanonical or out-of-range rationals, framing,
identity, prior). Use independent exact Python Fraction calculations for
the linear family endpoint oracle across a deterministic bounded grid;
compare observed gates, causes, intervals, ratios and witnesses rather than
merely testing case counts. Include zero drive, equality, restricted prior,
both sorts of RED, and actual engine arithmetic-domain UNKNOWN.

Exercise the adapter with invalid/incompatible Stage 1 records and prove the
worker was not launched (a marker-writing test double), verify identity
binding and immutable inputs/results, and inject launch/exit/signal/timeout,
bounded stdout/stderr violations, unexpected diagnostics, malformed/stale
responses and inconsistent evidence via test-only workers. Separate these
fault fixtures from actual engine executions. Verify strict observed
machine-readable evidence replay and build/run the actual worker with
ASan/UBSan on the finite engine/protocol campaign. Retain source digests and
explicit denominators; binary digest is environment-specific and must not
be represented as a cross-toolchain reproducibility claim. Run dedicated
hosted Stage 1/Stage 2 checks and unchanged repository CI; distinguish
finite qualified replay from Stage 4 trace equivalence and failure
isolation experiments. No merge, tag, release or deployment without author
approval.

### Stage 2 implementation checkpoint

The independent worker and supervisor are implemented in
[`replay_worker.cpp`](research/shadow/replay_worker.cpp) and
[`replay.py`](research/shadow/replay.py); see the
[Stage 2 protocol and reproduction guide](research/shadow/STAGE2.md).
They link only the inherited exact mathematical engine and keep Stage 1's
eligibility code and evidence intact. No integration with a running
controller, original volume trace exporter or persistent disagreement ledger.

Observed local replay on macOS (Apple Clang 21, Python 3.14.6), using the
ordinary and ASan/UBSan builds with exact evidence matching:

| Evidence | Observed |
| --- | ---: |
| Individually asserted named actual engine cases | 13 |
| Independent exact-oracle grid evaluations | 324 |
| Grid GREEN / candidate RED / structural RED | 156 / 144 / 24 |
| Named genuine engine arithmetic UNKNOWN | 3 |
| Direct C++ protocol boundary cases | 27 |
| Ineligible records with verified no worker launch | 9 |
| Setup/protocol/execution failure cases (test-only workers) | 42 |
| Explicit replay immutability checks | 5 |
| Known-started timeout child killed and reaped | yes |

The 324 observed grid records are hashed in deterministic order
(`16a38aa65590a63556b370e5e3b110811d2352f21dfec2ad73e773a6267d2cd4`);
each is first asserted against the independent Fraction oracle. The full
committed [Stage 2 evidence](research/shadow/stage2_evidence.json)
SHA-256 is `437fc92f4b450461562757af1960590085d20906d7b6a09dabd57102b4f43832`.
Stage 1 evidence is replayed without modification. Dedicated hosted checks
must reproduce both ordinary and sanitized evidence. This is bounded
offline verification, not full runtime noninterference, a clinical result,
or a deployment qualification.

## Stage 3 — Phase 3C: independent disagreement and failure evidence ledger

**Design record, December 19, 2026.** Stage 2 qualified at
`4ad5068f5de7781a568918b56aa0802889d6b785`: hosted
[research push 5](https://github.com/dfeen87/AI-IV-Therapy/actions/runs/50511059342),
[research PR 6](https://github.com/dfeen87/AI-IV-Therapy/actions/runs/50511063041),
[CI push 124](https://github.com/dfeen87/AI-IV-Therapy/actions/runs/50511059322)
and [CI PR 125](https://github.com/dfeen87/AI-IV-Therapy/actions/runs/50511063096)
all passed. Preserve Stage 1/2 implementations and evidence.

### What qualifies as disagreement

A disagreement requires two known truth values about the *identical* declared
synthetic proposition (the candidate's all-admissible-models hidden equilibrium
target enclosure). An independently supplied synthetic reference assertion must
be canonical, anchored by its own expected SHA-256, identify its declared
producer commit/run and bind the exact verified snapshot and request digests.
It may assert SATISFIED, VIOLATED or UNKNOWN. An evaluated exact-linear GREEN
asserts SATISFIED; RED (either candidate counterexample or structural
impossibility) asserts VIOLATED. A structural impossibility also rules out the
supplied candidate in that scope. Equality or conflict of these known truth
values is AGREEMENT or DISAGREEMENT. This compares propositions, not the
similarity of commands or witnesses. The synthetic reference assertion is
caller-declared, not an executed baseline trajectory or authenticated proof.

Stage 1 NOT_COMPARABLE remains NOT_COMPARABLE (including every volume/amount
mapping). Ineligible UNKNOWN, mathematical UNKNOWN, missing/unanchored/invalid/
mismatched reference assertions and reference UNKNOWN remain INCONCLUSIVE.
Stage 2 execution FAILED is REPLAY_FAILED, never a fabricated engine result.
Preserve eligibility, actual evaluation status, precise causes, scope,
assumptions, exact evidence and witness IDs on separate axes. Never count
uncertainty or failure as disagreement or agreement. No AMBER route is
qualified here; no automatic probe, recommendation, command change or
clinical interpretation.

### Immutable evidence and storage boundary

- Add an offline Python stdlib capture API which itself calls unchanged Stage 2
  replay on immutable bytes. Accept no caller-supplied mathematical verdict
  as a substitute for the actual worker result. Reference assertions are a
  separate input and never alter replay. Preserve verified snapshot bytes
  via canonical structured record plus digest (including the opaque original
  volume command), matched request, valid anchored reference assertion, worker
  identity and actual result. For malformed/unanchored/oversized inputs, retain
  only bounded digest/length/anchor metadata where possible, not arbitrary raw
  invalid payloads or executable paths. No sensitive/real patient data.
  An immutable canonical capture exists before any disk write so evidence
  can be retained if storage fails.
- Versioned canonical JSON Lines, sequence and predecessor SHA-256, entry
  hash over the entire canonical envelope excluding its own hash. Bounded
  entries, total bytes and line length. Require a separately retained expected
  ledger head (count and tail hash) even when appending; a new empty ledger
  has explicit genesis. Verify canonical framing, schema, sequence, chain,
  context digests and classification consistency; reject corruption, rollback,
  stale heads and malformed/oversized data. Reopening verifies the existing
  prefix; no silent truncation, repair or overwrite. A chain without a trusted
  external head cannot prevent full history rewrite or prove authenticity.
  Invalid raw payloads recorded only by digest cannot be replayed verbatim.
- POSIX trusted local directory, nonblocking exclusive cooperating-writer
  lock, bounded atomic replacement preserving verified prior bytes, temporary
  file fsync, rename and directory fsync. A failure before rename does not
  replace the prior ledger; failure after replacement but before durability
  confirmation is explicitly COMMIT_UNCERTAIN with candidate head for
  reconciliation against the independently held old/expected new head.
  No automatic retry or assertion of durable commit on ambiguity. No claim
  of hostile-directory safety, remote-filesystem semantics, authenticated
  provenance, real-time noninterference or power-loss proof.
- API returns only immutable evidence or storage receipts/errors. No controller
  import, executor feedback, shared state or authority path, no modification
  to a running simulation, actual apparatus or command. Sequence gives
  append order, not external time or exactly-once event delivery. Stage 4 owns
  actual baseline trace equivalence and larger fault/resource qualification.

### Qualification plan

Observe actual Stage 2 replay of independent synthetic assertions: agreement
and disagreement in both directions; RED structural and candidate witnesses;
UNKNOWN, invalid input, mismatched snapshot/request, unsupported scopes,
unanchored reference, volume not comparable, process failure. Check all
classification rules against an independently enumerated truth-value table.
Ensure captured original command, exact intervals, identities and provenance
are intact and immutable; no unvalidated raw bytes stored. Verify deterministic
canonical chain hashes with a separate test oracle, reopen/append, stale
head rejection, tampering, truncation, reorder, recomputed unanchored rewrite,
bounded file/entry limits and competing writer lock. Inject pre-replace and
post-replace fsync/rename failures and verify old/candidate head semantics.
Produce strict machine-readable observed evidence with hashes and actual
denominators; replay with ordinary and sanitized actual workers, preserve
all qualified Stage 1/2 evidence, and require hosted research and baseline CI.
No new dependencies, architecture changes to controller, merge, tag, release
or deployment without author approval.

### Stage 3 implementation checkpoint

[`ledger.py`](research/shadow/ledger.py) implements actual offline replay
capture, anchored synthetic reference assertion comparison, immutable
canonical evidence and the bounded cooperating-writer append/verify API.
See the [Stage 3 wire, storage and replay guide](research/shadow/STAGE3.md).
Stage 1/2 parser, worker and engine are unchanged.

Observed local qualification (macOS, Python 3.14.6, Apple Clang 21 ordinary
and C++ ASan/UBSan replay):

| Evidence | Observed |
| --- | ---: |
| Actual captured attempts | 39 |
| Independent truth table cases | 9 |
| AGREEMENT / DISAGREEMENT | 3 / 3 |
| INCONCLUSIVE / NOT_COMPARABLE / REPLAY_FAILED | 29 / 2 / 2 |
| Immutable capture checks | 4 |
| Independently hashed entries appended and reopened | 39 |
| Storage checks (including injected failures) | 45 |
| Exact record cap verified | 256 |

These are synthetic fixture classifications, not a survey of baseline
controller disagreements. Full [Stage 3 observed evidence](research/shadow/stage3_evidence.json)
SHA-256: `c96a05eab62a93ff4d3bc5cd4a7490b2c5e9f720f6d3d5fb725b692ffac05008`.
The stable no-launch two-entry subchain has actual file SHA-256
`d301b8293fd1fb701e925a688371fe8f1273c8ab6a8d060e0886b29416443f77`
and tail SHA-256
`f34821e4679a5c77bdd21e48d2a1f73c23b59a77d9dade0f7c7d9d3abe07a3f2`.
Full live chain hashes (which bind local binary identity) are checked
against an independent oracle in each run; frozen normalized event hashes
exclude toolchain-dependent binary identity after verifying it. Both regular
and sanitized worker campaigns must replay the complete observed evidence.
Directory-fsync fault produces an explicit ambiguous-commit receipt, not
a claim of durability. Physical mapping, provenance authentication, clinical
claims and actual baseline trace equivalence remain unqualified.

## Stage 4 — Phase 3D: bounded offline noninterference and fault injection

**Design record, December 19, 2026.** Stage 3 qualified at
`d013c386c3a709339615d7d3983b41db3d823c26`; hosted
[research push 9](https://github.com/dfeen87/AI-IV-Therapy/actions/runs/50512910035),
[research PR 10](https://github.com/dfeen87/AI-IV-Therapy/actions/runs/50512918201),
[CI push 128](https://github.com/dfeen87/AI-IV-Therapy/actions/runs/50512909934)
and [CI PR 129](https://github.com/dfeen87/AI-IV-Therapy/actions/runs/50512918233)
all passed. Preserve the Stage 1–3 implementations and frozen evidence.

### Actual system path and scope of the invariant

Build a standalone synthetic trace harness against the unchanged repository
`SimulationEngine`, `StateEstimator`, Precision Spine, `AdaptiveController`
and `SafetyMonitor` implementations (rule-based build). Exercise the actual
estimate -> route -> reject_noise -> fallback_floor -> decide -> update_volume
sequence with a fixed initial profile, deterministic generated telemetry and
declared logical timestamps/intervals. Include the ancillary simulated vault
state transition in the same ordering as the baseline where raw telemetry is
valid. Drive multiple finite scenarios (regular, malformed/irregular
observations, synthetic accounting limits/reset). Nominal history must reach
its bound, invalid observations must clear it and recover, duplicate/out-of-
order time must prevent a forecast, and actual accounting-limit/invalid-input
branches must be observed. No invented controller result.

The baseline executable owns its state and emits a complete immutable trace
only after computation; it never imports or invokes shadow code, accepts no
observer data on stdin, no ledger path, and no feedback of shadow results.
Use independently initialized actual baseline processes for OFF and ON trials.
ON means independent offline observation of a completed trace copy (including
observation running separately during another fresh core execution), not a
hook inside the real-time main loop. The controller never receives comparison
status, commands, exceptions, or resource/logging information from shadow.

For fixed fixture and build, demand exact byte equality of the per-tick
observable baseline trace: raw and routed state, full public estimator history,
forecast presence/value from a copy, flow validation flags, complete command
(rate, confidence, rationale, safety override and warning flags), logical time,
and cumulative accounting before/after, including explicit resets and vault
readbacks. Use round-trip exact floating text and explicit nonfinite tokens
for malformed raw inputs; no padding/memcmp of structs. Compare the entire
trace, not just totals or last command; independently inspect coverage and
preserve actual hashes for each run. This does not expose private history,
the internal SafetyCheck request or all private state; safety outcomes are
the public command metadata/accounting. Do not claim qualification of the
full wall-clock main, REST, logger, neural variant, private internal state,
timing/deadline or clinical/physical safety. Test different exogenous input
as positive control, plus deliberate trace corruption, to show the comparator
detects real and synthetic differences.

### One-way export, observation and fault injection

Project actual completed tick bytes into Stage 1 VOLUME_SIMULATOR snapshots.
Retain original command fields without rounding, model drive reinterpretation
or action; bind the run id to the complete trace SHA-256 and source checkpoint.
Use the actual observed validity; every valid volume record is NOT_COMPARABLE,
every invalid observation UNKNOWN, and no worker launch occurs for volume.
Capture and verify ledger records against their independent head, assert
the archived command matches the original trace exactly, and verify that
trace bytes remain untouched. Exercise real evaluated disagreements through
separate matched synthetic amount fixtures only, not invented volume/amount
mapping. Preserve Stage 3 classifications and evidence as applicable.

Execute fault trials with the actual offline capture/ledger paths: missing/
invalid identity or telemetry, genuine mathematical UNKNOWN, actual conflicting
reference, worker nonzero/signal exit, deadline, malformed/stale reply, output
cap, unavailable binary, ledger lock, bounded capacity, corrupted/stale head,
pre-rename storage fault and ambiguous post-rename durability. Use test-only
worker scripts and temporary local paths (no external or patient data). Keep
observer errors explicit; never silently change a command or count a fault as a
successful mathematical evaluation. For a separately started held-worker
fixture, demonstrate another baseline process completes and returns the
unchanged trace while the worker is still waiting on a test-only release marker;
then terminate/finish it via its bounded supervisor. No hard real-time or OS
hostile-process isolation claim. Compare a fresh actual baseline execution
after each finite trial. The observer works on previously completed copies
only; no live integration or active experiment.

### Qualification and replay

Record actual per-scenario execution/trace tick denominators and branch
coverage, paired trace digests/equality checks, verified volume export/ledger
counts and independent observed fault classifications/storage dispositions.
Freeze deterministic evidence with normalized platform-dependent binary/trace
hashes only after comparing actual same-build bytes/hashes. Emit actual
platform-specific trace hashes separately as hosted evidence; never claim
bitwise cross-toolchain floating reproducibility. Run the actual worker and
baseline harness with ASan/UBSan in the finite campaign; compare portable
observed summaries and preserve Stage 1–3 strict replay. Dedicated hosted
research qualification and unchanged repository-wide CI must pass.
Distinguish bounded offline observational noninterference from a proof of
concurrent control-loop resource/time independence or a hostile sandbox.
No changes to production controller, simulator, engine, or previous evidence,
no new dependencies, merge, tag, release, patient data or deployment.

### Stage 4 implementation checkpoint

The separately compiled actual baseline-core harness and offline qualification
campaign are in `research/shadow/baseline_trace.cpp` and
`research/shadow/test_noninterference.py`. See
[`STAGE4.md`](research/shadow/STAGE4.md) for the trace schema, experimental
boundary, fault model and replay commands. All 15 linked/used core
source/header blobs were checked against the preceding Stage 3 tree;
no production source is changed.

Local ordinary and ASan/UBSan campaigns produce identical frozen observed
summaries: 29 independently executed finite baseline runs (1,856 ticks),
25 exact byte/hash and field-wise trace comparisons (1,600 paired ticks),
zero differing commands, histories/states, accounting or whole ticks;
192 actual volume snapshots independently verified and reopened with all
original command fields preserved, 187 NOT_COMPARABLE and five
INCONCLUSIVE, all NOT_EVALUATED. The positive-control marker verifies no
worker was launched on any volume export; the separate actual amount
fixtures exercise disagreement, agreement and mathematical UNKNOWN.
All 21 named observation/fault trials record their actual dispositions.
A fresh baseline completed while an independently held worker remained
pending. Changed exogenous fixture input altered actual command and history
traces; four deliberate stored-copy corruptions were detected.

Frozen observed evidence SHA-256:
`8f99b8b150181b7911f4549a2b6e3ac66a1c0b754a16e138af2de04592dd7afd`.
The dedicated workflow repeats all earlier stages and Stage 4, ordinary
and sanitized, and retains per-build actual trace and binary hashes in its
runtime artifacts. Local evidence is not a claim of hosted qualification
until the corresponding workflow finishes. The result remains finite,
synthetic, offline observational noninterference, not live resource,
deadline, clinical, or production safety qualification.

## Stage 5 — Phase 3E: independent scientific qualification and reconciliation

**Design record, December 19, 2026.** Start from the fully qualified
Stage 4 head `e73051463d41ef04a5bad1d3b39e6e3f39ef6d38`; the stacked
baseline remains PR #27 at `0ad992fe75bd98a259dc4a20ed1467759f03ad9a`.
This is the final offline research qualification, not an expansion to
live control or a release/deployment approval.

### Independent final audit and acceptance

- Independently verify the immutable evidence digests from Stages 1–4
  and resolve every recorded source/evidence digest relative to its original
  manifest root. Check shared dependencies agree and content matches.
  Preserve prior sources, evidence and historical qualifications exactly.
- Execute the complete existing ordinary and ASan/UBSan replay campaigns
  and demand strict matching of prior committed evidence; independently
  reconcile named rows, outcomes, denominators, integrity checks and
  positive controls. Distinguish aggregate-only historical grid evidence
  from individually recorded rows, previously executed tests from a new
  experiment, and count summaries from proof. Do not sum overlapping
  stage campaigns into a new claim of experimental scale.
- Reconcile actual ordinary/sanitized runtime trace artifacts against every
  Stage 4 paired comparison, its reference trace digest, byte count,
  scenario, covered ticks, unchanged command/state/accounting outcomes,
  volume exports and positive controls. Check the correct run and sample
  denominators. A missing, mismatched, corrupt or contradictory record
  must fail qualification; add deliberate independent record-mutation
  controls to demonstrate this. Same-build exact equality remains
  mandatory; cross-toolchain digest identity is not required.
- Check the entire stacked diff relative to the pinned PR #27 baseline
  against an explicit research-only path set; reject production changes,
  new dependencies or modification of prior evidence/source files.
  Hosted qualification must confirm history and diff scope on the exact
  checked-out candidate, including the inherited baseline sources.
- Establish a final claim-to-evidence and residual-obligation register:
  declared identity is not authenticated provenance; mathematical
  verification is limited to the qualified exact abstract domain; comparison
  eligibility is not evaluation or authorization; volume records cannot
  become amount claims; disagreements and errors are evidence, not
  commands. The trace experiment establishes finite offline observational
  noninterference, not arbitrary real-time or physical safety. Filesystem
  durability, hostile process/resource isolation, complete application
  and neural trace qualification, external mapping, authentication,
  clinical validation and deployment remain outside scope.
- Publish a separate deterministic Stage 5 audit record and strict hosted
  replay, retain actual runtime artifacts separately, reconcile the
  research README and PR description, and verify both research and
  repository-wide CI on the final exact head. Historical stage guides and
  earlier evidence remain intact. No new production behavior, controller
  integration, clinical experiment, merge, tag or release.

The acceptance criterion is an auditable chain of independently checked
observations and bounded claims, not a declaration that every possible
fault or model is qualified. Stage 5 must not make an unqualified
deployment-readiness or autonomous therapeutic-control claim.

### Stage 5 implementation checkpoint

[`STAGE5.md`](research/shadow/STAGE5.md) is the final claim-to-evidence
matrix and residual-obligation register. [`qualify.py`](research/shadow/qualify.py)
independently reconciles all four pinned evidence files and the newly
replayed ordinary/sanitized artifacts without importing the shadow
implementation. Forty-six source/evidence hash links cover 30 distinct
files; each recorded digest matches the current source or immutable
evidence, with shared dependencies consistent. Seven profile/evidence
comparisons match (Stage 1 ordinary, Stages 2–4 ordinary and sanitized).
All 25 actual pair records in each profile match reference trace digest,
size, scenario and pair identity; current binary identities also match.
Thirteen intentionally mutated audit inputs are specifically rejected.
Counts are reconstructed where rows exist; aggregate-only historic evidence
is identified explicitly and not represented as raw observations.

The local final auditor's frozen
[`stage5_evidence.json`](research/shadow/stage5_evidence.json) SHA-256 is
`8c9a89fd44452a01e4d15bf508198866630451275fa713bb6cd3812cbb71fc3a`.
The Stage 5 hosted gate also checks the pinned Git scope and requires
the entire candidate diff to contain only the named research paths.
Hosted workflow status and exact head must be observed separately;
no CI success is inferred from the local checkpoint.

Stage 5 preserves all Stage 1–4 evidence, implementation sources, and
historical qualifications. The final scope remains bounded exact synthetic
evaluation and offline observational noninterference. It does not
qualify clinical use, real-time resource isolation, general autonomous
control, physical mapping, or production deployment. The PR remains
subject to author review; no merge, tag or release is authorized.
