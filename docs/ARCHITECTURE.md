# System Architecture — AI-Optimized Intravenous Therapy Control System

## Purpose of This Document

This document describes the architectural design, system boundaries, and control philosophy of the AI-Optimized Intravenous Therapy Control System.

It is intended to:
- Clarify how the system is structured and why
- Support research review and collaboration
- Enable safe future extension without architectural drift
- Separate validated behavior from exploratory components

This document does **not** define clinical deployment requirements or regulatory approval status.

---

## Architectural Design Principles

The system is designed around five core principles:

1. **Closed-Loop Control with Explicit Safety Separation**
2. **Physiological Interpretability Over Black-Box Optimization**
3. **Predictive, Not Reactive, Decision-Making**
4. **Graceful Degradation Under Uncertainty**
5. **Clear Boundaries Between Estimation, Control, and Actuation**

These principles guide all architectural decisions.

---

## High-Level System Decomposition

The system is composed of five primary subsystems:

[ Simulated Sensors ]
↓
[ State Estimator / Precision Spine ]
↓
[ Predictive Model ]
↓
[ Adaptive Controller ]
↓
[ Safety Monitor ]
↓
[ Simulation Output and Accounting — no hardware actuation ]


The modules have separate source interfaces and can be tested independently; complete system isolation and clinical validation are not established.

---

## 1. Sensor Interface Layer

### Role
The sensor layer represents the ingestion boundary for physiological data.

### Inputs (synthetic demo)
- Hydration percentage
- Heart rate
- Oxygen saturation (SpO₂)
- Core temperature
- Lactate concentration
- Fatigue index
- Blood loss proxy

### Design Notes
- Sensor values are treated as **noisy, imperfect estimates**
- No single sensor is trusted in isolation
- Future hardware integration is explicitly deferred

---

## 2. State Estimation Layer

### Role
Transforms raw sensor signals into a coherent physiological state estimate.

### Responsibilities
- Signal coherence validation
- Nonlinear normalization and scaling
- Composite metric construction
- Cardiac reserve estimation
- Energy transfer proxy calculation

### Design Rationale
This layer exists to:
- Prevent control logic from operating directly on raw data
- Preserve interpretability of derived variables
- Enable probabilistic extensions (e.g., Kalman filtering)

The estimator is intentionally deterministic in v0.1–v0.2 to support traceability.

---

## 3. Predictive Modeling Layer

### Role
Projects short-horizon physiological trajectories.

### Characteristics
- Rolling-window trend analysis
- Minute-based horizon computed from the elapsed time between strictly ordered observations
- Clamped selected proxy extrapolation; invalid time bases yield no forecast
- Heuristic uncertainty growth, not a calibrated or certified uncertainty enclosure

### Key Insight
Prediction is used to **shape control behavior**, not to maximize performance.
A forecast can affect simulated demand, but prediction accuracy and clinical consequences are not qualified.

---

## 4. Adaptive Control Layer

### Role
Computes the desired infusion rate based on estimated and predicted state.

### Control Inputs
- Hydration deficit
- Energy gap
- Metabolic load
- Risk amplification factor
- Signal coherence
- Cardiac reserve feedback

### Control Philosophy
The controller is:
- **Risk-amplifying**, not risk-seeking
- Rate-change constrained where compatible with hard ceilings
- Designed to examine synthetic proxy dynamics, not certified physiological stability
- Explicitly bounded

The default build uses a deterministic rule-based control law.  When compiled
with `-DENABLE_NEURAL_ESTIMATOR`, the optional network is eligible only inside
the declared five-feature training support with omitted blood-loss index
exactly zero. The full deterministic reference remains the source for other
valid observations. The score source is recorded and mixed-source forecast
windows are rejected. Raw validity is established before transformations, is
not restored by clamping, and clears the forecast window on rejection.
End-to-end ML policy optimisation is not yet implemented.

---

## 5. Safety Monitor Layer

### Role
Acts as an independent enforcement layer that may override control output.

### Safety Constraints
- Maximum infusion rate
- Rate-of-change limits
- Cardiac reserve protection
- Remaining explicitly managed cumulative-volume budget over each proposed interval
- Explicit conflict flags and simulated abstention; no minimum-rate exception to hard ceilings

### Architectural Rule
> The default C++ controller calls the monitor and consumes its selected simulated command. Other integrations and configurations have not been qualified.

This separation is intentional and non-negotiable.

---

## Simulation Output Boundary

The executable records software commands and updates synthetic accounting. It
has no implemented physical pump interface, measured-delivery feedback, or
real-time actuation guarantee. Zero output on an invalid input or exhausted
budget denotes an abstention within the simulation; it is not a clinical
emergency policy. See [validation scope](VALIDATION.md).

---

## Visualization & Dashboard Layer

### Purpose
The dashboard is a **research visualization tool**, not a clinical UI.

It exists to:
- Expose internal system state
- Demonstrate control behavior
- Support debugging and explanation
- Align visual outputs with mathematical variables

The dashboard mirrors the internal architecture rather than abstracting it.

---

## Auditability & Traceability

All control decisions are designed to be:
- Logged
- Reconstructable
- Interpretable

This is a prerequisite for:
- Research validation
- Clinical translation
- Regulatory reasoning

---

## Non-Goals (Explicit)

The following are **intentionally excluded** at this stage:
- Autonomous clinical decision authority
- End-to-end machine learning control
- Real patient data ingestion
- Regulatory compliance claims

Excluding these is a design decision, not a limitation.

---

## Future Architectural Extensions

Planned extensions that fit within this architecture:
- Probabilistic state estimation
- Hardware abstraction layers
- Multi-patient simulation
- Learning-based tuning within safety envelopes
- Formal verification of safety constraints

The current architecture is designed to support these without restructuring.

---

## Summary

This system is architected as a **conservative, interpretable, safety-first control framework** intended for research into adaptive intravenous therapy.

Its structure prioritizes:
- Clarity over complexity
- Safety over performance
- Predictability over novelty

This foundation enables responsible evolution toward future clinical and extreme-environment applications.
