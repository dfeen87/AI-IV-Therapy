// Standalone exact synthetic verification fixtures; no controller or clinical inputs.
#include "verification_engine.hpp"
#include <iostream>
#include <stdexcept>
#include <utility>
using namespace ai_iv::identifiability;
using R=Rational;
namespace {
unsigned checks=0;
std::vector<std::pair<std::string,AuditResult>> cases;
void check(bool b,const char* msg){if(!b)throw std::runtime_error(msg);++checks;}
bool interval(const std::optional<Interval>& x,R l,R h){return x&&x->lo==l&&x->hi==h;}
void record(const char* id,const AuditResult& r,Gate expected,Reason reason){
    check(r.gate==expected,id);check(r.reason==reason,id);cases.emplace_back(id,r);
}
void rat(R r){std::cout<<'"'<<r.str()<<'"';}
void intr(const std::optional<Interval>& x){
    if(!x){std::cout<<"null";return;}
    std::cout<<'[';rat(x->lo);std::cout<<',';rat(x->hi);std::cout<<']';
}
void json(){
    std::cout<<"{\"checks_passed\":"<<checks<<",\"cases\":[";
    bool first=true;
    for(const auto& entry:cases){
        const auto& id=entry.first;const auto&r=entry.second;
        if(!first){std::cout<<',';}first=false;
        std::cout<<"{\"id\":\""<<id<<"\",\"gate\":\""<<name(r.gate)<<"\",\"reason\":\""<<name(r.reason)
                 <<"\",\"scope\":\""<<name(r.scope)<<"\",\"hidden_enclosure\":";
        intr(r.hidden_enclosure);std::cout<<",\"k21_interval\":";intr(r.k21_interval);
        std::cout<<",\"structural_gain_ratio\":";
        if(r.structural_gain_ratio){rat(*r.structural_gain_ratio);}else{std::cout<<"null";}
        std::cout<<",\"proven_no_common_constant_drive\":"<<(r.proven_no_common_constant_drive?"true":"false")
                 <<",\"conditional_on_external_kernel\":"<<(r.conditional_on_external_kernel?"true":"false")
                 <<",\"compatible_members\":[";
        bool fm=true;
        for(const auto&m:r.compatible_members){
            if(!fm){std::cout<<',';}fm=false;
            std::cout<<"{\"id\":\""<<m.id<<"\",\"equilibrium\":";
            if(m.candidate_equilibrium){std::cout<<'[';rat(m.candidate_equilibrium->observed);std::cout<<',';rat(m.candidate_equilibrium->hidden);std::cout<<']';}
            else{std::cout<<"null";}
            std::cout<<",\"target_satisfied\":"<<(m.target_satisfied?"true":"false")<<'}';
        }
        std::cout<<"],\"witness_ids\":[";
        bool fw=true;
        for(const auto&w:r.witness_ids){if(!fw){std::cout<<',';}fw=false;std::cout<<'"'<<w<<'"';}
        std::cout<<"]}";
    }
    std::cout<<"]}\n";
}
void run(){
    const LinearRates a{1,R(1,2),1,0},m{R(1,2),1,R(1,2),R(1,2)},b{0,R(3,2),R(1,3),R(2,3)},c{R(17,20),R(13,20),R(7,10),0};
    const SaturableRates s{R(3,2),R(1,3),R(200,3),100};
    const TransferSignature sig{1,R(5,2),1};
    const Model A{"A",a},M{"M",m},B{"B",b},C{"C",c},S{"S",s};
    check(R(2,4)==R(1,2),"exact rational reduction");
    check(R(1,3)+R(1,6)==R(1,2),"addition");
    check(R(3,2)*R(2,3)==1,"multiplication");
    check(R(1)/R(3,2)==R(2,3),"division");
    check(R(1)-R(1,3)==R(2,3),"subtraction");
    check(R(2,3)>R(1,2),"ordering");
    bool rejected=false;try{(void)R(-1);}catch(const std::domain_error&){rejected=true;}check(rejected,"negative rejected");
    rejected=false;try{(void)(R(1000000000)*R(1000000000));}catch(const std::overflow_error&){rejected=true;}check(rejected,"overflow rejected");
    check(transfer_signature(a)==sig,"A signature");check(transfer_signature(m)==sig,"M signature");check(transfer_signature(b)==sig,"B signature");check(!(transfer_signature(c)==sig),"foil signature");
    for(const auto& model:std::vector<Model>{A,M,B}){
        const auto e=equilibrium(model.parameters,50);
        check(e&&e->observed==50,"equal plasma equilibrium");
        const auto r=std::get<LinearRates>(model.parameters);
        check(e->hidden==r.k21*50,"exact hidden scaling");
        check(r.k10*e->observed+r.k20*e->hidden==50,"mass balance");
    }
    const auto es=equilibrium(s,50);
    check(es&&es->observed==100&&es->hidden==300,"saturable exact equilibrium");
    check(es->hidden/equilibrium(a,50)->hidden==12,"nonlinear ratio");
    check((s.capacity/s.half_saturation)/(s.capacity*s.half_saturation/((s.half_saturation+es->hidden)*(s.half_saturation+es->hidden)))==16,"restoring collapse");
    check(!equilibrium(s,s.capacity),"capacity equality no equilibrium");check(!equilibrium(s,70),"supercapacity no equilibrium");
    check(equilibrium(s,0)->hidden==0,"zero drive");
    LinearQuery l{sig,std::nullopt,50,{30,60}};
    auto r=audit_exact_linear(l);record("linear_full_family",r,Gate::Red,Reason::StructuralNoCommonConstantDrive);
    check(interval(r.hidden_enclosure,25,75),"family enclosure");
    check(interval(r.k21_interval,R(1,2),R(3,2)),"family interval");
    check(r.structural_gain_ratio==R(3)&&r.proven_no_common_constant_drive,"exact obstruction");
    check(r.witness_ids.size()==2,"two endpoint witnesses");
    l.independent_k10_prior=Interval{R(2,5),R(4,5)};l.candidate_drive=48;
    r=audit_exact_linear(l);record("linear_restricted_prior",r,Gate::Green,Reason::Enclosed);
    check(interval(r.hidden_enclosure,R(168,5),R(264,5)),"restricted enclosure");
    check(interval(r.k21_interval,R(7,10),R(11,10)),"prior interval");
    check(r.structural_gain_ratio==R(11,7)&&!r.proven_no_common_constant_drive,"prior gain");
    l.independent_k10_prior.reset();l.candidate_drive=40;l.target={20,60};
    r=audit_exact_linear(l);record("linear_closed_boundary",r,Gate::Green,Reason::Enclosed);check(!r.proven_no_common_constant_drive,"closed boundary");
    l.candidate_drive=20;r=audit_exact_linear(l);record("linear_candidate_only",r,Gate::Red,Reason::CandidateCounterexample);check(!r.proven_no_common_constant_drive,"not structural");
    l.candidate_drive=0;l.target={0,0};record("linear_zero",audit_exact_linear(l),Gate::Green,Reason::Enclosed);
    l.independent_k10_prior=Interval{2,3};record("linear_empty_prior",audit_exact_linear(l),Gate::Unknown,Reason::EmptyModelSet);
    l.independent_k10_prior=Interval{1,0};record("linear_inverted_prior",audit_exact_linear(l),Gate::Unknown,Reason::InvalidQuery);
    l.independent_k10_prior.reset();l.signature={1,2,1};record("linear_cancellation",audit_exact_linear(l),Gate::Unknown,Reason::InvalidQuery);
    l.signature={50000,100000,1};record("linear_arithmetic_bound",audit_exact_linear(l),Gate::Unknown,Reason::ArithmeticDomainExceeded);
    // Exhaustively enumerate an independently constructed rational slice.
    CatalogQuery grid;grid.declared_closed=true;grid.candidate_drive=10;grid.target={0,100};
    for(int i=0;i<=20;++i){
        R k=R(1,2)+R(i,20),k12=R(1,2)/k;
        LinearRates rates{R(3,2)-k,k,k12,R(1)-k12};
        auto e=equilibrium(rates,10);
        check(transfer_signature(rates)==sig,"grid transfer invariants");
        check(e&&e->observed==10,"grid observed equilibrium");
        check(e&&e->hidden==10*k,"grid hidden equilibrium");
        check(e&&rates.k10*e->observed+rates.k20*e->hidden==10,"grid mass balance");
        grid.models.push_back({"grid_"+std::to_string(i),rates});
    }
    r=audit_finite_catalog(grid);record("linear_grid_endpoint_oracle",r,Gate::Green,Reason::Enclosed);
    check(interval(r.hidden_enclosure,5,15)&&r.compatible_members.size()==21,"grid extrema");
    CatalogQuery q{{A,M,B},true,{},50,{30,60},AlternativeObservation{30,Channel::Observed,0}};
    r=audit_finite_catalog(q);record("catalog_plasma_identical_twins",r,Gate::Red,Reason::EquivalentPairDisagreement);
    check(interval(r.hidden_enclosure,25,75)&&r.witness_ids.size()==2,"equivalent witnesses");check(!r.proven_no_common_constant_drive,"catalog not continuum");
    q.alternative=AlternativeObservation{10,Channel::Hidden,2};record("catalog_orthogonal_separation",audit_finite_catalog(q),Gate::Amber,Reason::SuppliedObservationSeparatesOutcomes);
    q.alternative->absolute_error=R(5,2);record("catalog_touching_error_intervals",audit_finite_catalog(q),Gate::Red,Reason::EquivalentPairDisagreement);
    q.target={0,80};record("catalog_all_enclosed",audit_finite_catalog(q),Gate::Green,Reason::Enclosed);
    q=CatalogQuery{{A,C},true,{{10,Channel::Observed,{9,13}}},50,{20,40},AlternativeObservation{30,Channel::Observed,1}};
    r=audit_finite_catalog(q);record("catalog_practical_ambiguity",r,Gate::Amber,Reason::SuppliedObservationSeparatesOutcomes);check(r.compatible_members.size()==2,"both foil and A");
    q.observations[0].observed_amount={10,10};r=audit_finite_catalog(q);record("catalog_foil_filtered",r,Gate::Green,Reason::Enclosed);check(r.compatible_members.size()==1&&r.compatible_members[0].id=="A","exact filter");
    q.observations[0].observed_amount={99,99};record("catalog_empty_model_set",audit_finite_catalog(q),Gate::Unknown,Reason::EmptyModelSet);
    q=CatalogQuery{{A,S},true,{{10,Channel::Observed,{9,11}}},50,{20,60},AlternativeObservation{30,Channel::Observed,1}};
    r=audit_finite_catalog(q);record("catalog_nonlinear_discrimination",r,Gate::Amber,Reason::SuppliedObservationSeparatesOutcomes);check(interval(r.hidden_enclosure,25,300),"nonlinear envelope");
    q.alternative->absolute_error=5;record("catalog_nonlinear_overlap",audit_finite_catalog(q),Gate::Red,Reason::CandidateCounterexample);
    q.models={A,M,B,S};q.target={30,60};q.alternative->absolute_error=1;
    r=audit_finite_catalog(q);record("catalog_structural_and_nonlinear",r,Gate::Red,Reason::EquivalentPairDisagreement);check(r.compatible_members.size()==4&&interval(r.hidden_enclosure,25,300),"nonlinear distinction not structural recovery");
    q.models={A,S};q.alternative.reset();q.target={0,150};q.candidate_drive=s.capacity;
    r=audit_finite_catalog(q);record("catalog_at_capacity",r,Gate::Red,Reason::NoFiniteEquilibriumWitness);check(!r.hidden_enclosure&&r.witness_ids==std::vector<std::string>{"S"},"capacity witness");
    q.candidate_drive=70;r=audit_finite_catalog(q);record("catalog_above_capacity",r,Gate::Red,Reason::NoFiniteEquilibriumWitness);
    check(!r.hidden_enclosure&&r.witness_ids==std::vector<std::string>{"S"},"supercapacity witness");
    q.observations.push_back({s.capacity,Channel::Observed,{s.capacity,s.capacity}});
    r=audit_finite_catalog(q);record("catalog_finite_equilibrium_filter",r,Gate::Green,Reason::Enclosed);check(r.compatible_members.size()==1,"finite observation excludes no equilibrium");
    q.declared_closed=false;record("catalog_incomplete",audit_finite_catalog(q),Gate::Unknown,Reason::IncompleteCatalog);
    q.declared_closed=true;q.models.clear();record("catalog_empty",audit_finite_catalog(q),Gate::Unknown,Reason::EmptyModelSet);
    q.models={A,A};record("catalog_duplicate_id",audit_finite_catalog(q),Gate::Unknown,Reason::InvalidQuery);
    q.models={A,Model{"invalid",LinearRates{1,0,1,0}}};record("catalog_invalid_member",audit_finite_catalog(q),Gate::Unknown,Reason::InvalidQuery);
    q.models={A};q.target={2,1};record("catalog_invalid_target",audit_finite_catalog(q),Gate::Unknown,Reason::InvalidQuery);
    q.target={0,100};q.observations={{10,static_cast<Channel>(99),{0,100}}};record("catalog_invalid_channel",audit_finite_catalog(q),Gate::Unknown,Reason::InvalidQuery);
    q.observations.clear();for(int i=0;i<129;++i){q.models.push_back({"large_"+std::to_string(i),a});}
    record("catalog_size_bound",audit_finite_catalog(q),Gate::Unknown,Reason::InvalidQuery);
    KernelQuery k{sig,std::nullopt,{30,40},false,{10,65}};
    record("kernel_unqualified",audit_conditional_linear_kernel(k),Gate::Unknown,Reason::UnqualifiedKernel);
    k.externally_qualified=true;r=audit_conditional_linear_kernel(k);record("kernel_conditional_enclosure",r,Gate::Green,Reason::ConditionalKernelEnclosed);
    check(r.conditional_on_external_kernel&&interval(r.hidden_enclosure,15,60),"external conditional scope");
    k.common_nonnegative_kernel={20,50};r=audit_conditional_linear_kernel(k);record("kernel_insufficient_bound",r,Gate::Unknown,Reason::KernelBoundNotEnough);check(!r.proven_no_common_constant_drive,"not impossibility");
}
}
int main(int argc,char** argv){
    try{
        run();
        if(argc==2&&std::string(argv[1])=="--json"){json();}
        else{std::cout<<checks<<" exact checks passed across "<<cases.size()<<" audit cases\n";}
        return 0;
    }catch(const std::exception&e){std::cerr<<"FAIL: "<<e.what()<<'\n';return 1;}
}
