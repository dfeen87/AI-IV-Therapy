# Stage 5 — Final scientific qualification and reconciliation

**Scope:** offline, finite, synthetic research only. This is an independent
qualification record for the shadow architecture, not clinical validation,
a device integration, autonomous therapeutic control, or a release decision.

The selected PR #27 baseline is `0ad992fe75bd98a259dc4a20ed1467759f03ad9a`;
the Stage 4 checkpoint is `e73051463d41ef04a5bad1d3b39e6e3f39ef6d38`.
All four prior evidence files are pinned by SHA-256 in `qualify.py`.
The Stage 5 audit uses only Python's standard library and does not import
the implementation, worker or earlier tests. It reconciles the actual
replayed outputs, not invented experimental results.

## Reproduction

From the repository root, on the supported local POSIX host:

```sh
make -C research/shadow qualify
```

This builds/runs the existing ordinary and ASan/UBSan campaigns, strictly
compares all prior generated evidence, and executes the independent auditor.
Stage 1 is Python-only and is replayed once; Stages 2–4 are replayed in both
profiles. `make -C research/shadow audit` alone rechecks existing artifacts
and is **not** evidence of a fresh execution. CI separately checks the exact
checked-out candidate using full Git history:

```sh
python3 -B research/shadow/qualify.py --git-scope
```

That gate checks both pinned ancestors, an exact allowlist of the complete
stacked diff, 16 prior unchanged source/test/evidence/guide files, and the
unchanged prefix of `SHADOW.md`. It deliberately fails if the baseline
changes outside the qualified scope; a future rebase requires requalification.
Git scope record is a separate runtime artifact because the checked-out
commit (including a PR merge commit) may vary. The local scratch-tree audit
does not substitute for that hosted Git gate.

The independent verifier binds the immutable evidence digests, resolves
all 46 recorded source/evidence links covering 30 distinct files and checks
shared dependencies for consistency. It reconstructs denominators and
classifications where individual records are present. Where only aggregate
records are frozen (for example, the Stage 2 independent exact Fraction grid),
it checks aggregate counts and digest format, relying on the newly executed
Stage 2 replay's per-row oracle and strict evidence match rather than
claiming to reconstruct unavailable rows. Stage 1 mutation bucket counts
and Stage 3 storage dispositions are not individual raw traces.
Stage 4 runtime digest/size records are reconciled to their same-build
reference, exact pair identifiers and current binaries; the underlying raw
trace bytes and independent ledger calculations are checked by Stage 4 at
execution, not reconstructed from hashes by Stage 5. Hashes are integrity
identifiers, not signatures or a substitute for source provenance.

Thirteen in-memory negative controls alter source identity, counts,
ineligible launch, truth classification, command preservation, pair or
binary identity, bytes, or the changed-input control. Each must be rejected
with its specific intended audit error. No committed evidence is mutated.

## Claim-to-evidence matrix

| Claim | Evidence and denominator | Qualified scope |
| --- | --- | --- |
| Immutable identity and comparison eligibility | Stage 1: 147 named cases; 9 comparable, 6 not comparable, 132 unknown. 654 bit-flip positions tested in each of two anchor modes, 1,308 mutation evaluations, zero eligible. | Declared canonical input and finite mutation campaign; not source authentication. |
| Bounded exact mathematical verification | Stage 2: 13 named actual evaluations (5 GREEN, 5 RED, 3 UNKNOWN); 324 actual independent Fraction-oracle grid evaluations, 27 direct protocol cases. | Exact supported synthetic amount model, not universal across any transfer model. Candidate RED is not necessarily structural impossibility; arithmetic UNKNOWN is not a successful safety verdict. |
| Isolated replay and explicit errors | Stage 2: 9 blocked no-launch cases, 42 execution/setup/protocol failures, timeout child reaped. | Trusted test workers and bounded supervisor behavior, not hostile sandbox or shared-resource guarantee. |
| Evidence-only synthetic comparison | Stage 3: 39 captured attempts; 3 agreements, 3 disagreements, 29 inconclusive, 2 not comparable and 2 replay failures; independently checked truth-table cases. | Matched declared synthetic reference assertions; no empirical reference truth or actual volume disagreement inferred. |
| Independently anchored local evidence | Stage 3: 39 entries independently hashed and reopened, 45 storage checks, 256 record cap. | Cooperating local POSIX writers and injected OS-call failures; explicit uncertain durability is not durable success. |
| Bounded offline observational noninterference | Stage 4: 3 reference runs, 25 paired exact comparisons / 1,600 paired ticks, 1 changed-input control; 29 actual executions / 1,856 total ticks; no comparable trace differences. | Actual core components in a separate finite harness; not same-loop shadow integration, private state equivalence or timing guarantees. |
| No conversion or command authority | Stage 4: 192 actual volume exports and preserved original commands, 187 not comparable, 5 inconclusive with UNKNOWN eligibility; all not evaluated and no worker launch. | No qualified volume-to-amount mapping; marker launch positive control verifies that the no-launch observation is meaningful. |
| Fault ordering and comparison sensitivity | Stage 4: 21 named observation/fault trials (including successful observations), held-worker ordering witness, changed exogenous input, four deliberate trace corruptions detected. | Named finite faults, not a measured probability of real-world failures or a latency demonstration. |
| Final evidence consistency | Stage 5: four pinned evidence hashes, seven strict replay/profile comparisons, 46 verified digest links / 30 distinct files, 25 pair records reconciled in each of two runtime profiles, 13 rejected auditor mutations. | Verification of this bounded evidence chain. No new numerical sample campaign or proof of general correctness. |

Do not add counts across overlapping campaigns or conflate paired ticks with
total executed ticks. Do not add Stage 5's two artifact inspections to
Stage 4's number of unique fixture comparisons. The 21 named trials include
non-failure controls; the 192 volume records are not independent clinical
outcomes. There is no empirically estimated failure probability or observed
clinical disagreement rate.

## Residual obligations / release boundary

| Obligation | Disposition |
| --- | --- |
| Empirical provenance, independent trusted identity and authentication | Open; caller anchors and declared provenance are not authenticated observation truth. |
| Model scope, exact arithmetic bounds and external mapping | Open outside the exact supported domain; unqualified volume/amount mapping remains deliberately blocked. |
| General verification beyond supported bounded models | Open; finite catalogues and externally qualified kernels require their own comparison contracts. |
| Observer authority and production integration | No production integration or authority change in this PR. Live feedback, scheduling and control are outside this qualification. |
| Adversarial and resource/latency isolation | Open; no hostile process isolation, OS resource-exhaustion guarantee, deadline preservation or universal concurrency proof. |
| Filesystem durability and trust | Open beyond cooperating POSIX writers; not physical power-loss, hostile-directory, distributed or authenticated ledger qualification. |
| Complete application traces and private state | Open; REST, logger, neural variant, full real-time main and private internal state are not Stage 4 trace-qualified. |
| Clinical validation and device/deployment authorization | Out of scope. No real patient data, dosing recommendations, device actuation or physical experiment. |
| Release | Draft review only; merge, tag, release, deployment and any later clinical research require separate approvals and appropriate independent validation. |

The evidence establishes a governed offline agentic research workflow:
a separately supervised evaluator records agreement, disagreement,
uncertainty or execution failures without intervening in original commands.
It does not establish autonomous clinical agency or general intelligence.
