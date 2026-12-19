// Copyright (c) Don Michael Feeney Jr.
// Licensed under the MIT License.

#include "SafetyMonitor.hpp"
#include "config_defaults.hpp"
#include <algorithm>
#include <sstream>
#include <cmath>

namespace ivsys {

SafetyMonitor::SafetyMonitor(const PatientProfile& prof)
    : profile(prof), cumulative_volume_ml(0.0) {
    max_volume_24h_ml = profile.weight_kg * config::DAILY_VOLUME_PER_KG_ML;
    if (profile.cardiac_condition) max_volume_24h_ml *= config::CARDIAC_CONDITION_VOLUME_FACTOR;
    if (profile.renal_impairment) max_volume_24h_ml *= config::RENAL_IMPAIRMENT_VOLUME_FACTOR;
}

SafetyMonitor::SafetyCheck SafetyMonitor::evaluate(double requested_rate, const PatientState& state, double dt_minutes) {
    SafetyCheck result{};
    std::ostringstream warnings;

    // This is a synthetic command admissibility check, not clinical advice.
    // A malformed request, state, profile, or accounting interval has no
    // qualified positive output. The zero output is simulation abstention.
    if (!state.input_valid || !accounting_valid || !std::isfinite(cumulative_volume_ml) ||
        !std::isfinite(max_volume_24h_ml) || max_volume_24h_ml <= 0.0 ||
        !std::isfinite(profile.max_safe_infusion_rate) || profile.max_safe_infusion_rate < 0.0 ||
        !std::isfinite(profile.baseline_hr_bpm) || profile.baseline_hr_bpm < 0.0 ||
        !std::isfinite(requested_rate) || requested_rate < 0.0 ||
        !std::isfinite(dt_minutes) || dt_minutes <= 0.0 ||
        !std::isfinite(state.hydration_pct) || !std::isfinite(state.heart_rate_bpm) ||
        !std::isfinite(state.cardiac_reserve) || !std::isfinite(state.risk_score) ||
        !std::isfinite(state.energy_T) || !std::isfinite(state.metabolic_load) ||
        !std::isfinite(state.coherence_sigma) || !std::isfinite(state.uncertainty) ||
        !std::isfinite(state.energy_T_absolute) || !std::isfinite(state.estimated_flow_velocity_cm_s) ||
        !std::isfinite(state.flow_efficiency) ||
        state.hydration_pct < 0.0 || state.hydration_pct > 100.0 || state.heart_rate_bpm < 0.0 ||
        state.energy_T < 0.0 || state.energy_T > 1.0 ||
        state.cardiac_reserve < 0.0 || state.cardiac_reserve > 1.0 ||
        state.risk_score < 0.0 || state.risk_score > 1.0 ||
        state.metabolic_load < 0.0 || state.metabolic_load > 1.0 ||
        state.coherence_sigma < 0.0 || state.coherence_sigma > 1.0 ||
        state.uncertainty < 0.0 || state.uncertainty > 1.0 ||
        state.energy_T_absolute < 0.0 || state.estimated_flow_velocity_cm_s < 0.0 ||
        state.flow_efficiency < 0.0 || state.flow_efficiency > 1.0) {
        result.warnings = "INVALID_SIMULATION_INPUT";
        return result;
    }

    result.input_valid = true;

    // Independent hard ceilings. No nominal minimum or slew rule may
    // increase these caps. The configured maximum also bounds profile input.
    double upper = std::min(profile.max_safe_infusion_rate, config::MAX_INFUSION_RATE_ML_MIN);

    double slew_lower = 0.0;
    double slew_upper = config::MAX_INFUSION_RATE_ML_MIN;
    if (!recent_rates.empty()) {
        const double previous = recent_rates.back();
        slew_lower = std::max(0.0, previous - MAX_RATE_CHANGE);
        slew_upper = previous + MAX_RATE_CHANGE;
    }

    // Retain the existing approach throttle, including demand that would be
    // raised by the lower slew bound. Also enforce the actual remaining
    // budget over the proposed interval (an explicit accounting epoch).
    const double demand = std::max(requested_rate, slew_lower);
    const double projected_volume = cumulative_volume_ml + demand * dt_minutes;
    if (projected_volume > max_volume_24h_ml * config::VOLUME_APPROACH_FRACTION) {
        upper = std::min(upper, config::VOLUME_LIMIT_RATE_CAP);
        warnings << "VOLUME_LIMIT_APPROACH ";
    }
    const double remaining = std::max(0.0, max_volume_24h_ml - cumulative_volume_ml);
    const double budget_upper = remaining / dt_minutes;
    if (remaining == 0.0) {
        warnings << "VOLUME_BUDGET_EXHAUSTED ";
    } else if (budget_upper < upper) {
        warnings << "VOLUME_BUDGET_LIMITED ";
    }
    upper = std::min(upper, budget_upper);

    if (state.cardiac_reserve < MIN_CARDIAC_RESERVE) {
        upper = std::min(upper, config::LOW_CARDIAC_RATE_CAP);
        warnings << "LOW_CARDIAC_RESERVE ";
    }
    if (state.risk_score > MAX_RISK_THRESHOLD) {
        upper = std::min(upper, config::HIGH_RISK_RATE_CAP);
        warnings << "HIGH_RISK_STATE ";
    }
    if (profile.baseline_hr_bpm > 0.0 &&
        state.heart_rate_bpm > profile.baseline_hr_bpm * config::TACHYCARDIA_HR_MULTIPLIER) {
        upper = std::min(upper, config::TACHYCARDIA_RATE_CAP);
        warnings << "TACHYCARDIA_DETECTED ";
    }

    // Intersect the hard ceilings with the symmetric per-cycle slew
    // interval. When the lower slew bound exceeds a hard ceiling, report
    // the incompatibility and do not force an output beyond the ceiling.
    result.max_allowed_rate = std::min(upper, slew_upper);
    const bool slew_preempted = slew_lower > result.max_allowed_rate;
    if (slew_preempted) {
        result.min_allowed_rate = 0.0;
        warnings << "RATE_CHANGE_PREEMPTED ";
    } else {
        result.min_allowed_rate = slew_lower;
        if (!recent_rates.empty() &&
            (requested_rate < slew_lower || requested_rate > slew_upper)) {
            warnings << "RATE_CHANGE_LIMITED ";
        }
    }
    if (result.max_allowed_rate < config::MIN_INFUSION_RATE_ML_MIN) {
        warnings << "NOMINAL_MIN_RATE_UNAVAILABLE ";
    }

    result.approved_rate = std::clamp(requested_rate, result.min_allowed_rate,
                                      result.max_allowed_rate);
    result.passed = !slew_preempted && (result.approved_rate == requested_rate);
    result.warnings = warnings.str();
    return result;
}

void SafetyMonitor::update_volume(double rate_ml_per_min, double duration_min) {
    // Account for the actual supplied simulated amount; never silently
    // erase an overshoot. Invalid accounting remains unqualified until
    // an explicit reset, rather than treating unknown delivery as zero.
    if (!std::isfinite(rate_ml_per_min) || rate_ml_per_min < 0.0 ||
        !std::isfinite(duration_min) || duration_min <= 0.0 ||
        !std::isfinite(cumulative_volume_ml + rate_ml_per_min * duration_min)) {
        accounting_valid = false;
        return;
    }
    cumulative_volume_ml += rate_ml_per_min * duration_min;
    recent_rates.push_back(rate_ml_per_min);
    if (recent_rates.size() > 20) recent_rates.pop_front();
}

void SafetyMonitor::reset_24h_counter() {
    cumulative_volume_ml = 0.0;
    accounting_valid = true;
}

double SafetyMonitor::get_cumulative_volume() const { return cumulative_volume_ml; }

} // namespace ivsys
