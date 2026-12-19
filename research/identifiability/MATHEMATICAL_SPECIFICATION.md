# Phase 1 — Mathematical specification and independent reference

## Scope and attribution

This reproduces selected **synthetic mathematical** examples described by Don
Michael Feeney Jr. in *Same Blood Samples, Different Stories Underneath:
What Marcel Krüger's Internal-Space Field Theory Taught Me About AI Safety in
IV Dosing* (December 18, 2026). The article credits Marcel Krüger's
*Helix–Light–Vortex Dynamic Internal-Space Field Theory* (v0.2.0) for motivating
the distinction between the observable response and the hidden realization.
Krüger's work is not an IV model or clinical endorsement.

All numerical quantities are synthetic amount/time fixtures, not a model of
a particular drug, patient, formulation, tissue volume, clinically safe
input, or treatment protocol. No actual input selection, actuation, or
clinical decision is produced. Do not map these amount-based equations onto
AI-IV's existing fluid-volume controller.

## Nondegenerate linear equivalence class (exact)

For nonnegative rates k10, k21, k12, k20 define a=k10+k21, b=k20+k12,
c=k12*k21, d=ab-c. Require a,b,c,d>0; zero initial hidden-state contribution
and matched zero-state inputs. The linear equations are

    x1' = -a x1 + k12 x2 + u
    x2' = k21 x1 - b x2

Eliminating x2 gives G1(s)=(s+b)/(s^2+(a+b)s+d). The denominator at s=-b
equals -c, so c>0 precludes cancellation. In this declared family equality
of normalized transfer functions identifies (b,a+b,d), equivalently (a,b,c),
but not the rates. This assumes the EXACT transfer function, not its
reconstruction from sparse or noisy data.

Let k=k21. The entire nonnegative realization family is

    c/b <= k <= a
    k10=a-k, k12=c/k, k20=b-c/k.

The endpoints and all interior points are admissible: substitution preserves
the invariants, while the two nonnegative elimination constraints give exactly
the displayed interval. With zero initial hidden state, x2(t;k)=k*J(t) where
J(t)=integral_0^t exp(-b(t-s))*x1(s) ds. For a nonnegative common observed
trajectory and J(t)>0 the hidden-state ratio is ab/c; at J(t)=0 both endpoints
are zero and the pointwise ratio is undefined. A valid externally established
bound on J over a window gives a conditional product enclosure.

For constant nonnegative abstract input q, x1=b*q/d and x2=k*q/d at equilibrium.
Write g-=k_min/d, g+=k_max/d. For target [L,U], the common constant-input
set is empty iff L*g+ > U*g-. Indeed the two constraints are q*g- >= L and
q*g+ <= U; equality is feasible. This is a **constant-input steady-state**
theorem, not impossibility for all transient policies, all nonlinear models,
or real treatment.

The signature (1,5/2,1) fixes k in [1/2,3/2] and ratio 3. A, M and B have
identical signatures; C has (7/10,11/5,119/200). An independently justified
interval k10 in [2/5,4/5] restricts k to [7/10,11/10], ratio 11/7. A prior
is a declared assumption/evidence input, not established by more samples of
the same observation.

## Saturable exchange model (exact equilibrium, local sensitivity)

With positive exchange rates and a hidden sink E(y)=V*y/(K+y), V,K>0, no
central elimination, mass balance at equilibrium gives E(y)=q. For 0<=q<V,

    y = K*q/(V-q)
    x = (q+k12*y)/k21
    dE/dy = V*K/(K+y)^2.

There is no finite equilibrium at or above q=V. For q>V total-state growth
is bounded below by (q-V)*t. At equality there is no constant excess lower
bound; do not conflate equality with constant zero-order growth. These are
mathematical state claims, not clinical outcome claims.

For fixture S, K=100, V=200/3, and exchange rates 3/2 and 1/3. Its origin
Jacobian matches linear B because V/K=2/3; this is **local linearization**,
not global equality or a generic nonlinear structural-identifiability
theorem. The exact comparison fixture has a hidden-equilibrium ratio 12,
observable ratio 2, restoring slope 1/24 and factor-16 reduction. The
Jacobian trace is -15/8 and determinant 1/16. Its slow eigenvalue is
(-15+sqrt(209))/16, giving time constant approximately 29.4568 and ratio
14.7284 against the linear time constant.

## Reference experiments and qualification

The standalone Python standard-library reference implements Fraction
algebra, a closed-form linear initial-stock solution, independently executed
classical RK4 with step halving and mass-balance checks, and separately seeded
synthetic Gaussian detection experiments. The waveform horizon is explicitly
24 model-time units sampled at 481 points. Tiny numerical differences are
observations, not the exact equivalence proof.

The detector uses the known linear null and five independent 5% relative
Gaussian samples, squared standardized residuals, 20,000 seeded calibration
trials at the empirical 99th percentile, and separate 2,000 held-out null and
alternative trials per scenario. Denominators and Wilson intervals are
recorded. The source article did not specify its original seed, full
waveform horizon or detector statistic. The independent waveform and
detector outcomes must be recorded as observed, not forced to 23% or the
article's reported 13.4% and 99.9%. Numerical trajectories and detection rates
are not certified transient enclosures, nor evidence of a safe experiment.

## Remaining obligations

Certified nonlinear transient enclosures; validation of any externally
declared kernel/prior; practical inference under parameter and noise-model
uncertainty; separately established model/channel mapping to the original
volume controller. No physiological completeness, medical safety, hidden
state control, or clinical validation is claimed.
