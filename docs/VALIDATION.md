# Validation Scope and Limitations

AI-Optimized Intravenous Therapy Control System — v5.2.0 release scope.

Historical results remain scoped to the v5.1.0 baseline where indicated. Separate offline evidence is documented in the [identifiability qualification](../research/identifiability/QUALIFICATION.md) and [shadow qualification](../research/shadow/STAGE5.md).

## Purpose

This document distinguishes **implemented simulation constraints**, **bounded
regression evidence**, and **unqualified research obligations**. The software
does not implement physical actuation and is not suitable for patient care.
The numerical parameters are synthetic research fixtures, not validated
physiological bounds, safe infusion rates, or treatment recommendations.

## Implemented scope

| Property | Implementation and qualification |
|---|---|
| Prediction time base | The last five observations must have strictly increasing monotonic timestamps. The slope uses their elapsed time in minutes, not the number of samples. Missing/unordered history yields no forecast. |
| Command interval | The monitor returns a selected, nonnegative synthetic command bounded above by the configured maximum, profile ceiling and applicable caps, for finite valid inputs. The controller uses that selected result rather than applying only an upper limit. |
| Rate of change | The prior recorded command defines a symmetric per-cycle slew interval. Hard ceilings take precedence if its lower bound is incompatible; the conflict is explicitly reported. There is no general monotonicity or stability proof. |
| Cumulative budget | The approach throttle is retained. The current interval is additionally bounded by the remaining modeled cumulative volume divided by its positive duration. No positive output is available when the budget is exhausted, including an already recorded overshoot. |
| Nominal minimum | A demand preference, not a guarantee or an exception to a hard ceiling. A simulated command below it (including zero) is possible. |
| Invalid input | Selected nonfinite/invalid command, state, timing, profile and accounting values cause the monitor to return zero simulated output and an invalid-input flag. This is a software abstention convention, not an assertion that stopping therapy is clinically safe. |
| Audit flags | The monitor reports whether the request was admitted unchanged without a slew conflict, the selected rate and warnings. These are not clinical authorization, physiological observability or certificates. |
| Replay | With the same full timestamped observation history, profile, model, prior command/accounting state, configuration and explicit intervals, the default control calculations are deterministic up to numerical/environment differences. Logs include wall-clock metadata. |

### Accounting boundary

The current code accounts for volumes over an explicitly managed epoch.
`reset_24h_counter()` resets the cumulative volume and invalid-accounting latch;
it does not implement a sliding 24-hour window or automatic daily reset.
The caller must accurately record actual simulated commands and durations.
External/preloaded overshoot is retained, not clamped out of the evidence.
The hard budget is an arithmetic constraint for evaluated and subsequently
recorded simulated intervals, subject to floating-point arithmetic; it is
not a guarantee about real fluid delivery. The nominal target never overrides it.

## Test and evidence boundary

The [CI workflow](../.github/workflows/ci.yml) defines a C++17 build, REST API
build, alert smoke test, deterministic SafetyMonitor/StateEstimator unit tests,
and a separate optional neural-estimator job. The deterministic tests cover the
prior volume-approach and cardiac-cap cases, profile cap, symmetric slew,
incompatible constraints, partial budget/exhaustion, invalid accounting/input,
controller selection, estimation, invalid weight and timestamp-based prediction.
See [Validation and Testing](../VALIDATION_AND_TESTING.md) for the test inventory.
A passing bounded test suite is not a universal proof.

The optional neural estimator learns the restricted synthetic reference with
omitted blood-loss index zero. Training validation and independently seeded
held-out MAE must each be below 0.05; the C++ tests separately compare exact
reference fixtures and a 900-point synthetic grid. These checks do not
validate physiological generalization or treatment outcomes. Invalid raw
inputs are checked before clamping and tested across 40 malformed fixtures.
See [follow-up qualification](PR26_FOLLOWUP_QUALIFICATION.md).
The historical whitepaper's larger simulation and clinical design projections
are not reproduced by the current demo or CI.

## Out of scope and residual risks

- Clinical benefit, efficacy, safety, appropriate treatment parameters or
  regulatory authorization.
- Real patients, sensors, hardware timing, hardware-in-the-loop and physical
  infusion pumps; the synthetic telemetry is not actuated patient response.
- Automatic rolling-window fluid accounting and accurate external
  measurement/actuation reconciliation.
- Robust model-set inference, structural identifiability, hidden tissue
  exposure, nonlinear drug clearance, and formal enclosures. The current
  single-state estimator and PFA heuristics do not establish these.
- Comprehensive input-domain validation, missing/infinite data propagation
  through every upstream transformation, calibrated confidence, formal
  closed-loop stability, or proof that fallback is clinically safe.
- Plugin/extension isolation across all configurations, comprehensive logging
  and network security tests, and real-time scheduling guarantees.
- REST is a local research interface without authentication or TLS; do not
  expose it to untrusted networks.

Before any regulated use, independent clinical and engineering review, a
qualified physiological model and data, hazard analysis, formal and hardware
verification, cybersecurity evaluation, clinical validation, and appropriate
regulatory authorization would be required as applicable. No such qualification
is claimed here.

© 2026 Don Michael Feeney Jr. — [MIT License](../LICENSE).
