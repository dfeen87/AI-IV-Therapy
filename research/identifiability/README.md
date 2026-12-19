# Identifiability research: Phases 1–2

Standalone, amount-based mathematical fixtures and verification software. **Research only:** no patient data, clinical targets, dosage recommendations, actual pumps, control commands, or device integration. This directory has no build or runtime dependency on the existing fluid-volume controller. The synthetic variables must not be relabeled as clinical measurements. This research PR introduces no controller changes; the corrective baseline is inherited separately from PR #26.

## Phase 1 — independent reference

Read [MATHEMATICAL_SPECIFICATION.md](MATHEMATICAL_SPECIFICATION.md) for assumptions, derivations and limitations. The Python standard-library reference derives exact rational evidence using independently implemented formulas; integrates declared synthetic dynamics with RK4, mass-balance and step-halving checks; and runs seeded held-out detector trials. It is a new, explicitly specified reconstruction, not a claim of exact replication of an undisclosed statistical protocol. Numerical checks are finite sampled evidence, not formal proofs of trajectory-wide safety.

## Phase 2 — verification engine

The exact C++17 engine is intentionally separate from the controller. Its output is an audit record, not an action, authorization, clinical safety judgment or recommendation. It supports an analytically characterized continuum of nondegenerate linear models; a caller-declared closed, finite model catalogue with exact steady-state observations; and conditional bounds based on an externally qualified nonnegative common kernel interval.

- GREEN: enclosure inside the synthetic target throughout the declared mathematical scope (conditional where explicitly indicated).
- AMBER: mixed outcomes are separable across every compatible good/bad pair by a *supplied hypothetical* additional observation, given the specified absolute error bound. No experiment is selected or undertaken.
- RED: an exact counterexample or structural obstruction, with witness identifiers and reason. A candidate counterexample is not an impossibility theorem about other candidates.
- UNKNOWN: invalid, empty or incomplete scope, arithmetic-domain exceedance, unqualified kernel, or insufficient enclosure. Empty compatibility sets never prove safety.

The independent prior is not inferred from the measured signal. The catalogue completeness flag and externally qualified kernel flag are explicit assumptions, not evidence of physiological validity. No finite equilibrium does not imply a quantified finite-time exposure. The engine uses exact nonnegative rational arithmetic within bounded reduced numerator/denominator range; exceeding the range reports UNKNOWN, not rounded acceptance. A finite catalogue must not be presented as the full continuum. AMBER does not make an alternative observation safe or feasible in the real world.

## Reproduction

From this directory, with Python 3, Make and a C++17 compiler:

    make evidence
    make sanitize
    make test

The evidence target executes both independent implementations and compares their exact outputs. The test target additionally checks committed reference evidence (explicit floating-point tolerance) and exact engine evidence from hosted replay. Sanitizers are complementary to, not a substitute for, mathematical qualification. No extra packages are required.

## Qualification and integration boundary

This source was recovered after the local development executor disconnected; it is not claimed byte-identical to the earlier locally exercised implementation. The recovered source passed the first hosted research replay (run 2); its observed evidence is now committed and strict replay is mandatory. See [QUALIFICATION.md](QUALIFICATION.md). The original repository-wide neural-estimator failure is preserved historically; the corrected parent checkpoint passed both hosted jobs under its pinned compatibility environment. The research source and committed evidence are preserved during baseline synchronization, and the combined repository and research jobs must qualify the synchronized head.

Phase 3 is intentionally out of scope. First establish an explicit simulation-domain comparison contract; if the volume and amount representations cannot be qualified as comparable, record UNKNOWN/not comparable. Any future shadow adapter must receive immutable copies, record disagreements and uncertainty, and demonstrate that existing commands and baseline state/history are unchanged whether the observer succeeds, fails, times out, or is unavailable. No shadow-to-command authority path or automatic probing. No merge, tag, version bump, release, or deployment is requested by these research phases.
