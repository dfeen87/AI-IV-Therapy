// Standalone deterministic synthetic baseline-core qualification only.
// No shadow/worker/ledger include or input channel. No device interface.
#include "../../src/simulation_engine.hpp"
#include "../../src/StateEstimator.hpp"
#include "../../src/AdaptiveController.hpp"
#include "../../src/SafetyMonitor.hpp"
#include "../../src/precision_spine/PrecisionSpine.hpp"
#include "../../src/domains/metabojoint_domain.hpp"
#include "../../src/config_defaults.hpp"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <limits>
#include <locale>
#include <sstream>
#include <stdexcept>
#include <string>

namespace {
using namespace ivsys;
constexpr int ticks = 64;
constexpr const char* source_checkpoint = "0ad992fe75bd98a259dc4a20ed1467759f03ad9a";

void str(std::ostream& out, const std::string& text) {
    out << '"';
    constexpr char hex[]="0123456789abcdef";
    for (unsigned char c : text) {
        if (c == '"' || c == '\\') out << '\\' << static_cast<char>(c);
        else if (c < 32) out << "\\u00" << hex[c>>4] << hex[c&15];
        else out << static_cast<char>(c);
    }
    out << '"';
}

void number(std::ostream& out, double value) {
    // IEEE finite double round trip via max_digits10, not display precision.
    // Explicit tokens only for nonfinite malformed telemetry fixtures.
    if (std::isnan(value)) { str(out,"nan"); return; }
    if (!std::isfinite(value)) { str(out,std::signbit(value)?"-inf":"inf"); return; }
    std::ostringstream repr;
    repr.imbue(std::locale::classic());
    repr << std::setprecision(std::numeric_limits<double>::max_digits10) << value;
    str(out,repr.str());
}
void boolean(std::ostream& out,bool b) { out << (b?"true":"false"); }

void nums(std::ostream& out,std::initializer_list<double> values) {
    bool first=true;
    for (double v:values) {
        if (!first) out << ',';
        first=false;
        number(out,v);
    }
}

void state(std::ostream& out,const PatientState& s) {
    out << '[';
    nums(out,{s.hydration_pct,s.heart_rate_bpm,s.coherence_sigma,s.energy_T,
              s.energy_T_absolute,s.metabolic_load,s.cardiac_reserve,s.risk_score,
              s.estimated_flow_velocity_cm_s,s.flow_efficiency,s.uncertainty});
    out << ','; boolean(out,s.input_valid); out << ',';
    str(out,energy_proxy_source_name(s.energy_proxy_source)); out << ']';
}

void telemetry(std::ostream& out,const Telemetry& t) {
    out << '[' << std::chrono::duration_cast<std::chrono::milliseconds>(
        t.timestamp.time_since_epoch()).count() << ',';
    nums(out,{t.hydration_pct,t.heart_rate_bpm,t.temp_celsius,t.blood_loss_idx,
              t.fatigue_idx,t.anxiety_idx,t.signal_quality,t.spo2_pct,t.lactate_mmol,
              t.cardiac_output_L_min,t.vault_mesh_size_nm,t.vault_payload_pct});
    out << ',';boolean(out,t.vault_cage_breached);out << ']';
}

void flow(std::ostream& out,const precision_spine::TreatmentFlow& f) {
    out << '[';state(out,f.state);out << ',';number(out,f.desired_rate);
    out << ',';number(out,f.confidence);out << ',';boolean(out,f.is_valid);
    out << ',';boolean(out,f.fallback_triggered);out << ']';
}

void command(std::ostream& out,const ControlOutput& c) {
    if (!std::isfinite(c.infusion_ml_per_min) || !std::isfinite(c.confidence))
        throw std::runtime_error("nonfinite command in synthetic qualification");
    out << "{\"infusion_ml_per_min\":";number(out,c.infusion_ml_per_min);
    out << ",\"confidence\":";number(out,c.confidence);
    out << ",\"rationale\":";str(out,c.rationale);
    out << ",\"safety_override\":";boolean(out,c.safety_override);
    out << ",\"warning_flags\":";str(out,c.warning_flags);out << '}';
}

void vault_state(std::ostream& out,const ai_iv::domains::metabojoint::MetaboJointVault& v) {
    out << '[';number(out,v.get_mesh_size());out << ',';
    number(out,v.get_payload_remaining());out << ',';
    boolean(out,v.is_steric_cage_breached());out << ']';
}

void run(const std::string& scenario,bool perturb) {
    // Synthetic numerical initial conditions; not a patient or treatment.
    PatientProfile p{};
    p.weight_kg=scenario=="accounting"?1.0:70.0;
    p.age_years=45.0;p.baseline_hr_bpm=70.0;p.max_safe_infusion_rate=1.5;
    p.current_tissue_perfusion=0.8;
    SimulationEngine generator;
    StateEstimator estimator;
    AdaptiveController controller(p);
    SafetyMonitor safety(p);
    ai_iv::domains::metabojoint::MetaboJointVault vault;
    double rate=0.4;
    long long logical_ms=0, previous_ms=0;
    std::ostringstream trace;
    trace.imbue(std::locale::classic());
    trace << "{\"schema\":\"ai-iv.shadow.baseline.trace.v1\",\"scenario\":";
    str(trace,scenario);trace << ",\"source_commit\":";str(trace,source_checkpoint);
    trace << ",\"ticks\":" << ticks << ",\"perturb\":";boolean(trace,perturb);
    trace << "}\n";
    for(int tick=0;tick<ticks;++tick) {
        const bool reset=scenario=="accounting" && (tick==16 || tick==34 || tick==52);
        const double previous_volume=safety.get_cumulative_volume();
        if(reset) safety.reset_24h_counter();
        const double before=safety.get_cumulative_volume();
        double dt=config::CONTROL_PERIOD_SEC/60.0;
        if(scenario=="accounting") {
            dt=30.0;
            if(tick==14) dt=-1.0;
            if(tick==32) dt=0.0;
        }
        // Clock is fixture-defined, even on an invalid accounting interval.
        logical_ms += (dt>0 ? static_cast<long long>(std::llround(dt*60000.0)) : 200);
        long long observation_ms=logical_ms;
        if(scenario=="malformed") {
            if(tick==39) observation_ms=previous_ms;
            if(tick==40) observation_ms=previous_ms-200;
        }
        previous_ms=observation_ms;
        Telemetry m=generator.generate_telemetry(static_cast<double>(logical_ms)/1000.0);
        m.timestamp=std::chrono::steady_clock::time_point(
            std::chrono::duration_cast<std::chrono::steady_clock::duration>(
                std::chrono::milliseconds(observation_ms)));
        if(scenario=="malformed") {
            switch(tick) {
                case 5: m.hydration_pct=std::numeric_limits<double>::quiet_NaN();break;
                case 11: m.signal_quality=-1.0;break;
                case 18: m.spo2_pct=std::numeric_limits<double>::infinity();break;
                case 25: m.blood_loss_idx=2.0;break;
                case 32: m.lactate_mmol=-1.0;break;
                default: break;
            }
        }
        if(perturb && tick==12) {
            // Changed exogenous synthetic input for positive control only.
            m.hydration_pct=5.0;m.heart_rate_bpm=200.0;m.signal_quality=0.1;
        }
        const Telemetry raw=m;
        const bool raw_valid=valid_simulation_telemetry(m);
        // Preserve core ordering and actual ancillary synthetic vault code.
        // For accounting stress, vault uses the canonical simulator tick,
        // not a malformed/accelerated accounting interval.
        if(raw_valid) {
            const double ph=std::clamp(7.4-(m.lactate_mmol-1.0)*0.18,6.2,7.6);
            const double activity=std::clamp(0.15+m.fatigue_idx*0.6+m.blood_loss_idx*0.4,0.0,1.0);
            vault.update_telemetry(ph,activity);
            vault.tick_elution(config::CONTROL_PERIOD_SEC);
            m.vault_mesh_size_nm=vault.get_mesh_size();
            m.vault_payload_pct=vault.get_payload_remaining();
            m.vault_cage_breached=vault.is_steric_cage_breached();
        }
        const double prior_rate=rate;
        const auto estimated=estimator.estimate(m,p,rate);
        const auto routed=precision_spine::dose_route(estimated);
        const auto clean=precision_spine::reject_noise(routed);
        const auto validated=precision_spine::fallback_floor(clean);
        // To observe a forecast without adding a call on the controller's
        // estimator instance, probe only its copied state.
        auto estimator_copy=estimator;
        const auto forecast=estimator_copy.predict_forward(config::PREDICTION_HORIZON_MIN);
        const auto output=controller.decide(validated,safety,estimator,dt);
        rate=output.infusion_ml_per_min;
        safety.update_volume(rate,dt);
        const auto& history=estimator.get_history();
        trace << "{\"tick\":"<<tick<<",\"logical_ms\":"<<logical_ms<<",\"dt_minutes\":";
        number(trace,dt);trace << ",\"reset\":";boolean(trace,reset);
        trace << ",\"raw_valid\":";boolean(trace,raw_valid);
        trace << ",\"raw\":";telemetry(trace,raw);trace << ",\"measurement\":";telemetry(trace,m);
        trace << ",\"estimated\":";state(trace,estimated);
        trace << ",\"routed\":";flow(trace,routed);trace << ",\"clean\":";flow(trace,clean);
        trace << ",\"validated\":";state(trace,validated);
        trace << ",\"history\":[";
        bool first=true;
        for(const auto& h:history){if(!first) trace<<',';first=false;state(trace,h);}
        trace << "],\"forecast\":";
        if(forecast) state(trace,*forecast); else trace<<"null";
        trace << ",\"prior_rate\":";number(trace,prior_rate);
        trace << ",\"command\":";command(trace,output);
        trace << ",\"volume_pre_reset\":";number(trace,previous_volume);
        trace << ",\"volume_before\":";number(trace,before);
        trace << ",\"volume_after\":";number(trace,safety.get_cumulative_volume());
        trace << ",\"vault\":";vault_state(trace,vault);trace << "}\n";
    }
    // Emit once, only after the completed finite baseline trace.
    std::cout << trace.str();
}
} // namespace

int main(int argc,char** argv) {
    if(argc<2 || argc>3) return 2;
    std::string scenario=argv[1];
    if(scenario!="nominal" && scenario!="malformed" && scenario!="accounting") return 2;
    const bool perturb=argc==3 && std::string(argv[2])=="perturb" && scenario=="nominal";
    if(argc==3 && !perturb) return 2;
    try {
        std::locale::global(std::locale::classic());
        run(scenario,perturb);
        return std::cout?0:3;
    } catch(const std::exception&) { std::cerr<<"synthetic trace failure\n";return 3; }
}
