// Copyright (c) Don Michael Feeney Jr. -- MIT License.
#include "verification_engine.hpp"
#include <algorithm>
#include <set>
#include <stdexcept>
#include <type_traits>
namespace ai_iv::identifiability {
namespace {
const Rational zero(0);
struct Family{Rational determinant;Interval k21;};
AuditResult unknown(Scope s,Reason reason){AuditResult r;r.scope=s;r.reason=reason;return r;}
bool valid_channel(Channel c){return c==Channel::Observed||c==Channel::Hidden;}
Rational channel_amount(const Equilibrium&e,Channel c){
    if(!valid_channel(c))throw std::domain_error("invalid channel");
    return c==Channel::Observed?e.observed:e.hidden;
}
std::optional<Family> family(const TransferSignature&s,const std::optional<Interval>&prior){
    // c>0 prevents cancellation. Invalid/degenerate signatures are unknown.
    if(s.b==zero||s.a_plus_b<=s.b||s.determinant==zero)throw std::domain_error("invalid signature");
    const auto a=s.a_plus_b-s.b,ab=a*s.b;
    if(ab<=s.determinant)throw std::domain_error("degenerate signature");
    const auto c=ab-s.determinant;
    Interval k{c/s.b,a};
    if(prior){
        if(!prior->valid())throw std::domain_error("invalid independent prior");
        if(prior->lo>a)return std::nullopt;
        k.lo=std::max(k.lo,a-std::min(a,prior->hi));
        k.hi=std::min(k.hi,a-prior->lo);
    }
    if(!k.valid())return std::nullopt;
    return Family{s.determinant,k};
}
void validate(const ModelParameters&p){
    std::visit([](const auto&m){
        using T=std::decay_t<decltype(m)>;
        if constexpr(std::is_same_v<T,LinearRates>){(void)transfer_signature(m);}
        else if(m.k21==zero||m.k12==zero||m.capacity==zero||m.half_saturation==zero)
            throw std::domain_error("invalid saturable exchange model");
    },p);
}
bool equivalent_linear_pair(const Model&a,const Model&b){
    const auto*la=std::get_if<LinearRates>(&a.parameters);
    const auto*lb=std::get_if<LinearRates>(&b.parameters);
    return la&&lb&&transfer_signature(*la)==transfer_signature(*lb);
}
Rational distance(Rational a,Rational b){return a<b?b-a:a-b;}
}
TransferSignature transfer_signature(const LinearRates&m){
    const auto a=m.k10+m.k21,b=m.k20+m.k12,c=m.k21*m.k12,ab=a*b;
    if(a==zero||b==zero||c==zero||ab<=c)throw std::domain_error("nondegenerate stable linear model required");
    return {b,a+b,ab-c};
}
std::optional<Equilibrium> equilibrium(const ModelParameters&p,Rational drive){
    validate(p);
    return std::visit([&](const auto&m)->std::optional<Equilibrium>{
        using T=std::decay_t<decltype(m)>;
        if constexpr(std::is_same_v<T,LinearRates>){
            const auto s=transfer_signature(m);
            return Equilibrium{s.b*drive/s.determinant,m.k21*drive/s.determinant};
        }else{
            // No finite equilibrium at/above capacity, not a finite-time bound.
            if(drive>=m.capacity)return std::nullopt;
            const auto y=m.half_saturation*drive/(m.capacity-drive);
            return Equilibrium{(drive+m.k12*y)/m.k21,y};
        }
    },p);
}
AuditResult audit_exact_linear(const LinearQuery&q){
    constexpr auto scope=Scope::ExactLinearFamily;
    try{
        if(!q.target.valid())return unknown(scope,Reason::InvalidQuery);
        const auto f=family(q.signature,q.independent_k10_prior);
        if(!f)return unknown(scope,Reason::EmptyModelSet);
        AuditResult r;r.scope=scope;r.k21_interval=f->k21;
        const auto low=f->k21.lo/f->determinant,high=f->k21.hi/f->determinant;
        r.structural_gain_ratio=high/low;
        r.hidden_enclosure=Interval{q.candidate_drive*low,q.candidate_drive*high};
        // Exact constant-drive feasibility criterion; equality is feasible.
        r.proven_no_common_constant_drive=q.target.lo*high>q.target.hi*low;
        if(r.proven_no_common_constant_drive){
            r.gate=Gate::Red;r.reason=Reason::StructuralNoCommonConstantDrive;
            r.witness_ids={"linear_family_lower_endpoint","linear_family_upper_endpoint"};
        }else if(q.target.contains(*r.hidden_enclosure)){
            r.gate=Gate::Green;r.reason=Reason::Enclosed;
        }else{
            r.gate=Gate::Red;r.reason=Reason::CandidateCounterexample;
            if(r.hidden_enclosure->lo<q.target.lo)r.witness_ids.push_back("linear_family_lower_endpoint");
            if(r.hidden_enclosure->hi>q.target.hi)r.witness_ids.push_back("linear_family_upper_endpoint");
        }
        return r;
    }catch(const std::overflow_error&){return unknown(scope,Reason::ArithmeticDomainExceeded);}
    catch(const std::domain_error&){return unknown(scope,Reason::InvalidQuery);}
}
AuditResult audit_conditional_linear_kernel(const KernelQuery&q){
    constexpr auto scope=Scope::ConditionalLinearKernel;
    if(!q.externally_qualified)return unknown(scope,Reason::UnqualifiedKernel);
    try{
        if(!q.common_nonnegative_kernel.valid()||!q.target.valid())return unknown(scope,Reason::InvalidQuery);
        const auto f=family(q.signature,q.independent_k10_prior);
        if(!f)return unknown(scope,Reason::EmptyModelSet);
        AuditResult r;r.scope=scope;r.conditional_on_external_kernel=true;r.k21_interval=f->k21;
        r.structural_gain_ratio=f->k21.hi/f->k21.lo;
        r.hidden_enclosure=Interval{f->k21.lo*q.common_nonnegative_kernel.lo,f->k21.hi*q.common_nonnegative_kernel.hi};
        if(q.target.contains(*r.hidden_enclosure)){r.gate=Gate::Green;r.reason=Reason::ConditionalKernelEnclosed;}
        else{r.gate=Gate::Unknown;r.reason=Reason::KernelBoundNotEnough;}
        return r; // Failure of an overapproximation is not a counterexample.
    }catch(const std::overflow_error&){return unknown(scope,Reason::ArithmeticDomainExceeded);}
    catch(const std::domain_error&){return unknown(scope,Reason::InvalidQuery);}
}
AuditResult audit_finite_catalog(const CatalogQuery&q){
    constexpr auto scope=Scope::DeclaredFiniteCatalog;
    if(!q.declared_closed)return unknown(scope,Reason::IncompleteCatalog);
    if(q.models.size()>128||q.observations.size()>128||!q.target.valid())return unknown(scope,Reason::InvalidQuery);
    try{
        std::set<std::string> ids;
        for(const auto&m:q.models){
            if(m.id.empty()||!ids.insert(m.id).second)return unknown(scope,Reason::InvalidQuery);
            validate(m.parameters); // No invalid member may be silently discarded.
        }
        for(const auto&o:q.observations)if(!o.observed_amount.valid()||!valid_channel(o.channel))return unknown(scope,Reason::InvalidQuery);
        if(q.alternative&&!valid_channel(q.alternative->channel))return unknown(scope,Reason::InvalidQuery);
        AuditResult r;r.scope=scope;
        std::vector<const Model*> compatible;
        for(const auto&m:q.models){
            bool matches=true;
            for(const auto&o:q.observations){
                const auto e=equilibrium(m.parameters,o.drive);
                // Observation asserts finite equilibrium; not an arbitrary trace.
                if(!e||!o.observed_amount.contains(channel_amount(*e,o.channel))){matches=false;break;}
            }
            if(!matches)continue;
            compatible.push_back(&m);
            const auto e=equilibrium(m.parameters,q.candidate_drive);
            r.compatible_members.push_back({m.id,e,e&&q.target.contains(e->hidden)});
        }
        if(compatible.empty())return unknown(scope,Reason::EmptyModelSet);
        bool all_finite=true,no_equilibrium=false;
        std::optional<Interval> finite;
        std::vector<std::size_t> good,bad;
        for(std::size_t i=0;i<compatible.size();++i){
            const auto&m=r.compatible_members[i];
            if(m.target_satisfied)good.push_back(i);else bad.push_back(i);
            if(!m.candidate_equilibrium){all_finite=false;no_equilibrium=true;continue;}
            const auto y=m.candidate_equilibrium->hidden;
            if(!finite)finite=Interval{y,y};
            else{finite->lo=std::min(finite->lo,y);finite->hi=std::max(finite->hi,y);}
        }
        if(all_finite)r.hidden_enclosure=finite;
        if(bad.empty()){r.gate=Gate::Green;r.reason=Reason::Enclosed;return r;}
        // AMBER is conditional distinguishability at a supplied alternative
        // observation across ALL good/bad pairs, not a recommendation.
        if(q.alternative&&!good.empty()){
            const auto&p=*q.alternative;
            std::vector<std::optional<Equilibrium>> alt;
            for(const auto*m:compatible)alt.push_back(equilibrium(m->parameters,p.drive));
            bool separates=true;
            for(auto g:good)for(auto b:bad){
                if(!alt[g]||!alt[b]||distance(channel_amount(*alt[g],p.channel),channel_amount(*alt[b],p.channel))
                   <=Rational(2)*p.absolute_error)separates=false;
            }
            if(separates){
                r.gate=Gate::Amber;r.reason=Reason::SuppliedObservationSeparatesOutcomes;
                for(auto b:bad)r.witness_ids.push_back(compatible[b]->id);
                return r;
            }
        }
        for(auto g:good)for(auto b:bad){
            if(equivalent_linear_pair(*compatible[g],*compatible[b])){
                r.gate=Gate::Red;r.reason=Reason::EquivalentPairDisagreement;
                r.witness_ids={compatible[g]->id,compatible[b]->id};return r;
            }
        }
        r.gate=Gate::Red;r.reason=no_equilibrium?Reason::NoFiniteEquilibriumWitness:Reason::CandidateCounterexample;
        for(auto b:bad)if(!no_equilibrium||!r.compatible_members[b].candidate_equilibrium)r.witness_ids.push_back(compatible[b]->id);
        return r;
    }catch(const std::overflow_error&){return unknown(scope,Reason::ArithmeticDomainExceeded);}
    catch(const std::domain_error&){return unknown(scope,Reason::InvalidQuery);}
}
const char* name(Gate g){
    switch(g){case Gate::Green:return "GREEN";case Gate::Amber:return "AMBER";case Gate::Red:return "RED";case Gate::Unknown:return "UNKNOWN";}
    return "UNKNOWN";
}
const char* name(Reason r){
    switch(r){
        case Reason::Enclosed:return "enclosed";
        case Reason::ConditionalKernelEnclosed:return "conditional_kernel_enclosed";
        case Reason::StructuralNoCommonConstantDrive:return "structural_no_common_constant_drive";
        case Reason::CandidateCounterexample:return "candidate_counterexample";
        case Reason::EquivalentPairDisagreement:return "equivalent_pair_disagreement";
        case Reason::NoFiniteEquilibriumWitness:return "no_finite_equilibrium_witness";
        case Reason::SuppliedObservationSeparatesOutcomes:return "supplied_observation_separates_outcomes";
        case Reason::IncompleteCatalog:return "incomplete_catalog";
        case Reason::EmptyModelSet:return "empty_model_set";
        case Reason::InvalidQuery:return "invalid_query";
        case Reason::ArithmeticDomainExceeded:return "arithmetic_domain_exceeded";
        case Reason::KernelBoundNotEnough:return "kernel_bound_not_enough";
        case Reason::UnqualifiedKernel:return "unqualified_kernel";
    }
    return "invalid_query";
}
const char* name(Scope s){
    switch(s){case Scope::ExactLinearFamily:return "exact_linear_family";case Scope::DeclaredFiniteCatalog:return "declared_finite_catalog";case Scope::ConditionalLinearKernel:return "conditional_linear_kernel";}
    return "unknown_scope";
}
}
