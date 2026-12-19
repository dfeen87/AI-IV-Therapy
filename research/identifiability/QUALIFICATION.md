# Hosted qualification — research Phases 1–2

## Provenance

- Source checkpoint: `d36bd7a618ab4eeba2202da12bb6f5864832f7ff`.
- Hosted PR [research workflow run 2](https://github.com/dfeen87/AI-IV-Therapy/actions/runs/50432631577), job 155609616194.
- Observed successful independent reference, C++ exact tests, cross-language comparisons, and ASan/UBSan execution.
- The two committed JSON files are parsed directly from the successful job's emitted observed JSON logs and formatted for review. The reference embeds its Python source SHA-256; the engine is anchored to the source checkpoint above. Strict replay verifies both snapshots on all subsequent qualifying changes. The bootstrap step is removed.
- Source recovery after executor loss means the hosted checkpoint, not inaccessible scratch bytes, is the authoritative evidence.

## Observed results

| Evidence | Observed |
| --- | --- |
| Exact checks | 198 across 33 audit cases |
| Cross-language exact comparisons | 14 |
| Sanitizer execution | passed (same checks) |
| Linear continuum gain ratio | 3 |
| Independently restricted gain ratio | 11/7 |
| Exact saturable hidden ratio | 12 |
| Restoring slope collapse | 16 |
| Slow time-constant ratio | 14.7284161474 |
| Maximum equivalent observed waveform gap (numerical) | 2.8421709e-14 |
| Maximum foil relative waveform gap (declared 24-unit horizon) | 28.4494% |
| Lower synthetic alternative | 239/2000 detections; 20/2000 null false positives |
| Intermediate synthetic alternative | 1995/2000 detections; 16/2000 null false positives |

The statistical evidence uses a newly specified independent protocol and does not claim the exact rates of the original article. Wilson intervals, seeds and denominators are in the observed JSON. All data and inputs are synthetic, with no clinical or actuator interpretation.

## Baseline reconciliation — December 19, 2026

Historical [strict research run 4](https://github.com/dfeen87/AI-IV-Therapy/actions/runs/50432740146) successfully replayed committed evidence at `524ceeea532506065a69769e597546d702531c41`. The contemporaneous full repository [CI run 113](https://github.com/dfeen87/AI-IV-Therapy/actions/runs/50432740198) failed its optional neural-estimator loading step, as did parent [CI run 109](https://github.com/dfeen87/AI-IV-Therapy/actions/runs/50429980830). These records remain historical evidence, not passes.

The corrective parent PR #26 subsequently qualified `802215e23d2aec46d435af6937ca6274261f8c4b` in [push run 114](https://github.com/dfeen87/AI-IV-Therapy/actions/runs/50506101047) and [PR run 115](https://github.com/dfeen87/AI-IV-Therapy/actions/runs/50506104599), with both repository jobs passing in the pinned compatibility environment. The parent preserves raw validity, confines the neural surrogate to its actual training support, and qualifies its full-reference fallback. The derived missing-input obstruction in that parent is a separate synthetic feature-projection theorem; it is not a new result of the compartment-model experiments in this directory.

The research and corrective file sets were disjoint relative to their common ancestor. A non-destructive base synchronization preserves the original research commits and the corrective parent commit. All 14 prior research blobs and 26 changed parent blobs were matched to their respective exact GitHub checkpoints before constructing the combined workspace. Only this qualification record and the research README are updated; all 12 other research blobs, including the workflow, executable implementations, tests and evidence snapshots, remain byte-identical. In particular:

| Committed evidence | Git blob SHA-1 |
| --- | --- |
| reference_evidence.json | 7b19492d35083ddeaccf8ffeee07e333d2f79b92 |
| engine_evidence.json | 5d79a385e2ab0b8021620585c267bdd079c67b49 |

Fresh combined local replay (Apple Clang 21.0.0, Python 3.14.6) observed:
- 14 deterministic baseline test groups, including 40 malformed raw observations; standard binary built.
- 198 exact checks across 33 research audit cases and 14 independent Python/C++ comparisons.
- Strict committed-evidence match: exact engine JSON and reference data with the declared numerical tolerance.
- ASan/UBSan replay passed the same exact checks.

The corrected baseline remains separate from the research engine: no build, data or command path is introduced by the research changes. The current combined hosted standard, neural and dedicated research jobs must all pass on the synchronized head; the previous green research-only run could not establish this on its own. Job conclusions and observed replay results will be recorded in the PR review record.

## Residual obligations and Phase 3 entry boundary

These results are bounded mathematical/software evidence, not a deployment qualification. No patient data, command changes, shadow adapter, active experiment, controller integration or clinical claims. No release authorization.

A later simulation-only shadow adapter would require an explicit comparison contract: snapshot identity and provenance, compatible variable/model semantics and units, treatment of missing/invalid observations, provenance of any exact transfer signature or externally qualified kernel/prior, and the declared completeness assumptions for a finite catalogue. Without a qualified mapping between the original volume simulation and the separate amount-based model, comparisons must be marked not comparable or UNKNOWN, not interpreted as physical disagreement or safety.

Any parser must handle invalid or out-of-range rational construction before invoking the engine. Shadow records must retain scope, assumptions, causes and witnesses without modifying the original simulated command or the baseline state/history. Current isolation is not proof of future adapter noninterference; that property must be tested under disagreement, failure, timeout, invalid input and logging/resource faults before any shadow integration is accepted.
