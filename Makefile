# make build   everything that needs compiling, into build/
# make test    the Go tests and the pytest suite
# make results every experiment (about 10 minutes) and the figures

BUILD := build
CXX ?= g++
CXXFLAGS := -O2 -std=c++17 -Wall -Wextra

.PHONY: build test results clean go cpp rust java

build: go cpp rust java

go:
	@mkdir -p $(BUILD)
	cd framework && go build -o ../$(BUILD)/mrcoord ./cmd/mrcoord && go build -o ../$(BUILD)/mrworker ./cmd/mrworker

cpp:
	@mkdir -p $(BUILD)
	$(CXX) $(CXXFLAGS) -o $(BUILD)/wc_map_cpp apps/cpp/wc_map.cpp
	$(CXX) $(CXXFLAGS) -o $(BUILD)/wc_reduce_cpp apps/cpp/wc_reduce.cpp

rust:
	@mkdir -p $(BUILD)
	cd apps/rust && cargo build --release --quiet
	for b in wc_map wc_reduce pr_map pr_reduce; do cp apps/rust/target/release/$$b $(BUILD)/$${b}_rust; done

java:
	@mkdir -p $(BUILD)/java
	javac -d $(BUILD)/java apps/java/WcMap.java apps/java/WcReduce.java

test: build
	cd framework && go vet ./... && go test ./...
	python3 -m pytest -q

results: build
	python3 experiments/run_all.py

clean:
	rm -rf $(BUILD) artifacts apps/rust/target
