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

## Residual obligations

Strict committed-evidence hosted replay is required on the evidence-lock commit. The existing corrective parent PR's optional neural-estimator loading failure remains unresolved; research CI must not be used to obscure failed repository CI. These results are bounded mathematical/software evidence, not a deployment qualification. No patient data, command changes, shadow adapter, active experiment, controller integration or clinical claims. No release authorization.
