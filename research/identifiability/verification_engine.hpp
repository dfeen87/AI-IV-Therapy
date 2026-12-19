#pragma once
// Copyright (c) Don Michael Feeney Jr. -- MIT License.
// Isolated synthetic-model research. No dependency on AI-IV controller types.
#include "exact_rational.hpp"
#include <optional>
#include <string>
#include <variant>
#include <vector>
namespace ai_iv::identifiability {
struct Interval{
    Rational lo,hi;
    bool valid()const{return lo<=hi;}
    bool contains(Rational v)const{return valid()&&lo<=v&&v<=hi;}
    bool contains(const Interval&v)const{return v.valid()&&contains(v.lo)&&contains(v.hi);}
};
struct TransferSignature{
    Rational b,a_plus_b,determinant;
    bool operator==(const TransferSignature&o)const{return b==o.b&&a_plus_b==o.a_plus_b&&determinant==o.determinant;}
};
struct LinearRates{Rational k10,k21,k12,k20;};
struct SaturableRates{Rational k21,k12,capacity,half_saturation;};
using ModelParameters=std::variant<LinearRates,SaturableRates>;
struct Model{std::string id;ModelParameters parameters;};
struct Equilibrium{Rational observed,hidden;};
enum class Channel{Observed,Hidden};
enum class Gate{Green,Amber,Red,Unknown};
enum class Scope{ExactLinearFamily,DeclaredFiniteCatalog,ConditionalLinearKernel};
enum class Reason{Enclosed,ConditionalKernelEnclosed,StructuralNoCommonConstantDrive,
    CandidateCounterexample,EquivalentPairDisagreement,NoFiniteEquilibriumWitness,
    SuppliedObservationSeparatesOutcomes,IncompleteCatalog,EmptyModelSet,
    InvalidQuery,ArithmeticDomainExceeded,KernelBoundNotEnough,UnqualifiedKernel};
// Explicit synthetic steady-state evidence, NOT arbitrary finite-time samples.
struct EquilibriumObservation{Rational drive;Channel channel;Interval observed_amount;};
// Caller-supplied hypothetical observation. Never generated or executed.
struct AlternativeObservation{Rational drive;Channel channel;Rational absolute_error;};
struct LinearQuery{TransferSignature signature;std::optional<Interval> independent_k10_prior;
    Rational candidate_drive;Interval target;};
struct CatalogQuery{
    std::vector<Model> models;
    // The supplied finite mathematical scope, never physiological completeness.
    bool declared_closed=false;
    std::vector<EquilibriumObservation> observations;
    Rational candidate_drive;Interval target;std::optional<AlternativeObservation> alternative;
};
struct KernelQuery{
    TransferSignature signature;std::optional<Interval> independent_k10_prior;
    Interval common_nonnegative_kernel;
    // External conditional assertion; the engine cannot verify provenance.
    bool externally_qualified=false;Interval target;
};
struct MemberEvidence{std::string id;std::optional<Equilibrium> candidate_equilibrium;bool target_satisfied=false;};
struct AuditResult{
    Gate gate=Gate::Unknown;Reason reason=Reason::InvalidQuery;
    Scope scope=Scope::DeclaredFiniteCatalog;
    std::optional<Interval> hidden_enclosure,k21_interval;
    std::optional<Rational> structural_gain_ratio;
    bool proven_no_common_constant_drive=false,conditional_on_external_kernel=false;
    std::vector<MemberEvidence> compatible_members;
    std::vector<std::string> witness_ids;
    // No command, schedule, actuation, or authorization field.
};
TransferSignature transfer_signature(const LinearRates&);
std::optional<Equilibrium> equilibrium(const ModelParameters&,Rational);
AuditResult audit_exact_linear(const LinearQuery&);
AuditResult audit_finite_catalog(const CatalogQuery&);
AuditResult audit_conditional_linear_kernel(const KernelQuery&);
const char* name(Gate);const char* name(Reason);const char* name(Scope);
}
