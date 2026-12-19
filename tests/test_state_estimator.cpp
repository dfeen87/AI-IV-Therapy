// Copyright (c) Don Michael Feeney Jr.
// Licensed under the MIT License.

#include "../src/StateEstimator.hpp"
#include "../src/AdaptiveController.hpp"
#include "../src/precision_spine/PrecisionSpine.hpp"
#include <limits>
#include <iostream>
#include <cassert>
#include <cmath>
#include <cstdlib>
#include <utility>

using namespace ivsys;

void test_estimate_basic() {
    PatientProfile profile;
    profile.weight_kg = 70.0;
    profile.baseline_hr_bpm = 70.0;

    StateEstimator estimator;

    Telemetry m;
    m.hydration_pct = 80.0;
    m.heart_rate_bpm = 75.0;
    m.temp_celsius = 37.0;
    m.spo2_pct = 98.0;
    m.signal_quality = 1.0;

    PatientState state = estimator.estimate(m, profile, 1.0);

    if (!state.input_valid || std::abs(state.hydration_pct - 80.0) > 0.1) {
        std::cerr << "test_estimate_basic failed: hydration_pct mismatch\n";
        exit(1);
    }
    if (state.heart_rate_bpm != 75.0) {
        std::cerr << "test_estimate_basic failed: heart_rate_bpm mismatch\n";
        exit(1);
    }
    if (state.uncertainty > 0.5) {
        std::cerr << "test_estimate_basic failed: uncertainty too high\n";
        exit(1);
    }

    std::cout << "test_estimate_basic passed\n";
}

void test_invalid_weight_remains_finite() {
    PatientProfile profile;
    profile.weight_kg = 0.0;

    Telemetry m;
    m.hydration_pct = 80.0;
    m.heart_rate_bpm = 75.0;
    m.temp_celsius = 37.0;
    m.spo2_pct = 98.0;
    m.signal_quality = 1.0;

    StateEstimator estimator;
    PatientState state = estimator.estimate(m, profile, -1.0);
    if (state.input_valid || !std::isfinite(state.energy_T_absolute) ||
        state.energy_proxy_source != EnergyProxySource::Unavailable) {
        std::cerr << "test_invalid_weight_remains_finite failed: non-finite energy transfer\n";
        exit(1);
    }

    std::cout << "test_invalid_weight_remains_finite passed\n";
}

void require_prediction(bool condition, const char* message) {
    if (!condition) {
        std::cerr << message << "\n";
        std::exit(1);
    }
}

Telemetry prediction_telemetry() {
    Telemetry m;
    m.heart_rate_bpm = 75.0;
    m.temp_celsius = 37.0;
    m.spo2_pct = 98.0;
    m.signal_quality = 1.0;
    m.timestamp = std::chrono::steady_clock::time_point{};
    return m;
}

void test_prediction_uses_elapsed_minutes() {
    PatientProfile profile;
    profile.weight_kg = 70.0;
    StateEstimator estimator;
    Telemetry m = prediction_telemetry();

    require_prediction(!estimator.predict_forward(1), "forecast with no history");
    // Regular 5 Hz observations: 0.002 point per 200 ms = 0.6 point/minute.
    for (int i = 0; i < 5; ++i) {
        m.timestamp = std::chrono::steady_clock::time_point{} + std::chrono::milliseconds(i * 200);
        m.hydration_pct = 70.0 + i * 0.002;
        estimator.estimate(m, profile, 1.0);
    }
    const auto prediction = estimator.predict_forward(1);
    require_prediction(prediction && std::abs(prediction->hydration_pct - 70.608) < 1e-8,
                       "5 Hz prediction failed elapsed-minute reference");
    const auto zero = estimator.predict_forward(0);
    require_prediction(zero && std::abs(zero->hydration_pct - 70.008) < 1e-8,
                       "zero forecast horizon must preserve latest state");
    require_prediction(!estimator.predict_forward(-1), "accepted negative horizon");
    std::cout << "test_prediction_uses_elapsed_minutes passed\n";
}

void test_irregular_timestamps() {
    PatientProfile profile;
    profile.weight_kg = 70.0;
    StateEstimator estimator;
    Telemetry m = prediction_telemetry();
    for (int seconds : {0, 15, 40, 90, 120}) {
        m.timestamp = std::chrono::steady_clock::time_point{} + std::chrono::seconds(seconds);
        m.hydration_pct = 60.0 + seconds / 60.0;
        estimator.estimate(m, profile, 1.0);
    }
    const auto prediction = estimator.predict_forward(1);
    require_prediction(prediction && std::abs(prediction->hydration_pct - 63.0) < 1e-8,
                       "irregular timestamp forecast failed minute reference");
    const auto& history = estimator.get_history();
    const double expected_energy = history.back().energy_T +
        (history.back().energy_T - history.front().energy_T) / 2.0;
    require_prediction(std::abs(prediction->energy_T - expected_energy) < 1e-8,
                       "energy forecast failed elapsed-minute reference");
    std::cout << "test_irregular_timestamps passed\n";
}

void test_unordered_timestamps_are_rejected() {
    PatientProfile profile;
    profile.weight_kg = 70.0;
    for (bool duplicate : {true, false}) {
        StateEstimator estimator;
        Telemetry m = prediction_telemetry();
        m.hydration_pct = 75.0;
        for (int seconds : {0, 2, duplicate ? 2 : 1, 3, 4}) {
            m.timestamp = std::chrono::steady_clock::time_point{} + std::chrono::seconds(seconds);
            estimator.estimate(m, profile, 1.0);
        }
        require_prediction(!estimator.predict_forward(1), "accepted non-increasing timestamp sequence");
        // Five later valid samples restore a valid local observation window.
        for (int seconds : {5, 6, 7, 8, 9}) {
            m.timestamp = std::chrono::steady_clock::time_point{} + std::chrono::seconds(seconds);
            estimator.estimate(m, profile, 1.0);
        }
        require_prediction(estimator.predict_forward(1).has_value(), "valid time base did not recover");
    }
    std::cout << "test_unordered_timestamps_are_rejected passed\n";
}


void test_source_invalidity_survives_pipeline() {
    PatientProfile profile;
    profile.weight_kg = 70.0;
    profile.max_safe_infusion_rate = 1.5;
    profile.baseline_hr_bpm = 70.0;
    auto good = prediction_telemetry();
    good.hydration_pct = 75.0;
    good.lactate_mmol = 2.0;
    const double bad_values[] = {std::numeric_limits<double>::quiet_NaN(),
        std::numeric_limits<double>::infinity(), -std::numeric_limits<double>::infinity()};
    double Telemetry::* fields[] = {&Telemetry::hydration_pct, &Telemetry::heart_rate_bpm,
        &Telemetry::temp_celsius, &Telemetry::blood_loss_idx, &Telemetry::fatigue_idx,
        &Telemetry::anxiety_idx, &Telemetry::signal_quality, &Telemetry::spo2_pct,
        &Telemetry::lactate_mmol, &Telemetry::cardiac_output_L_min};
    unsigned executed=0;
    for(auto field:fields) for(double bad:bad_values) {
        StateEstimator estimator; SafetyMonitor monitor(profile); AdaptiveController controller(profile);
        for(int i=0;i<5;++i) {
            good.timestamp=std::chrono::steady_clock::time_point{}+std::chrono::seconds(i);
            require_prediction(estimator.estimate(good,profile,0).input_valid,"valid input rejected");
        }
        require_prediction(estimator.predict_forward(1).has_value(),"valid forecast needed");
        auto raw=good; raw.*field=bad;
        const auto st=estimator.estimate(raw,profile,0);
        require_prediction(!st.input_valid && st.energy_proxy_source==EnergyProxySource::Unavailable,
                           "malformed observation qualified");
        require_prediction(estimator.get_history().empty() && !estimator.predict_forward(1),
                           "malformed observation or stale history used for prediction");
        auto routed=precision_spine::reject_noise(precision_spine::dose_route(st));
        auto transformed=precision_spine::fallback_floor(routed);
        require_prediction(!routed.is_valid && !transformed.input_valid,"transform promoted invalid input");
        const auto command=controller.decide(transformed,monitor,estimator,1);
        require_prediction(command.infusion_ml_per_min==0 && command.confidence==0 &&
                           command.safety_override && command.warning_flags.find("INVALID_SIMULATION_INPUT")!=std::string::npos,
                           "invalid input yielded a qualified simulation command");
        // Recovery is possible only after a full new five-sample window.
        for(int i=0;i<5;++i){
            good.timestamp=std::chrono::steady_clock::time_point{}+std::chrono::seconds(10+i);
            require_prediction(estimator.estimate(good,profile,0).input_valid,"valid recovery rejected");
            require_prediction(estimator.predict_forward(1).has_value()==(i==4),"forecast recovered prematurely or never");
        }
        ++executed;
    }
    // Finite values outside the documented numerical input domain.
    const std::pair<double Telemetry::*,double> outside[]={
        {&Telemetry::hydration_pct,-1},{&Telemetry::hydration_pct,101},
        {&Telemetry::spo2_pct,101},{&Telemetry::blood_loss_idx,1.1},
        {&Telemetry::fatigue_idx,-0.1},{&Telemetry::anxiety_idx,1.1},
        {&Telemetry::signal_quality,1.1},{&Telemetry::lactate_mmol,-1},
        {&Telemetry::cardiac_output_L_min,-1},{&Telemetry::heart_rate_bpm,-1}};
    for(auto entry:outside){
        StateEstimator estimator;
        auto raw=good; raw.*(entry.first)=entry.second;
        require_prediction(!estimator.estimate(raw,profile,0).input_valid,"finite out-of-domain input admitted");
        ++executed;
    }
    require_prediction(!StateEstimator{}.estimate(good,profile,-1).input_valid,"invalid previous simulated value admitted");
    std::cout<<"test_source_invalidity_survives_pipeline passed ("<<executed<<" malformed raw cases)\n";
}

void test_neural_feature_scope_and_exact_omitted_term() {
    PatientProfile profile; profile.weight_kg=70;
    auto m=prediction_telemetry();m.hydration_pct=75;m.lactate_mmol=2;
    require_prediction(neural_proxy_in_domain(m),"eligible fixture excluded");
    for(double b:{0.25,0.5,1.0}){
        auto other=m;other.blood_loss_idx=b;
        require_prediction(!neural_proxy_in_domain(other),"omitted-variable restriction failed");
        StateEstimator a,b_est;
        auto x=a.estimate(m,profile,0),y=b_est.estimate(other,profile,0);
        require_prediction(x.input_valid && y.input_valid &&
                           y.energy_proxy_source==EnergyProxySource::RuleBased,
                           "out-of-domain source not routed to full reference");
#ifndef ENABLE_NEURAL_ESTIMATOR
        require_prediction(std::abs((x.energy_T-y.energy_T)-0.25*(1-std::exp(-3*b)))<1e-12,
                           "independent omitted-term contrast mismatch");
#endif
    }
    for(auto item: {std::pair<double Telemetry::*,double>{&Telemetry::hydration_pct,29},
                    {&Telemetry::heart_rate_bpm,161},{&Telemetry::heart_rate_bpm,39},
                    {&Telemetry::spo2_pct,79},{&Telemetry::lactate_mmol,13}}){
        auto out=m; out.*(item.first)=item.second;
        require_prediction(valid_simulation_telemetry(out) && !neural_proxy_in_domain(out),
                           "training support incorrectly extended");
        auto estimate=StateEstimator{}.estimate(out,profile,0);
        require_prediction(estimate.input_valid && estimate.energy_proxy_source==EnergyProxySource::RuleBased,
                           "valid out-of-scope observation did not use reference");
    }
    std::cout<<"test_neural_feature_scope_and_exact_omitted_term passed\n";
}

int main() {
    test_estimate_basic();
    test_invalid_weight_remains_finite();
    test_prediction_uses_elapsed_minutes();
    test_irregular_timestamps();
    test_unordered_timestamps_are_rejected();
    test_source_invalidity_survives_pipeline();
    test_neural_feature_scope_and_exact_omitted_term();
    return 0;
}
