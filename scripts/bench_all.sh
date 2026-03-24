#!/bin/bash

set -e

echo "Running all benchmark scenarios..."

CONFIG="configs/cluster.dev.yaml"

echo "Scenario: No cache baseline"
python -c "from kvpilot.benchmark.runner import run_benchmark_sync; run_benchmark_sync('$CONFIG', 'no_cache')"

echo ""
echo "Scenario: Remote cache only"
python -c "from kvpilot.benchmark.runner import run_benchmark_sync; run_benchmark_sync('$CONFIG', 'remote_only')"

echo ""
echo "Scenario: Local + Remote cache"
python -c "from kvpilot.benchmark.runner import run_benchmark_sync; run_benchmark_sync('$CONFIG', 'local_and_remote')"

echo ""
echo "All benchmarks complete! Results saved to ./results/"
