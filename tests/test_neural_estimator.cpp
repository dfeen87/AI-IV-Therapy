// Copyright (c) Don Michael Feeney Jr.
// Licensed under the MIT License.
// Synthetic model qualification only.
#include "../src/NeuralStateEstimator.hpp"
#include "../src/StateEstimator.hpp"
#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <iostream>
#include <limits>

#ifndef NEURAL_MODEL_PATH
#error "Define NEURAL_MODEL_PATH"
#endif

using namespace ivsys;
namespace {
void require(bool valid,const char* message){
    if(!valid){std::cerr<<"FAIL: "<<message<<"\n";std::exit(1);}
}
struct Sample{double h,hr,s,l,f;};
// Independent evaluation of the published synthetic reference function.
// The five-feature model is restricted to blood_loss_idx == 0.
double reference(const Sample& a,double b=0){
    auto logistic=[](double z){return 1.0/(1.0+std::exp(-z));};
    return 0.30*logistic((a.h-60)*0.1)+0.25*std::exp(-3*b)
        +0.20*(a.f<0.7?1-a.f:0.3*(1-a.f))
        +0.15*logistic((a.s-92)*0.3)
        +0.10*std::exp(-0.5*std::max(0.0,a.l-2.0));
}
double infer(const NeuralStateEstimator& model,const Sample& a){
    const double v=model.predict(static_cast<float>(a.h/100),static_cast<float>(a.hr/200),
        static_cast<float>(a.s/100),static_cast<float>(a.l/20),static_cast<float>(a.f));
    require(std::isfinite(v)&&v>=0&&v<=1,"prediction outside synthetic score range");
    return v;
}
Telemetry telemetry(const Sample& a){
    Telemetry m;
    m.hydration_pct=a.h;m.heart_rate_bpm=a.hr;m.spo2_pct=a.s;
    m.lactate_mmol=a.l;m.fatigue_idx=a.f;m.temp_celsius=37;m.signal_quality=1;
    return m;
}
void test_import_and_reference(){
    NeuralStateEstimator model;
    require(!model.is_loaded(),"unexpected initialized state");
    model.load(NEURAL_MODEL_PATH);
    require(model.is_loaded(),"exported model unavailable");
    const Sample cases[]={{80,75,98,2,0.3},{40,130,84,8,0.9},
        {70,70,98,2,0.2},{50,100,92,5,0.6},{90,80,99,1,0.1}};
    double total=0;unsigned count=0;
    for(const auto&a:cases){const auto y=infer(model,a),r=reference(a);
        ++count;
        if(count==1)require(y>0.6,"legacy high-score fixture failed");
        if(count==2)require(y<0.5,"legacy low-score fixture failed");
        if(count>2)total+=std::abs(y-r);
        std::cout<<"reference_case_"<<count<<" predicted="<<y<<" reference="<<r<<"\n";
    }
    require(count==5,"reference set mismatch");
    const double spot_mae=total/(count-2);
    std::cout<<"Exact-formula spot-check MAE="<<spot_mae<<" n="<<count-2<<"\n";
    require(spot_mae<0.08,"existing exact-reference spot-check MAE threshold exceeded");
    // An explicitly independent deterministic grid, not training samples.
    total=0;count=0;double worst=0;
    for(double h:{30.,47.,69.,91.,100.})for(double hr:{40.,89.,160.})
    for(double spo:{80.,93.,100.})for(double l:{0.,2.5,7.,12.})
    for(double f:{0.,0.35,0.69,0.7,1.}){
        Sample a{h,hr,spo,l,f};
        const double error=std::abs(infer(model,a)-reference(a));
        total+=error;worst=std::max(worst,error);++count;
    }
    require(count==900,"grid denominator mismatch");
    const double grid_mae=total/count;
    std::cout<<"Independent reference grid MAE="<<grid_mae<<" max_error="<<worst<<" n="<<count<<"\n";
    require(grid_mae<0.05,"independent grid MAE threshold exceeded");
}
void test_runtime_scope(){
    PatientProfile p;p.weight_kg=70;p.max_safe_infusion_rate=1.5;p.baseline_hr_bpm=70;
    const Sample a{75,75,98,2,0.3};
    auto m=telemetry(a); StateEstimator estimator;
    auto first=estimator.estimate(m,p,0);
    require(first.input_valid&&first.energy_proxy_source==EnergyProxySource::NeuralRestricted,
            "qualified domain did not use verified neural model");
    auto changed=m;changed.blood_loss_idx=1.0;
    changed.timestamp=m.timestamp+std::chrono::seconds(1);
    auto other=estimator.estimate(changed,p,0);
    require(other.input_valid&&other.energy_proxy_source==EnergyProxySource::RuleBased,
            "omitted-feature case entered neural estimator");
    require(std::abs(other.energy_T-reference(a,1.0))<1e-12,"full reference mismatch on omitted-feature case");
    const double delta=reference(a,0)-reference(a,1);
    require(std::abs(delta-0.25*(1-std::exp(-3)))<1e-12,"omitted-feature contrast mismatch");
    std::cout<<"Omitted-feature reference contrast="<<delta<<" minimax lower bound="<<delta/2<<"\n";
    // Forecasting may not mix scores sourced from different estimators.
    for(int i=0;i<3;++i){
        m.timestamp=changed.timestamp+std::chrono::seconds(i+1);
        require(estimator.estimate(m,p,0).energy_proxy_source==EnergyProxySource::NeuralRestricted,"eligible source changed");
    }
    require(!estimator.predict_forward(1),"mixed-source forecast accepted");
    for(int i=0;i<2;++i){
        m.timestamp+=std::chrono::seconds(1);
        require(estimator.estimate(m,p,0).energy_proxy_source==EnergyProxySource::NeuralRestricted,"eligible source changed");
    }
    require(estimator.predict_forward(1).has_value(),"homogeneous five-sample source window did not recover");
    // All raw feature values valid, but outside the sampled training support.
    auto outside=m;outside.hydration_pct=29;
    auto fallback=estimator.estimate(outside,p,0);
    require(fallback.input_valid&&fallback.energy_proxy_source==EnergyProxySource::RuleBased,"outside-support input entered neural predictor");
    auto malformed=m;malformed.hydration_pct=std::numeric_limits<double>::quiet_NaN();
    auto invalid=estimator.estimate(malformed,p,0);
    require(!invalid.input_valid&&invalid.energy_proxy_source==EnergyProxySource::Unavailable&&
        estimator.get_history().empty()&&!estimator.predict_forward(1),
        "invalid source reached neural predictor or history");
    std::cout<<"Runtime source selection and invalidity tests passed\n";
}
}
int main(){
    test_import_and_reference();
    test_runtime_scope();
    std::cout<<"All neural estimator tests passed\n";
    return 0;
}

