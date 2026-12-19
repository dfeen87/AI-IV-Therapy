# Corrective follow-up qualification (PR #26)

**Scope:** isolated synthetic simulation; no drug selection, actual dosing,
patient measurements, hardware connection, clinical validation, shadow
controller integration or release authorization.

## Failure evidence from the original corrective checkpoint

- Parent checkpoint: 72c9551cb31e7c75ef380f1744276393a4bb3e47.
- [Historical main CI run 107](https://github.com/dfeen87/AI-IV-Therapy/actions/runs/36356730452)
  passed with Ubuntu 24.04 and libfdeep-dev 0.15.21-1.
- [Corrective PR CI run 109](https://github.com/dfeen87/AI-IV-Therapy/actions/runs/50429980830)
  and [stacked research PR CI run 113](https://github.com/dfeen87/AI-IV-Therapy/actions/runs/50432740198)
  passed the standard build and smoke job but failed the optional model
  loader test with the nlohmann JSON missing-key assertion and exit 134.
  Both used Ubuntu 26.04 and libfdeep-dev 0.18.2-1. Training, export and
  compilation succeeded before the abort.
- The manually constructed exporter explicitly targets fdeep 0.15.21.
  Dependency drift is the working explanation; the specific missing JSON
  field was not isolated. Pin the previously successful importer package
  and log compiler, importer and Python package versions. Do not disable
  import verification or ignore test failure.

## Observation validity is independent of numerical representation

The pre-correction raw-nonfinite fixture compiled directly from the parent
checkpoint produced a finite estimated hydration, a valid routing flag, no
invalid-input warning, and a positive simulated output. Thus checking finite
derived fields after a clamp alone did not qualify the source.

The new numerical contract checks all ten core observation variables before
estimation or the derived vault subsystem. The percentage and index ranges
are declared synthetic representation bounds; nonnegative quantities are
checked for finiteness, and temperature is checked for finiteness only. Derived
vault metadata is not an estimator input. Estimator numerical profile and
prior-rate inputs are checked separately; this is not physiological validation.
Derived states carry an explicit input-valid flag (default unqualified).
A rejected sample clears both prediction histories, leaves the proxy unavailable,
and is never promoted to valid by the Precision Spine. The existing heuristic
noise/fallback behavior is separate from the irreversible source-validity
failure for that observation. The monitor independently rejects unchecked or
unqualified estimates and invalid derived ranges. Zero output is an abstention
convention in the simulation, not a real-world control recommendation.

Raw CSV logging retains the observation, including malformed values, while
read-only REST validity markers and null numeric fields avoid publishing
invalid JSON or presenting unqualified estimates as measurements.

## Missing-feature theorem for the existing synthetic score

Let z be the five neural input features and b the omitted index in [0,1].
The full reference formula contains the summand 0.25 exp(-3b), while its
remaining terms do not depend on b when z is fixed. Therefore

    F(z,0) - F(z,1) = 0.25 (1 - exp(-3)) = Delta.

For any deterministic f(z), the triangle inequality gives

    Delta <= |F(z,0)-f(z)| + |F(z,1)-f(z)|,

so max of these two absolute errors is at least Delta/2, approximately
0.118776616454. This is a feature-projection obstruction for this synthetic
formula, not a universal statement about neural networks or a physiological
identifiability result. Neither a low MAE in a restricted dataset nor a
separate risk-score pathway can recover the omitted dependence in this proxy.

Rather than expand the existing network or manufacture a proxy for b, the
runtime restricts neural evaluation to the declared training support
(hydration 30–100, HR 40–160, SpO2 80–100, lactate 0–12, fatigue 0–1, with
b exactly zero), all as synthetic variables. The full reference is used for
other numerically valid inputs or when neural inference is unavailable.
Unavailable/invalid source data is not given an estimator qualification.
Proxy provenance is explicit; predictions may not mix source types across
the five-observation window. No implication of physiological safety follows.

## Test additions and evidence obligation

- 40 malformed raw cases (30 nonfinite field/value combinations and 10 finite
  representation violations), including end-to-end validity, rejected history
  and recovery checks. Derived-range and unchecked-state tests added.
- Deterministic exact omitted-term contrast and out-of-support source tests.
- Neural import self-verification retained. Existing high/low score thresholds
  retained; the three spot-check targets are independently computed from the
  mathematical formula. New 900-point exact-reference grid requires mean
  absolute error below 0.05 and reports maximum error separately.
- Python training/validation and a separate 2,000-point held-out set (seed
  17071) require MAE below 0.05 before export, with explicit finite checks.
  These are empirical bounded-distribution checks, not worst-case guarantees.
- Neural CI pins Ubuntu 24.04/fdeep 0.15.21-1, selects Python 3.12 and pins the
  direct ML stack; transitive package and runner image versions are recorded,
  not claimed hermetic. Future importer modernization requires separate
  compatibility qualification.

Local deterministic verification passed 14 test groups. Fresh hosted
qualification of the exact corrective commit remains required; this document
does not assert a successful neural result in advance. Preserve prior failures.

