# AI-Optimized Intravenous Therapy Control System (AI-IV)

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
![Language: C++17](https://img.shields.io/badge/C%2B%2B-17-blue.svg)
![Status: Simulation research](https://img.shields.io/badge/Status-Simulation%20Research-orange.svg)
![Version](https://img.shields.io/badge/version-v5.2.0-blueviolet)

**Primary Language:** C++17  
**Supplementary Reference:** HTML / JavaScript (conceptual parity)  
**Release version:** v5.2.0 — Simulation-only research. See the [changelog](docs/CHANGELOG.md) for the simulation corrections and isolated identifiability and shadow research scope.

---

## Precision-Flow Architecture (PFA)

The system uses the **Precision-Flow Architecture (PFA)**, a 64-byte aligned routing structure with selected range checks, confidence heuristics, and fallback transformations before the simulated controller. Inspired by CuraFrame, this is an experimental signal-handling design, not a certificate of physiological viability or hidden-state observability.

For full details, see [docs/PFA_ARCHITECTURE.md](docs/PFA_ARCHITECTURE.md).

## Overview

This repository contains a **simulation-only research prototype** of an **AI-optimized, closed-loop intravenous (IV) therapy control system**.

AI-IV demonstrates how **synthetic telemetry**, **predictive state modeling**, **deterministic control**, and **configured constraints** may be composed into an inspectable software research architecture for:

- Critical care research
- Space and extreme-environment medicine
- Simulation and algorithm validation
- Future regulated medical device development

> **Important:**  
> This software is **not a clinical device**, is not clinically validated, and has no implemented pump actuation interface. Its parameters and commands are illustrative simulation quantities, not treatment recommendations. Do not use it to guide or automate patient care. It is released under the **MIT License**.

---

## Design Philosophy

AI-IV is built around four non-negotiable principles:

1. **Determinism First**  
   Control logic is designed for reproducibility from the same complete history; real-time deadlines have not been qualified.

2. **Safety Is Structural**  
   Safety constraints are embedded into the control architecture—not bolted on.

3. **Observability Without Coupling**  
   Monitoring, alerts, and instrumentation must never influence control decisions.

4. **Auditability by Construction**  
   The design records simulated decisions and selected constraints; the logs are not a formal safety certificate.

---

## Problem Statement

The research question is how an adaptive control architecture might represent evolving
synthetic physiological measurements, make model-dependent predictions, and apply
explicit software constraints. It does not establish that conventional therapy is
inadequate, that these proxy variables describe a particular patient, or that the
simulated controller improves clinical outcomes.

---

## Solution

AI-IV implements an **adaptive, closed-loop IV control framework** that:

- Estimates a single synthetic state from simulated multimodal telemetry
- Predicts near-term physiological trajectories
- Evaluates simulated fluid-volume commands against configured rate, slew and accounting constraints
- Evaluates heuristic metabolic and energy-transfer proxies (not validated clinical endpoints)
- Separates control logic from visualization, logging, and alerting

---

## Key Capabilities

### 1. Multi-Modal State Estimation

- Nonlinear hydration and energy-transfer modeling
- Exponential penalties for metabolic stress and lactate accumulation
- Cardiac reserve estimation with physiologically bounded limits
- Composite risk scoring (hydration, oxygenation, thermal load)
- Signal coherence checks to detect sensor degradation or noise

---

### 2. Predictive Control

- Forward state prediction from a five-observation window using elapsed monotonic minutes
- Rejection of duplicate or non-increasing timestamps and mixed proxy-source forecast windows; no predictive boost when a forecast is unavailable
- Raw synthetic telemetry is validated before any numerical clamping; invalid inputs remain unqualified, clear prediction history and cannot authorize a positive simulation output
- Clamped extrapolation of selected proxy variables, not certified physiological trajectories

---

### 3. Multi-Layer Safety System

- Configured nonnegative simulation output and an upper rate ceiling; nominal minimum is a demand preference only
- Cardiac reserve and risk-based caps on the simulated output
- Two-sided per-cycle rate-change limiting when feasible; hard ceilings take precedence over conflicting lower slew bounds
- Remaining cumulative-volume budget over the proposed interval, with explicit exhaustion and invalid-accounting abstention
- Accounting is per explicitly managed epoch, not a verified rolling 24-hour window

---

### 4. Adaptive Control Logic

- Risk-amplified demand modeling for acute conditions
- Coherence-modulated control gain under noisy telemetry
- Cardiovascular protection via reserve-aware feedback
- Per-cycle slew constraints, with explicitly reported hard-ceiling conflicts (no general stability or monotonicity claim)
- **Neural energy estimator** — 241-parameter feedforward network trained with TensorFlow/Keras,
  loaded at runtime via `frugally-deep` (enabled with `-DENABLE_NEURAL_ESTIMATOR`), restricted to the declared five-feature training support and blood-loss index zero

> **About the "AI" in this project:** the default build uses a deterministic rule-based
> nonlinear controller. Building with `-DENABLE_NEURAL_ESTIMATOR` swaps in a real trained
> neural network distilled from a restricted synthetic rule-based energy proxy, not trained or validated on patient outcomes. Valid inputs outside that support use the full reference rule; malformed inputs are unqualified. The selected proxy source is recorded. Larger ML enhancements (deep RL
> controller, CNN sensor fusion) are planned future work — see white paper Section 10.2.

---

### 5. Observability & Alarm Sync (v2.2.0)

- Structured, machine-ingestable **ALERT NDJSON events**
- Emitted into existing `*_system.log` streams (log-based ingestion)
- Stable alert schema (severity, code, source, message, timestamp)
- File-based alert emission; alerts are not controller inputs. File I/O timing is not qualified.
- Compatible with PagerDuty, Opsgenie, ELK, Datadog, etc.

> Alerts are **observational only** — they never influence control behavior.

---

### 6. Local REST API (Optional)

- HTTP API for local research monitoring and telemetry access
- JSON endpoints for status, telemetry, control state, and alerts
- Separate server thread and mutex-protected data; no zero-latency or timing guarantee
- Read-only design (GET endpoints only for safety)
- Loopback binding (127.0.0.1:8080) in the current executable; no authentication or TLS
- Historical data buffering (last 1000 telemetry samples)
- CORS-enabled for web dashboard integration

> Enabled with `-DENABLE_REST_API` compile flag. See [REST API Documentation](docs/REST_API.md).

---

## System Architecture

```
Simulated Sensors
(Hydration, HR, SpO₂, Temp, Lactate, Fatigue)
↓
State Estimator
  * Signal fusion & coherence checks
  * Nonlinear energy modeling
  * Cardiac reserve estimation
  * Risk scoring & prediction
↓
Precision Spine → Adaptive Controller
  * Risk-amplified demand modeling
  * Coherence-aware control gain
  * Predictive rate adjustment
↓
Safety Monitor
  * Volume limits
  * Cardiac load protection
  * Rate-of-change constraints
  * Explicit hard-ceiling conflicts / abstention
↓
Simulation Output & Accounting
  (No physical actuation)
```

---

## Installation & Compilation

### Prerequisites

- C++17-compatible compiler  
  - GCC ≥ 7  
  - Clang ≥ 5  
  - MSVC ≥ 2017  
- POSIX threads (`pthread`)

### Build

**Standard Build:**
```bash
git clone https://github.com/dfeen87/ai-iv-therapy.git
cd ai-iv-therapy
make all
./ai_iv
```

**Build with local REST API:**
```bash
g++ -std=c++17 -O2 -pthread -DENABLE_REST_API \
    src/adaptive_iv_therapy_control_system.cpp \
    src/rest_api_server.cpp src/SystemLogger.cpp src/SafetyMonitor.cpp \
    src/StateEstimator.cpp src/AdaptiveController.cpp src/precision_spine/PrecisionSpine.cpp \
    -o ai_iv
./ai_iv
```

When built with REST API support, the system exposes simulated telemetry, state, and control data locally via HTTP on port 8080. See [REST API Documentation](docs/REST_API.md) for details.

---

## Continuous Integration

The [CI workflow](.github/workflows/ci.yml) is configured to:

* Compile the core C++17 executable with warning flags and build the optional REST API.
* Build and run the alert/logging smoke-test variant.
* Build and run the deterministic SafetyMonitor and StateEstimator test binaries, including the timestamp, bidirectional slew, hard-cap precedence, and cumulative budget regressions.
* In a separate neural-estimator job, train/export the synthetic-rule model, compile its optional variant, and run its unit tests.

Run the standard tests with `make test`. These are source-level and bounded regression
checks, not comprehensive formal proofs, clinical evidence, or qualification of timing,
network security, hardware, or unknown internal physiological dynamics.
See [validation scope](docs/VALIDATION.md) and [test inventory](VALIDATION_AND_TESTING.md).

---

## Runtime Artifacts

AI-IV produces session logs and CSV artifacts. Complete histories, configuration and model inputs are required for replay; wall-clock log metadata and scheduling are not deterministic:

* `ai_iv_[timestamp]_system.log`
  System events, warnings, and structured ALERT lines

* `ai_iv_[timestamp]_telemetry.csv`
  Raw physiological telemetry

* `ai_iv_[timestamp]_control.csv`
  Infusion decisions and control rationale

---

## Simulation & Testing

The default demo uses a synthetic subject profile and sinusoidal telemetry; it is not a physiological closed-loop patient simulator.

Scenarios can be modified to emulate:

* Severe dehydration
* Hemorrhage
* Hypothermia
* Tachycardia or bradycardia
* Sensor degradation or dropout

The unit tests exercise selected configured bounds, rate-limiting behavior, cumulative budget boundaries, prediction timing, and invalid-input paths. The separate alert smoke test checks the NDJSON emission format. Listed scenarios are research directions, not evidence that the demo has tested them all.

---

## Research & Regulatory Status

**Current Status:**
Simulation-only research prototype. No medical-device authorization, safety or efficacy claim is made.

Clinical deployment would require:

* Appropriate regulatory assessment and authorization, as applicable
* Controlled clinical trials
* Integration with certified infusion pumps and sensors
* Medical-grade cybersecurity hardening
* EHR and clinical workflow integration

---

## Roadmap

* Bayesian / Kalman-based state estimation
* Controller tuning using ICU datasets
* Hardware abstraction for pump vendors
* BLE wearable sensor integration
* Multi-patient simulation
* Formal verification of safety invariants
* Optional real-time alert streaming (WebSocket) layer
* Regulatory documentation package

---

## Scientific Foundations

AI-IV builds on established work in:

* Closed-loop fluid resuscitation
* Predictive hemodynamic monitoring
* Wearable biosensor fusion
* Cellular energy transfer & ATP recovery
* Space medicine fluid balance research

All equations and control laws are documented inline for auditability.

---

## Contributing

AI-IV is an **open research platform**.

Contributions are welcome in:

* Control theory & ML
* Safety-critical systems
* Sensor & pump integration
* Simulation & validation
* Visualization & analysis tooling

---

## Acknowledgements

I would like to acknowledge **Microsoft Copilot**, **Anthropic Claude**, **Google Jules**, and **OpenAI ChatGPT** for their meaningful assistance in refining concepts, improving clarity, and strengthening the overall quality of this code.

---

## License

This project is licensed under the **MIT License**.

For full details, please see the [LICENSE](LICENSE) file or visit [MIT License](https://opensource.org/licenses/MIT).
