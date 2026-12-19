CXX ?= c++
CXXFLAGS := -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror
SOURCES := verification_engine.cpp test_engine.cpp
HEADERS := verification_engine.hpp exact_rational.hpp
.PHONY: evidence test sanitize clean
test_engine: $(SOURCES) $(HEADERS)
	$(CXX) $(CXXFLAGS) $(SOURCES) -o $@
evidence: test_engine
	python3 reference.py --output reference_evidence.generated.json
	./test_engine
	./test_engine --json > engine_evidence.generated.json
	python3 crosscheck.py reference_evidence.generated.json engine_evidence.generated.json
test: evidence
	python3 reference.py --check reference_evidence.json
	python3 -c 'import json; a=json.load(open("engine_evidence.json")); b=json.load(open("engine_evidence.generated.json")); exit(0 if a==b else "exact engine evidence mismatch")'
sanitize:
	$(CXX) -std=c++17 -O1 -g -Wall -Wextra -Wpedantic -Werror -fsanitize=address,undefined -fno-omit-frame-pointer $(SOURCES) -o test_engine_sanitized
	./test_engine_sanitized
clean:
	rm -f test_engine test_engine_sanitized *.generated.json
