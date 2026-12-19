// Copyright (c) Don Michael Feeney Jr.
// Licensed under the MIT License.

#include "../src/SafetyMonitor.hpp"
#include "../src/AdaptiveController.hpp"
#include "../src/StateEstimator.hpp"
#include <iostream>
#include <cassert>
#include <cmath>
#include <cstdlib>
#include <limits>

using namespace ivsys;

void test_volume_limit() {
    PatientProfile profile;
    profile.weight_kg = 70.0;
    profile.cardiac_condition = false;
    profile.renal_impairment = false;
    profile.max_safe_infusion_rate = 1.5;

    SafetyMonitor monitor(profile);

    // Simulate filling up the volume
    // Max volume = 70 * 35 = 2450 ml
    // SafetyMonitor::update_volume adds to cumulative_volume_ml
    // Add enough to trigger warning (>90% of limit)
    monitor.update_volume(100.0, 23.0); // 2300 ml > 2205

    PatientState state;
    state.input_valid = true; // Explicitly constructed synthetic test state.
    state.cardiac_reserve = 1.0;
    state.risk_score = 0.0;
    state.heart_rate_bpm = 70.0;
    state.hydration_pct = 90.0;

    // Pass 1.0 minute as dt
    auto check = monitor.evaluate(1.0, state, 1.0);

    // Should be limited because 2300 is > 0.9 * 2450 (2205)
    if (check.max_allowed_rate > 0.3) {
        std::cerr << "test_volume_limit failed: max_allowed_rate " << check.max_allowed_rate << " > 0.3\n";
        exit(1);
    }
    if (check.warnings.find("VOLUME_LIMIT_APPROACH") == std::string::npos) {
         std::cerr << "test_volume_limit failed: warning missing\n";
         exit(1);
    }

    std::cout << "test_volume_limit passed\n";
}

void test_cardiac_reserve() {
    PatientProfile profile;
    profile.weight_kg = 70.0;
    profile.cardiac_condition = false;
    profile.max_safe_infusion_rate = 1.5;

    SafetyMonitor monitor(profile);

    PatientState state;
    state.input_valid = true; // Explicitly constructed synthetic test state.
    state.cardiac_reserve = 0.1; // Very low
    state.risk_score = 0.0;
    state.heart_rate_bpm = 70.0;
    state.hydration_pct = 90.0;

    // Pass 1.0 minute as dt
    auto check = monitor.evaluate(1.0, state, 1.0);

    if (check.max_allowed_rate > 0.5) {
        std::cerr << "test_cardiac_reserve failed: max_allowed_rate " << check.max_allowed_rate << " > 0.5\n";
        exit(1);
    }
    if (check.warnings.find("LOW_CARDIAC_RESERVE") == std::string::npos) {
         std::cerr << "test_cardiac_reserve failed: warning missing\n";
         exit(1);
    }

    std::cout << "test_cardiac_reserve passed\n";
}

void require(bool condition, const char* message) {
    if (!condition) {
        std::cerr << message << "\n";
        std::exit(1);
    }
}

bool near(double a, double b) { return std::abs(a - b) < 1e-9; }

bool has_flag(const SafetyMonitor::SafetyCheck& check, const std::string& flag) {
    return check.warnings.find(flag) != std::string::npos;
}

PatientProfile profile_for_test(double weight = 70.0) {
    PatientProfile profile;
    profile.weight_kg = weight;
    profile.max_safe_infusion_rate = 1.5;
    profile.baseline_hr_bpm = 70.0;
    return profile;
}

PatientState nominal_state() {
    PatientState state;
    state.input_valid = true; // Explicitly constructed synthetic test state.
    state.cardiac_reserve = 1.0;
    state.heart_rate_bpm = 70.0;
    state.hydration_pct = 90.0;
    state.energy_T = 1.0;
    state.coherence_sigma = 1.0;
    return state;
}

void test_symmetric_slew_and_status() {
    SafetyMonitor monitor(profile_for_test());
    const auto state = nominal_state();
    monitor.update_volume(0.8, 1.0);
    const auto up = monitor.evaluate(1.5, state, 1.0);
    const auto down = monitor.evaluate(0.1, state, 1.0);
    const auto inside = monitor.evaluate(0.7, state, 1.0);

    require(near(up.approved_rate, 1.1) && near(up.max_allowed_rate, 1.1),
            "upward slew did not bound the command");
    require(near(down.approved_rate, 0.5) && near(down.min_allowed_rate, 0.5),
            "downward slew did not bound the command");
    require(!up.passed && !down.passed && has_flag(up, "RATE_CHANGE_LIMITED") &&
            has_flag(down, "RATE_CHANGE_LIMITED"), "limited requests not reported");
    require(inside.passed && near(inside.approved_rate, 0.7),
            "feasible request was changed");
    require(near(monitor.get_cumulative_volume(), 0.8),
            "evaluation mutated the accounting history");
    std::cout << "test_symmetric_slew_and_status passed\n";
}

void test_hard_ceiling_preempts_slew() {
    SafetyMonitor monitor(profile_for_test());
    auto state = nominal_state();
    monitor.update_volume(1.2, 1.0);
    state.cardiac_reserve = 0.0;
    const auto constrained = monitor.evaluate(1.0, state, 1.0);
    require(near(constrained.approved_rate, 0.5) && !constrained.passed,
            "hard ceiling was raised to meet a conflicting lower slew bound");
    require(has_flag(constrained, "RATE_CHANGE_PREEMPTED"),
            "incompatible slew and hard ceiling not reported");

    const auto zero = monitor.evaluate(0.0, state, 1.0);
    require(near(zero.approved_rate, 0.0) && !zero.passed,
            "infeasible slew lower bound forced an increase or was reported as passed");
    std::cout << "test_hard_ceiling_preempts_slew passed\n";
}

void test_absolute_volume_budget_and_nominal_minimum() {
    SafetyMonitor monitor(profile_for_test(1.0));  // Synthetic 35-unit accounting budget.
    auto state = nominal_state();
    state.hydration_pct = 40.0;  // Previously selected the minimum-rate exception.
    monitor.update_volume(0.25, 139.5); // 34.875, exactly 0.125 remaining.
    const auto last = monitor.evaluate(0.25, state, 2.0);
    require(near(last.approved_rate, 0.0625) && !last.passed,
            "partial remaining budget not enforced or nominal minimum raised ceiling");
    require(has_flag(last, "VOLUME_BUDGET_LIMITED") &&
            has_flag(last, "NOMINAL_MIN_RATE_UNAVAILABLE"),
            "partial-budget limitation flags missing");
    monitor.update_volume(last.approved_rate, 2.0);
    require(near(monitor.get_cumulative_volume(), 35.0), "budget boundary not reached exactly");
    const auto exhausted = monitor.evaluate(0.25, state, 1.0);
    require(near(exhausted.approved_rate, 0.0) && near(exhausted.max_allowed_rate, 0.0) &&
            !exhausted.passed && has_flag(exhausted, "VOLUME_BUDGET_EXHAUSTED"),
            "positive simulation output after budget exhaustion");
    monitor.update_volume(exhausted.approved_rate, 1.0);
    require(near(monitor.get_cumulative_volume(), 35.0), "exhausted budget increased");

    // An external/preloaded accounting overshoot must not be hidden by a clamp.
    monitor.update_volume(1.0, 1.0);
    require(near(monitor.get_cumulative_volume(), 36.0), "accounting hid an actual overshoot");
    require(near(monitor.evaluate(0.25, state, 1.0).approved_rate, 0.0),
            "positive output after recorded overshoot");
    monitor.reset_24h_counter();
    require(near(monitor.get_cumulative_volume(), 0.0), "explicit epoch reset failed");
    std::cout << "test_absolute_volume_budget_and_nominal_minimum passed\n";
}

void test_invalid_input_and_profile_bounds() {
    const double nan = std::numeric_limits<double>::quiet_NaN();
    SafetyMonitor monitor(profile_for_test());
    const auto state = nominal_state();
    for (const double dt : {0.0, -1.0, nan}) {
        const auto result = monitor.evaluate(1.0, state, dt);
        require(!result.input_valid && !result.passed && near(result.approved_rate, 0.0) &&
                has_flag(result, "INVALID_SIMULATION_INPUT"), "invalid time interval accepted");
    }
    require(!monitor.evaluate(nan, state, 1.0).input_valid, "nonfinite demand accepted");
    auto unchecked = state;
    unchecked.input_valid = false;
    require(!monitor.evaluate(1.0, unchecked, 1.0).input_valid,
            "unchecked finite state admitted");
    auto bad_range = state;
    bad_range.risk_score = -0.1;
    require(!monitor.evaluate(1.0, bad_range, 1.0).input_valid,
            "invalid derived range admitted");
    auto invalid = state;
    invalid.risk_score = nan;
    require(!monitor.evaluate(1.0, invalid, 1.0).input_valid, "nonfinite state accepted");
    monitor.update_volume(nan, 1.0);
    require(!monitor.evaluate(1.0, state, 1.0).input_valid, "unknown accounting treated as valid");
    monitor.reset_24h_counter();
    require(monitor.evaluate(1.0, state, 1.0).input_valid, "explicit accounting reset failed");

    auto prof = profile_for_test();
    prof.max_safe_infusion_rate = 100.0;
    SafetyMonitor bounded(prof);
    require(near(bounded.evaluate(2.0, state, 1.0).approved_rate, 1.5),
            "profile exceeded configured maximum");
    prof.max_safe_infusion_rate = 0.0;
    SafetyMonitor no_positive_output(prof);
    require(near(no_positive_output.evaluate(1.0, state, 1.0).approved_rate, 0.0),
            "zero profile ceiling was raised");
    std::cout << "test_invalid_input_and_profile_bounds passed\n";
}

void test_controller_uses_approved_interval() {
    const auto profile = profile_for_test();
    AdaptiveController controller(profile);
    StateEstimator estimator;
    SafetyMonitor monitor(profile);
    auto state = nominal_state();
    state.hydration_pct = 100.0;
    state.coherence_sigma = 0.1;
    monitor.update_volume(1.0, 1.0);
    const auto limited = controller.decide(state, monitor, estimator, 1.0);
    require(near(limited.infusion_ml_per_min, 0.7) && limited.safety_override,
            "controller ignored approved lower slew bound");
    const auto invalid = controller.decide(state, monitor, estimator, 0.0);
    require(near(invalid.infusion_ml_per_min, 0.0) && invalid.safety_override &&
            near(invalid.confidence, 0.0),
            "controller did not abstain on malformed simulation interval");

    // Hard cap must take precedence over the downward slew lower bound.
    state.cardiac_reserve = 0.0;
    state.hydration_pct = 10.0;
    state.energy_T = 0.0;
    state.coherence_sigma = 1.0;
    const auto conflict = controller.decide(state, monitor, estimator, 1.0);
    require(conflict.infusion_ml_per_min <= 0.5 && conflict.safety_override &&
            conflict.warning_flags.find("RATE_CHANGE_PREEMPTED") != std::string::npos,
            "controller did not report/preempt incompatible constraints");
    std::cout << "test_controller_uses_approved_interval passed\n";
}

int main() {
    test_volume_limit();
    test_cardiac_reserve();
    test_symmetric_slew_and_status();
    test_hard_ceiling_preempts_slew();
    test_absolute_volume_budget_and_nominal_minimum();
    test_invalid_input_and_profile_bounds();
    test_controller_uses_approved_interval();
    return 0;
}
