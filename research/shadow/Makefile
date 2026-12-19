# Standalone offline research only; no controller build dependency.
CXX ?= c++
PYTHON ?= python3
WARN := -std=c++17 -Wall -Wextra -Wpedantic -Werror
ENGINE := ../identifiability/verification_engine.cpp
HEADERS := ../identifiability/verification_engine.hpp ../identifiability/exact_rational.hpp
SOURCES := replay_worker.cpp $(ENGINE)
SAN := -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer
# Avoid intermittent GCC ASan shadow-address/PIE collisions on Linux.
ifeq ($(shell uname -s),Linux)
SAN += -fno-pie -no-pie
endif
.PHONY: test sanitize clean
replay_worker: $(SOURCES) $(HEADERS)
	$(CXX) $(WARN) -O2 $(SOURCES) -o $@
replay_worker_sanitized: $(SOURCES) $(HEADERS)
	$(CXX) $(WARN) $(SAN) $(SOURCES) -o $@
test: replay_worker
	$(PYTHON) -B test_contract.py > stage1_evidence.generated.json
	cmp stage1_evidence.json stage1_evidence.generated.json
	$(PYTHON) -B test_replay.py --worker ./replay_worker > stage2_evidence.generated.json
	cmp stage2_evidence.json stage2_evidence.generated.json
	$(PYTHON) -B test_ledger.py --worker ./replay_worker > stage3_evidence.generated.json
	cmp stage3_evidence.json stage3_evidence.generated.json
sanitize: replay_worker_sanitized
	$(PYTHON) -B test_replay.py --worker ./replay_worker_sanitized > stage2_evidence.sanitized.json
	cmp stage2_evidence.json stage2_evidence.sanitized.json
	$(PYTHON) -B test_ledger.py --worker ./replay_worker_sanitized > stage3_evidence.sanitized.json
	cmp stage3_evidence.json stage3_evidence.sanitized.json
clean:
	rm -f replay_worker replay_worker_sanitized *.generated.json stage2_evidence.sanitized.json stage3_evidence.sanitized.json
