// Copyright (c) Don Michael Feeney Jr.
// Licensed under the MIT License.

#pragma once

#include "iv_system_types.hpp"
#include "config_defaults.hpp"
#include <deque>
#include <chrono>
#include <string>

namespace ivsys {

class SafetyMonitor {
private:
    PatientProfile profile;
    double cumulative_volume_ml;
    double max_volume_24h_ml;
    std::deque<double> recent_rates;
    bool accounting_valid = true;
    // Removed internal time state 'last_check' to make evaluate pure/stateless regarding time

    static constexpr double MAX_RATE_CHANGE     = config::MAX_RATE_CHANGE_ML_MIN;
    static constexpr double MIN_CARDIAC_RESERVE = config::MIN_CARDIAC_RESERVE;
    static constexpr double MAX_RISK_THRESHOLD  = config::HIGH_RISK_THRESHOLD;

public:
    SafetyMonitor(const PatientProfile& prof);

    struct SafetyCheck {
        // Only means the request was admitted unchanged without a slew conflict.
        bool passed = false;
        double max_allowed_rate = 0.0;
        std::string warnings;
        double min_allowed_rate = 0.0;
        double approved_rate = 0.0;
        bool input_valid = false;
    };

    // Updated to accept explicit time delta (dt_minutes)
    SafetyCheck evaluate(double requested_rate, const PatientState& state, double dt_minutes);

    // Record the actual simulated volume for a completed, positive interval.
    void update_volume(double rate_ml_per_min, double duration_min);

    // Explicit accounting-epoch reset; not an automatically rolling 24-hour window.
    void reset_24h_counter();

    double get_cumulative_volume() const;
};

} // namespace ivsys
