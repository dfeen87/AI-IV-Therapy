// Copyright (c) Don Michael Feeney Jr.
// Licensed under the MIT License.

#include "AdaptiveController.hpp"
#include "Utils.hpp"
#include "config_defaults.hpp"
#include <sstream>
#include <iomanip>
#include <algorithm>
#include <cmath>

namespace ivsys {

double AdaptiveController::calculate_base_rate(const PatientState& state) {
    double hydration_deficit = (100.0 - state.hydration_pct) / 100.0;
    double hydration_urgency = hydration_deficit < 0.5 ?
        hydration_deficit : Utils::sigmoid(hydration_deficit, 0.5, 5.0);

    double energy_gap = 1.0 - state.energy_T;
    double energy_need = energy_gap * (1.0 + 0.5 * state.metabolic_load);

    double risk_amplifier = 1.0 + 0.5 * state.risk_score;

    double base = 0.4 + 1.4 * Utils::clamp(
        (0.6 * hydration_urgency + 0.4 * energy_need) * risk_amplifier,
        0.0, 1.0
    );

    return base;
}

double AdaptiveController::apply_coherence_modulation(double base_rate, const PatientState& state) {
    return base_rate * state.coherence_sigma;
}

double AdaptiveController::apply_cardiac_limiting(double rate, const PatientState& state) {
    if (state.cardiac_reserve < config::CARDIAC_LIMIT_THRESHOLD) {
        double scaling = config::CARDIAC_SCALING_BASE + config::CARDIAC_SCALING_RANGE *
            Utils::sigmoid(state.cardiac_reserve, config::CARDIAC_LIMIT_THRESHOLD, config::CARDIAC_SIGMOID_STEEPNESS);
        return rate * scaling;
    }
    return rate;
}

std::string AdaptiveController::generate_rationale(const PatientState& state, double rate,
                               bool safety_limited, bool predictive_boost) {
    std::ostringstream oss;
    oss << std::fixed << std::setprecision(2);
    oss << "H=" << state.hydration_pct << "% ";
    oss << "E_T=" << state.energy_T << " ";
    oss << "T=" << state.energy_T_absolute << "W/kg ";
    oss << "R=" << state.risk_score << " ";
    oss << "C_res=" << state.cardiac_reserve << " ";
    oss << "σ=" << state.coherence_sigma << " ";
    oss << "v=" << state.estimated_flow_velocity_cm_s << "cm/s ";
    oss << "G(v)=" << state.flow_efficiency << " ";
    oss << "E_src=" << energy_proxy_source_name(state.energy_proxy_source) << " ";
    oss << "u=" << rate << "ml/min";
    if (safety_limited) oss << " [SAFETY_LIM]";
    if (predictive_boost) oss << " [PRED_BOOST]";
    return oss.str();
}

AdaptiveController::AdaptiveController(const PatientProfile& prof)
    : profile(prof), last_command(0.4) {}

ControlOutput AdaptiveController::decide(const PatientState& state, SafetyMonitor& safety,
                    StateEstimator& estimator, double dt_minutes) {
    ControlOutput output;
    bool predictive_boost = false;
    if (!state.input_valid) {
        const auto check = safety.evaluate(0.0, state, dt_minutes);
        output.safety_override = true;
        output.warning_flags = check.warnings;
        output.rationale = "Unqualified simulation input; estimate unavailable";
        last_command = output.infusion_ml_per_min;
        return output;
    }

    // Step 1: Calculate desired rate
    double desired_rate = calculate_base_rate(state);

    // Step 2: Predictive control
    auto predicted = estimator.predict_forward(config::PREDICTION_HORIZON_MIN);
    if (predicted.has_value() && predicted->hydration_pct < config::PREDICTIVE_HYDRATION_THRESHOLD) {
        desired_rate *= config::PREDICTIVE_BOOST_MULTIPLIER;
        predictive_boost = true;
    }

    // Step 3: Apply modulation
    desired_rate = apply_coherence_modulation(desired_rate, state);
    desired_rate = apply_cardiac_limiting(desired_rate, state);

    // Step 4: A nominal simulation target, not a mandatory minimum.
    // The independent monitor enforces the actual interval and hard caps.
    if (std::isfinite(desired_rate)) {
        desired_rate = std::max(config::MIN_INFUSION_RATE_ML_MIN, desired_rate);
    }

    // Step 5: Use the approved result (both lower and upper limits).
    const auto safety_check = safety.evaluate(desired_rate, state, dt_minutes);
    const bool safety_limited = !safety_check.passed;
    desired_rate = safety_check.approved_rate;

    // Step 6: Final simulation output. Confidence is a heuristic only.
    output.infusion_ml_per_min = desired_rate;
    output.confidence = safety_check.input_valid && std::isfinite(state.uncertainty)
        ? std::clamp(1.0 - state.uncertainty, 0.0, 1.0) : 0.0;
    output.rationale = generate_rationale(state, desired_rate, safety_limited, predictive_boost);
    output.safety_override = !safety_check.passed;
    output.warning_flags = safety_check.warnings;

    last_command = desired_rate;
    return output;
}

} // namespace ivsys
