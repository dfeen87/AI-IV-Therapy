# Precision-Flow Architecture (PFA)

## Conceptual Overview
The Precision-Flow Architecture (PFA) marries deterministic, constraint-based validation with adaptive, biological-inspired dosing logic. It establishes a "machine-grade spine" that applies specified heuristics to synthetic signals before they reach the higher-level "circulatory system" of AI-IV-Therapy.

### Inspiration: CuraFrame
PFA draws direct conceptual inspiration from **CuraFrame**, a scientific reasoning framework designed for safety-first therapeutic candidate evaluation. Where CuraFrame acts as a falsification engine to enforce pharmacokinetic (PK) and pharmacodynamic (PD) constraints off-line, PFA operates in real-time, enforcing constraints dynamically against incoming telemetry data.

The core tenets adapted from CuraFrame include:
1. **Safety before speed**: Configured software constraints are distinct from adaptive demand; this does not establish physiological safety.
2. **Deterministic reasoning**: The transformations are deterministic given identical inputs and configuration.
3. **Explicit constraints**: Selected out-of-range and high-uncertainty states are flagged or transformed.
4. **No "surprise" behavior**: The controller receives the transformed single-state estimate; the transformation is not a model-identifiability test.

## Architecture

The PFA consists of three primary conceptual layers:

1. **Install-Bridge (Sensory Ingestion):**
   Validates raw telemetry before clamping or deriving scores. Invalid source
   observations yield an unqualified `PatientState`; fallback transforms cannot
   promote that validity or restore an invalid prediction window.
2. **Precision Spine (The Spine):**
   A deterministic routing layer with selected range and uncertainty checks. No physiological viability or structural identifiability guarantee is established.
3. **Adaptive Controller (The Circulatory System):**
   The simulated demand calculation based on a transformed estimate; modeled command caps are applied separately.

### The Precision Spine Module

The `precision_spine` module acts as the gatekeeper. The default demo routes its estimated state through this module before calling the controller; direct unit-test/extension calls may not do so.

#### Key Primitives

* **`TreatmentFlow`**:
  The semantic and numeric representation of treatment signals moving through the system. Defined as an `alignas(64)` struct, it ensures all routing operations use aligned, deterministic memory layouts.
* **`dose_route()`**:
  Deterministically routes treatment signals, performing baseline validation on constraints like hydration bounds.
* **`reject_noise()`**:
  Flags high uncertainty or selected out-of-range values and adjusts selected scores. This is not comprehensive sensor validation.
* **`fallback_floor()`**:
  Applies configured score floors/caps for flagged or low-coherence states. It returns a single transformed estimate, without certifying the true hidden state or closed-loop stability.
* **`align_buffer()`**:
  Guarantees 64-byte alignment for buffers of `TreatmentFlow` objects, ensuring memory predictability and strict alignment for all deterministic flows.

## Operational Flow

```
[ Raw Telemetry ] -> StateEstimator -> [ Raw PatientState ]
                                              |
                                              v
                                   precision_spine::dose_route()
                                              |
                                              v
                                 precision_spine::reject_noise()
                                              |
                                              v
                                precision_spine::fallback_floor()
                                              |
                                              v
                                 [ Transformed PatientState ]
                                              |
                                              v
                                  AdaptiveController::decide()
                                              |
                                              v
                                      [ ControlOutput via SafetyMonitor ]
```

## Design boundary

The 64-byte alignment is a memory-layout property, not evidence of numerical
correctness or clinical safety. Range checks, coherence modifiers, and fallback
scores are heuristic and can change estimates without resolving the actual
underlying state. A fallback flag is not a physiological certificate. The
SafetyMonitor separately evaluates the simulated command under configured
interval and accounting constraints; see [validation scope](VALIDATION.md).
