// Copyright (c) Don Michael Feeney Jr.
// Licensed under the MIT License.

#include "../src/StateEstimator.hpp"
#include <iostream>
#include <cassert>
#include <cmath>
#include <cstdlib>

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

    if (std::abs(state.hydration_pct - 80.0) > 0.1) {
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
    if (!std::isfinite(state.energy_T_absolute)) {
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

int main() {
    test_estimate_basic();
    test_invalid_weight_remains_finite();
    test_prediction_uses_elapsed_minutes();
    test_irregular_timestamps();
    test_unordered_timestamps_are_rejected();
    return 0;
}
