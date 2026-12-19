# Standalone offline research only; no controller build dependency.
CXX ?= c++
PYTHON ?= python3
WARN := -std=c++17 -Wall -Wextra -Wpedantic -Werror
ENGINE := ../identifiability/verification_engine.cpp
HEADERS := ../identifiability/verification_engine.hpp ../identifiability/exact_rational.hpp
SOURCES := replay_worker.cpp $(ENGINE)
CORE := ../../src/simulation_engine.cpp ../../src/StateEstimator.cpp ../../src/AdaptiveController.cpp ../../src/SafetyMonitor.cpp ../../src/precision_spine/PrecisionSpine.cpp
CORE_HEADERS := ../../src/simulation_engine.hpp ../../src/StateEstimator.hpp ../../src/AdaptiveController.hpp ../../src/SafetyMonitor.hpp ../../src/precision_spine/PrecisionSpine.hpp ../../src/precision_spine/TreatmentFlow.hpp ../../src/domains/metabojoint_domain.hpp ../../src/iv_system_types.hpp ../../src/config_defaults.hpp ../../src/Utils.hpp
SAN := -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer
# Avoid intermittent GCC ASan shadow-address/PIE collisions on Linux.
ifeq ($(shell uname -s),Linux)
SAN += -fno-pie -no-pie
endif
.PHONY: test sanitize audit qualify clean
replay_worker: $(SOURCES) $(HEADERS)
	$(CXX) $(WARN) -O2 $(SOURCES) -o $@
replay_worker_sanitized: $(SOURCES) $(HEADERS)
	$(CXX) $(WARN) $(SAN) $(SOURCES) -o $@
baseline_trace: baseline_trace.cpp $(CORE) $(CORE_HEADERS)
	$(CXX) $(WARN) -O2 baseline_trace.cpp $(CORE) -o $@
baseline_trace_sanitized: baseline_trace.cpp $(CORE) $(CORE_HEADERS)
	$(CXX) $(WARN) $(SAN) baseline_trace.cpp $(CORE) -o $@
test: replay_worker baseline_trace
	$(PYTHON) -B test_contract.py > stage1_evidence.generated.json
	cmp stage1_evidence.json stage1_evidence.generated.json
	$(PYTHON) -B test_replay.py --worker ./replay_worker > stage2_evidence.generated.json
	cmp stage2_evidence.json stage2_evidence.generated.json
	$(PYTHON) -B test_ledger.py --worker ./replay_worker > stage3_evidence.generated.json
	cmp stage3_evidence.json stage3_evidence.generated.json
	$(PYTHON) -B test_noninterference.py --baseline ./baseline_trace --worker ./replay_worker --runtime-out stage4_runtime.generated.json > stage4_evidence.generated.json
	cmp stage4_evidence.json stage4_evidence.generated.json
sanitize: replay_worker_sanitized baseline_trace_sanitized
	$(PYTHON) -B test_replay.py --worker ./replay_worker_sanitized > stage2_evidence.sanitized.json
	cmp stage2_evidence.json stage2_evidence.sanitized.json
	$(PYTHON) -B test_ledger.py --worker ./replay_worker_sanitized > stage3_evidence.sanitized.json
	cmp stage3_evidence.json stage3_evidence.sanitized.json
	$(PYTHON) -B test_noninterference.py --baseline ./baseline_trace_sanitized --worker ./replay_worker_sanitized --runtime-out stage4_runtime.sanitized.json > stage4_evidence.sanitized.json
	cmp stage4_evidence.json stage4_evidence.sanitized.json
# audit consumes the outputs of the preceding actual ordinary/sanitized runs.
audit:
	$(PYTHON) -B qualify.py > stage5_evidence.generated.json
	cmp stage5_evidence.json stage5_evidence.generated.json
qualify: test sanitize
	$(MAKE) audit
clean:
	rm -f replay_worker replay_worker_sanitized baseline_trace baseline_trace_sanitized *.generated.json stage2_evidence.sanitized.json stage3_evidence.sanitized.json stage4_evidence.sanitized.json stage4_runtime.sanitized.json
