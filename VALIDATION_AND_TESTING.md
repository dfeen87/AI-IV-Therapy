# Validation and Testing

**AI-Optimized Intravenous Therapy Control System — v5.2.0 release scope**

The v5.1.0 baseline and measured results retain their original scope. For the separate offline research evidence included in v5.2.0, see the [identifiability qualification](research/identifiability/QUALIFICATION.md) and [shadow qualification](research/shadow/STAGE5.md).
**Status:** Simulation-only research reference  
**Language:** C++17  

> **Important:** This document applies to a pre-clinical research system. It does not constitute
> clinical validation, regulatory evidence, or a claim of medical device approval.

---

## Table of Contents

1. [Purpose](#1-purpose)
2. [System Under Test](#2-system-under-test)
3. [Build Verification](#3-build-verification)
4. [Test Suite](#4-test-suite)
   - 4.1 [SafetyMonitor Tests](#41-safetymonitor-tests)
   - 4.2 [StateEstimator Tests](#42-stateestimator-tests)
   - 4.3 [Neural Estimator Tests](#43-neural-estimator-tests)
5. [Test Results Summary](#5-test-results-summary)
6. [Safety Invariant Analysis](#6-safety-invariant-analysis)
7. [Configuration Constants and Bounds](#7-configuration-constants-and-bounds)
8. [Failure Mode Analysis](#8-failure-mode-analysis)
9. [Known Gaps and Limitations](#9-known-gaps-and-limitations)
10. [Path to Clinical Validation](#10-path-to-clinical-validation)

---

## 1. Purpose

This document provides a structured analysis, test documentation, and validation summary for the
AI-Optimized Intravenous Therapy Control System. It covers:

- Build verification across all supported targets
- Documented test cases with expected and actual results
- Safety invariant verification
- Configuration constant review
- Honest assessment of coverage gaps

This document is designed to:

- Support research review and collaboration
- Enable safety-critical code inspection
- Provide a transparent baseline for future regulatory work

---

## 2. System Under Test

### Module Inventory

| Module | Source File(s) | Role |
|---|---|---|
| `StateEstimator` | `src/StateEstimator.cpp` / `.hpp` | Signal fusion, coherence scoring, energy proxy, cardiac reserve, risk scoring |
| `AdaptiveController` | `src/AdaptiveController.cpp` / `.hpp` | Demand modeling, coherence modulation, cardiac limiting, predictive boost |
| `SafetyMonitor` | `src/SafetyMonitor.cpp` / `.hpp` | Volume limits, cardiac load, rate-of-change, emergency overrides |
| `SystemLogger` | `src/SystemLogger.cpp` / `.hpp` | Structured NDJSON alert events, telemetry CSV, control CSV |
| `NeuralStateEstimator` | `src/NeuralStateEstimator.hpp` | 241-parameter feedforward network (optional, `frugally-deep`) |
| `SimulationEngine` | `src/simulation_engine.cpp` / `.hpp` | Parameterized physiological scenario driver |
| `RestApiServer` | `src/rest_api_server.cpp` / `.hpp` | Read-only HTTP API (optional, `-DENABLE_REST_API`) |

### Data Contracts

All inter-module data is exchanged through stable types defined in `src/iv_system_types.hpp`:

| Type | Purpose |
|---|---|
| `Telemetry` | Raw sensor snapshot (hydration, HR, SpO₂, temp, lactate, fatigue, signal quality) |
| `PatientProfile` | Static patient parameters (weight, age, conditions, safety limits) |
| `PatientState` | Derived physiological state (coherence, energy proxy, cardiac reserve, risk score) |
| `ControlOutput` | Infusion command with confidence and rationale string |
| `AlertEvent` | Structured NDJSON alert with severity, code, source, message |

### Centralized Configuration

Shared configuration constants are defined in `src/config_defaults.hpp`; some estimator and controller heuristics remain inline. These are synthetic research parameters, not validated treatment parameters.

---

## 3. Build Verification

### Targets

| Target | Command | Description |
|---|---|---|
| Core binary | `make all` | Standard build, strict warnings |
| Test binaries | `make test` | Compiles and runs `test_safety_monitor` + `test_state_estimator` |
| Neural-enabled binary | `make neural` | Requires `libfdeep-dev`, `libeigen3-dev` |
| Neural tests | `make test_all` | Includes `test_neural_estimator` |
| Clean | `make clean` | Removes all build artifacts |

### Compiler Flags

```
g++ -std=c++17 -O2 -Wall -Wextra -pthread
```

The standard target was built locally using these flags. CI also enables `-Wpedantic` for core build targets.

### Build Results (corrective PR local verification)

| Target | Result |
|---|---|
| `make all` | ✅ Pass — zero warnings |
| `make test` | ✅ Pass — 12 deterministic regression cases |
| `make neural` | Not rerun locally; requires optional `libfdeep-dev` / `libeigen3-dev` packages |

---

## 4. Test Suite

Tests are located in the `tests/` directory and compiled via `make test` or `make test_all`.
Each test binary exits with code `0` on success and calls `exit(1)` on any assertion failure,
making failures unambiguous in CI.

### 4.1 SafetyMonitor Tests

**File:** `tests/test_safety_monitor.cpp`  
**Binary:** `./test_safety_monitor`

#### Test: `test_volume_limit`

Verifies that the `SafetyMonitor` reduces `max_allowed_rate` and emits a `VOLUME_LIMIT_APPROACH`
warning when cumulative infused volume exceeds 90% of the configured synthetic accounting budget.

| Parameter | Value |
|---|---|
| Patient weight | 70 kg |
| Cardiac condition | false |
| Renal impairment | false |
| Max safe infusion rate | 1.5 ml/min |
| Synthetic accounting budget | 70 × 35 = 2450 ml |
| 90% warning threshold | 2205 ml |
| Pre-loaded volume | 2300 ml (via `update_volume(100.0, 23.0)`) |

**Expected behaviour:**
- `max_allowed_rate` reduced to ≤ 0.3 ml/min
- `warnings` string contains `VOLUME_LIMIT_APPROACH`

**Result:** ✅ Pass

---

#### Test: `test_cardiac_reserve`

Verifies that the `SafetyMonitor` reduces `max_allowed_rate` and emits a `LOW_CARDIAC_RESERVE`
warning when the patient's cardiac reserve falls below the minimum threshold (`0.2`).

| Parameter | Value |
|---|---|
| Patient weight | 70 kg |
| Cardiac condition | false |
| Max safe infusion rate | 1.5 ml/min |
| Injected cardiac reserve | 0.1 (critically low) |

**Expected behaviour:**
- `max_allowed_rate` reduced to ≤ 0.5 ml/min
- `warnings` string contains `LOW_CARDIAC_RESERVE`

**Result:** ✅ Pass

---

### 4.2 StateEstimator Tests

**File:** `tests/test_state_estimator.cpp`  
**Binary:** `./test_state_estimator`

#### Test: `test_estimate_basic`

Verifies that `StateEstimator::estimate` correctly passes through hydration and heart rate from
a telemetry snapshot, and that the uncertainty estimate is reasonable for a healthy, high
signal-quality input.

| Input | Value |
|---|---|
| `hydration_pct` | 80.0 % |
| `heart_rate_bpm` | 75.0 bpm |
| `temp_celsius` | 37.0 °C |
| `spo2_pct` | 98.0 % |
| `signal_quality` | 1.0 (perfect) |
| Patient weight | 70 kg |
| Baseline HR | 70 bpm |

**Expected behaviour:**
- `state.hydration_pct` within 0.1 of 80.0
- `state.heart_rate_bpm` equals 75.0
- `state.uncertainty` < 0.5 (low uncertainty under perfect signal quality)

**Result:** ✅ Pass

---

### 4.3 Neural Estimator Tests

**File:** `tests/test_neural_estimator.cpp`  
**Binary:** `./test_neural_estimator`  
**Requires:** `-DENABLE_NEURAL_ESTIMATOR`, `libfdeep-dev`, `libeigen3-dev`,  
`models/sensor_fusion_fdeep.json`

The optional 241-parameter feedforward neural model is a surrogate of the
synthetic rule restricted to blood-loss index zero and the sampled support.
It is not an estimator of the full reference on all possible inputs.

- Verified importer loading and the existing high/low synthetic-score checks.
- Three legacy spot-check inputs compared to an independently evaluated exact
  formula; MAE must be below 0.08 (no approximate hardcoded reference values).
- Independent 900-point reference grid: observed mean absolute error below
  0.05 required; maximum error reported separately, not described as bounded
  by the mean threshold.
- Runtime qualification: restricted-domain inference, full-rule fallback for
  omitted-index and support violations, exact omitted-term contrast,
  mixed-source prediction rejection, fresh-history recovery and malformed input.
- Python training validation and independent seed-17071 held-out evaluation
  (2,000 points each) both must achieve MAE below 0.05 before model export.

The manual exporter targets fdeep 0.15.21; the neural CI selects Ubuntu 24.04
and that package version rather than the incompatible latest environment.
Its initial old and failed new results are preserved separately. See
[follow-up qualification](docs/PR26_FOLLOWUP_QUALIFICATION.md).

The standard `make test` target covers deterministic non-neural tests;
`make test_all` additionally compiles all neural test translation units with
the neural flag and requires the compatible runtime/model.
---

## 5. Test Results Summary

Local verification of the corrective changes using `make -j4 test all`:

| Deterministic test | Qualification |
|---|---|
| `test_volume_limit` | Existing approach throttle and warning |
| `test_cardiac_reserve` | Existing modeled reserve cap |
| `test_symmetric_slew_and_status` | Upward and downward bounds, unchanged request status, no evaluation-side accounting mutation |
| `test_hard_ceiling_preempts_slew` | Incompatible lower slew and hard ceiling; conflict is reported |
| `test_absolute_volume_budget_and_nominal_minimum` | Partial budget, sub-nominal result, exhaustion, recorded overshoot and explicit reset |
| `test_invalid_input_and_profile_bounds` | Invalid time, request/state/accounting and global/profile ceiling edge cases |
| `test_controller_uses_approved_interval` | Controller uses the selected command and reports override/abstention |
| `test_estimate_basic` | Synthetic state pass-through and heuristic uncertainty |
| `test_invalid_weight_remains_finite` | Invalid numerical inputs remain explicitly unqualified |
| `test_prediction_uses_elapsed_minutes` | Synthetic 5 Hz observation window, zero/negative horizon |
| `test_irregular_timestamps` | Independent elapsed-minute hydration/energy prediction reference |
| `test_unordered_timestamps_are_rejected` | Duplicate/reversed observations and later recovery |

The original 12 deterministic test groups passed locally. The follow-up adds
two groups: source-invalidity and recovery checks (40 malformed raw cases),
and neural-domain/omitted-term checks. All 14 deterministic groups passed
locally. The optional neural path must pass current hosted CI independently.
Passing cases do not establish a universal proof or medical safety.

---

## 6. Modeled Command Constraint Analysis

### Maximum, volume budget and nominal target

For a finite valid simulation request, let `U` be the minimum of the configured
upper ceiling, profile ceiling, applicable modeled risk/cardiac caps, approach
throttle, and the remaining synthetic accounting budget divided by the requested
positive interval duration. The monitor also intersects `U` with the upward
per-cycle slew bound if a prior recorded rate exists. The controller requests a
nominal minimum, but neither this preference nor the legacy emergency-minimum
constants may increase a hard ceiling. Zero and sub-nominal modeled outputs are
possible and are not clinical recommendations.

The accounting epoch has no automatic rolling 24-hour semantics.
`update_volume` records actual supplied simulated volume, including external
overshoot. An invalid accounting update latches invalidity until an explicit
reset. Exhaustion precludes positive output. These properties rely on accurate
recording, finite values and ordinary floating-point tolerance.

### Symmetric rate change and precedence

If a prior recorded simulated rate exists, the feasible slew interval is its
plus/minus configured per-cycle step, intersected with nonnegative rates. If the
lower slew bound exceeds the hard ceiling, it is explicitly preempted and
`RATE_CHANGE_PREEMPTED` is emitted. No slew rule can raise a hard cap.
Otherwise the request is projected onto the resulting interval. The resulting
`approved_rate` is used directly by `AdaptiveController::decide`, along with
`passed` (unchanged request without a slew conflict) and warnings. A slew bound
does not prove global non-oscillation or closed-loop stability.

### Invalid simulation inputs and prediction

The monitor rejects selected nonfinite values, invalid/zero intervals, invalid
profile ceilings or accounting state with a zero simulated output and
`INVALID_SIMULATION_INPUT`; this is abstention within this software model,
not a clinically safe cessation policy. A five-sample prediction requires
strictly increasing monotonic timestamps; elapsed time is expressed in minutes.
No forecast is supplied for an invalid time base or negative horizon.
The default demo uses a logical simulation clock rather than scheduler jitter.

### Reproducibility and confidence

Reproducibility requires the complete time-stamped history, configuration,
prior recorded rates/cumulative volume and optional model identity, rather than
a single telemetry snapshot. Coherence and uncertainty are heuristic proxy
scores. The Precision Spine modifies selected estimates on fallback; neither
a score nor the returned state proves sensor validity, model identifiability,
physiological safety or hidden-state control.

## 7. Configuration Constants and Bounds

All constants are centralised in `src/config_defaults.hpp`.

### Control Timing

| Constant | Value | Description |
|---|---|---|
| `CONTROL_FREQUENCY_HZ` | 5 | Control loop rate |
| `CONTROL_PERIOD_SEC` | 0.2 s | Period between control ticks |

### Infusion Rate Bounds

| Constant | Value | Description |
|---|---|---|
| `MIN_INFUSION_RATE_ML_MIN` | 0.1 ml/min | Nominal synthetic target; never overrides a hard ceiling |
| `MAX_INFUSION_RATE_ML_MIN` | 1.5 ml/min | Hard upper bound |

### Risk Thresholds

| Constant | Value | Description |
|---|---|---|
| `LOW_RISK_MAX` | 0.3 | Risk scores ≤ 0.3 are low-risk |
| `MODERATE_RISK_MAX` | 0.6 | Risk scores ≤ 0.6 are moderate |
| `HIGH_RISK_THRESHOLD` | 0.75 | Risk scores > 0.75 trigger throttling |

### Cardiac Safety

| Constant | Value | Description |
|---|---|---|
| `MIN_CARDIAC_RESERVE` | 0.2 | Below this: `LOW_CARDIAC_RESERVE` warning |
| `CARDIAC_LIMIT_THRESHOLD` | 0.3 | Below this: controller applies sigmoid scaling |

### Rate-of-Change Safety

| Constant | Value | Description |
|---|---|---|
| `MAX_RATE_CHANGE_ML_MIN` | 0.3 ml/min | Maximum modeled step per cycle when compatible with hard ceilings |

### Volume Safety

| Constant | Value | Description |
|---|---|---|
| `DAILY_VOLUME_PER_KG_ML` | 35.0 ml/kg | Base cumulative budget for an explicitly managed accounting epoch |

### Prediction

| Constant | Value | Description |
|---|---|---|
| `PREDICTION_HORIZON_MIN` | 10 minutes | Look-ahead window |
| `UNCERTAINTY_GROWTH_PER_MIN` | 0.05 per minute | Heuristic uncertainty growth in predictions |

---

## 8. Failure Mode Analysis

### Sensor Noise or Degraded Signal Quality

**Behaviour:** `calculate_coherence` reduces `coherence_sigma`. `apply_coherence_modulation`
multiplies the desired rate by this value, reducing aggressiveness proportionally.

**Qualification:** Coherence scaling is a heuristic modifier of demand, not proof that every fallback or noisy input produces a conservative trajectory.

---

### Out-of-Range Heart Rate

**Behaviour:** HR outside 40–180 bpm halves the coherence score. If HR exceeds
`1.4 × baseline_hr_bpm`, `TACHYCARDIA_DETECTED` is raised and rate is capped at 0.4 ml/min.

**Result:** Two modeled modifiers/caps; no physiological protection claim.

---

### Low SpO₂

**Behaviour:** SpO₂ < 85% reduces coherence by 40%. SpO₂ < 90% reduces tissue efficiency in
the energy transfer calculation. SpO₂ < 95% reduces cardiac reserve via the reserve formula.

**Qualification:** The proxy terms change; no clinical outcome or conservative trajectory is established.

---

### Cumulative Volume Approaching Limit

**Behavior:** `update_volume` records synthetic delivery. The monitor retains the
approach throttle and also limits the command by the remaining budget for the
next interval. It reports exhaustion and never restores a nominal minimum over
that limit.

### Conflicting Cardiac or Other Modeled Caps

**Behavior:** A modeled hard ceiling can require a decrease larger than the
nominal per-cycle slew step. The monitor reports the empty intersection and
preempts the lower slew bound, rather than silently increasing the cap.

### Prediction Unavailable

**Behavior:** `predict_forward` requires five strictly time-ordered observations
and a nonnegative horizon. The controller skips its forecast-driven boost if
the prediction is unavailable. No claim of physiological safety follows.

## 9. Known Gaps and Limitations

The following residual gaps remain in the simulation-only codebase and constrain its qualification.

| Gap | Detail | Status |
|---|---|---|
| **Incomplete controller coverage** | The new integration-style regression verifies use of the monitor-selected interval; independent tests of every controller law and configuration remain outstanding. | Open |
| **`SystemLogger` has no unit tests** | NDJSON output format, escape logic, and file I/O are untested in isolation. | Deferred to v4.3 |
| **`RestApiServer` has no unit tests** | JSON serialisation and HTTP response formatting are untested. | Deferred to v4.3 |
| **`simulation_engine.cpp` not in Makefile** | The `SimulationEngine` compiles but has no test target and is not exercised by CI. | Known issue |
| **Input-domain validation incomplete** | `PatientProfile` has default initializers, but defaults are not a validated profile; not all estimator/PFA input domains or nonfinite propagation paths are qualified. | Open |
| **REST API lacks authentication and TLS** | The executable binds to loopback; it must not be exposed to untrusted networks. | Research-only |
| **REST API request handling** | Server/network timing and security behavior have not been comprehensively qualified. | Open |
| **Structural observability and hidden model uncertainty** | Single-state estimates and scalar confidence do not prove identifiability, hidden-state bounds or robustness under model mismatch. | Unqualified; separate research work |
| **Automatic rolling volume accounting** | The implemented budget is explicitly reset by the caller; no sliding-window ledger or real actuator reconciliation exists. | Open |
| **Whitepaper simulation results not reproducible from this repository** | The multi-patient statistical results cited in the whitepaper require a validated simulation harness not included in this repository. | Documented |

---

## 10. Path to Clinical Validation

This document does **not** constitute clinical validation. The following steps are required
before this system could be considered for regulated clinical use:

1. **Hardware-in-the-loop testing** with certified infusion pumps and sensors
2. **Formal hazard analysis** (e.g., FMEA, FTA) covering all failure modes
3. **Formal verification** of safety-critical invariants (e.g., via TLA+, CBMC, or Frama-C)
4. **Controlled clinical trials** with qualified medical oversight
5. **Regulatory assessment and applicable authorization**, determined with qualified regulatory expertise
6. **Medical-grade cybersecurity hardening** including authentication, TLS, and audit logging
7. **EHR and clinical workflow integration**
8. **Expanded test coverage** — at minimum, `AdaptiveController`, `SystemLogger`, and end-to-end
   simulation harness

This system is designed as a transparent, auditable research baseline that supports — but does
not replace — those processes.

---

© 2026 Don Michael Feeney Jr.  
Released under the MIT License (see LICENSE file)  
Research use only
