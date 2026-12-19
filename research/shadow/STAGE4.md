# Stage 4 — Offline noninterference and fault-injection qualification

**Research only.** This harness is a finite, synthetic numerical experiment,
not a patient, clinical recommendation, treatment protocol, or device interface.
It is not invoked by the application. No dosing or actuation authority is
conferred on the shadow architecture.

## What the experiment actually executes

`baseline_trace.cpp` is compiled against the existing simulator, state
estimator, Precision Spine, controller, safety monitor, and ancillary synthetic
vault code. All 15 core source/header blobs used by the harness match the
preceding Stage 3 commit. The underlying core checkpoint is
`0ad992fe75bd98a259dc4a20ed1467759f03ad9a`.
The harness does not replace the numerical implementations with mocks.
It independently instantiates these components, advances a deterministic
fixture clock, and emits its complete trace only after the finite run.
The synthetic accounting stress profile advances a different logical interval
while the ancillary vault retains the canonical simulator period; this is a
test of arithmetic/state boundaries, not a physiological time-course model.

The harness is not the complete real-time application loop. It does not execute
REST, logging, neural integration, hardware, sleep/scheduling, or deployment
code. Forecasts are read by probing a copy of the estimator. The private
internal SafetyCheck request and other private internal state are not exposed.
The observable baseline safety behavior is represented by command metadata
and accounting, not an assertion about every private safety-monitor value.

For each fixed build and exogenous scenario, let `T_B(x)` be the independently
executed baseline trace. The experiment tests `T_B(x) = T'_B(x)` exactly as
serialized, where the latter execution occurs after, or in one case during,
independent observation of an earlier completed trace. There is no live
controller-to-observer invocation: a separate process exports copies without
any path for shadow replies, storage state, or failures to become baseline
command inputs. The baseline executable receives neither observer paths nor
observer data on stdin. This is **bounded observational noninterference**, not
a theorem about arbitrary program behavior, hostile processes, shared-resource
exhaustion, deadline guarantees, or a concurrently instrumented production loop.

## Trace representation

Each JSON Lines trace has one header identifying the source checkpoint, scenario,
tick count, and positive-control flag, followed by one object per tick. All
finite floating fields are decimal strings with round-trip precision; raw
nonfinite telemetry is explicitly represented as `nan`, `inf`, or `-inf`.
Booleans, indices, and logical timestamps retain their native JSON types.
Field order within compact arrays is fixed by the following schemas:

- Telemetry: timestamp in logical milliseconds, hydration, heart rate,
  temperature, blood loss, fatigue, anxiety, signal quality, oxygen saturation,
  lactate, cardiac output, vault mesh size, vault payload, cage-breach flag.
- Patient state: hydration, heart rate, coherence, relative energy, absolute
  energy, metabolic load, cardiac reserve, risk, estimated flow velocity,
  flow efficiency, uncertainty, validity, energy-proxy source.
- Precision Spine flow: state, desired rate, confidence, validity, fallback.
- Vault: mesh size, payload remaining, cage-breach flag.

Each tick records both raw and augmented telemetry, estimated/routed/clean/
validated state, full public estimator history, optional forecast, preceding
rate, all five original command fields, explicit reset flag, pre-reset,
pre-update and post-update cumulative volume, and vault readbacks. The
independent Python recurrence checks public history and volume continuity
and arithmetic. Byte equality, SHA-256 equality, and field-wise difference
counts check the complete trace. A changed exogenous fixture and four
stored-copy corruptions demonstrate that the comparison detects differences.

## One-way observation and fault cases

All 192 actual completed ticks are individually exported through the Stage 1
snapshot contract, captured using Stage 3, and independently hashed into
separate verified ledgers. The source run identifier includes the full
baseline trace SHA-256, and original command text and flags remain exact.
Volume records are never reinterpreted as amount-drive claims: 187 valid
records are NOT_COMPARABLE; five invalid observations are INCONCLUSIVE
with UNKNOWN eligibility. All 192 are NOT_EVALUATED. A separately anchored
test probe is shown to launch for an eligible amount fixture by writing a
marker, then the marker is cleared and proven absent for every volume capture.
The actual exact worker evaluates separate synthetic matched amount fixtures.

The 21 named observation/fault trials cover actual agreement, disagreement,
mathematical UNKNOWN, invalid observation/identity, unqualified reference,
worker availability/exit/signal/deadline/reply identity/malformed reply/
stdout and stderr bounds, held worker, and real ledger contention, capacity,
stale/corrupt anchor, pre-replacement failure, and post-replacement uncertain
durability. Fault injections use temporary files and test-only executables;
storage faults exercise the real ledger code with narrowly scoped injected
OS-call failures, not a physical power-loss experiment. Uncertain durability
is never promoted to a verified durable commit. A marker-controlled worker
is held pending while a fresh baseline process completes and returns an
identical trace, then is released and its failure recorded. This is an
ordering witness, not a latency measurement.

## Replay and evidence

From the repo root:

```sh
make -C research/shadow test
make -C research/shadow sanitize
```

Both run the actual Stage 4 harness and worker, compare each actual same-build
trace, and strictly replay `stage4_evidence.json`. The sanitizer executable
uses AddressSanitizer and UndefinedBehaviorSanitizer. Existing Stage 1–3
replays remain required. The frozen evidence includes source SHA-256 values,
observed scenario coverage, all 25 pair outcomes, capture counts, 21 trial
dispositions, and positive controls; 29 executions (1,856 ticks) include three
reference executions and one changed-input execution. The 25 comparable
pairs cover 1,600 paired ticks. These counts are derived from the campaign,
not asserted as invented results.

The generated `stage4_runtime.generated.json` and
`stage4_runtime.sanitized.json` retain actual binary hashes, individual
trace hashes and byte lengths, independent ledger hashes, measured branch
coverage, and the observed changed-input comparator differences. Runtime
hashes are not frozen across operating systems, compilers, or sanitizer builds.
The dedicated hosted workflow uploads both runtime artifacts and both
observed summaries. Same-build equality is non-negotiable; differences between
toolchains are not evidence of shadow interference.

The work does not establish model identifiability outside the previously
qualified mathematical domain, clinical validity, real-time safety, or a
production-ready observer. It changes no production files, and does not
authorize deployment or alteration of baseline commands.
