#!/bin/bash

set -e

echo "=== RybkKV vLLM Integration Smoke Test ==="

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

cd "$PROJECT_ROOT"

echo "Step 1: Starting RybkKV cluster..."
./scripts/run_local_cluster_vllm.sh &
CLUSTER_PID=$!

sleep 5

echo "Step 2: Checking cluster health..."
curl -f http://localhost:7000/health || { echo "Controller not healthy"; kill $CLUSTER_PID; exit 1; }
curl -f http://localhost:7001/health || { echo "DataNode 1 not healthy"; kill $CLUSTER_PID; exit 1; }

echo "Step 3: Running validation..."
python3 -m kvpilot.integrations.vllm.validate || { echo "Validation failed"; kill $CLUSTER_PID; exit 1; }

echo "Step 4: Testing block codec..."
pytest tests/test_block_codec_roundtrip.py -v || { echo "Block codec tests failed"; kill $CLUSTER_PID; exit 1; }

echo ""
echo "=== Smoke Test Passed! ==="
echo ""
echo "Next steps to test with real vLLM:"
echo "1. Install vLLM: pip install vllm==0.18.0"
echo "2. Run: ./scripts/run_vllm_single_remote.sh"
echo ""

kill $CLUSTER_PID
