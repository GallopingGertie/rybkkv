#!/bin/bash

set -e

echo "=== Starting RybkKV Local Cluster for vLLM Integration ==="

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

cd "$PROJECT_ROOT"

echo "Starting controller..."
python -m kvpilot.controller.app \
    --host 0.0.0.0 \
    --port 7000 \
    --config configs/cluster.dev.yaml &

CONTROLLER_PID=$!
echo "Controller started with PID $CONTROLLER_PID"

sleep 2

echo "Starting datanode 1..."
python -m kvpilot.datanode.app \
    --node-id dn1 \
    --host 0.0.0.0 \
    --port 7001 \
    --data-dir /tmp/kvpilot/dn1 \
    --max-bytes 10737418240 \
    --controller-url http://localhost:7000 \
    --config configs/cluster.dev.yaml &

DN1_PID=$!
echo "DataNode 1 started with PID $DN1_PID"

sleep 1

echo "Starting datanode 2..."
python -m kvpilot.datanode.app \
    --node-id dn2 \
    --host 0.0.0.0 \
    --port 7002 \
    --data-dir /tmp/kvpilot/dn2 \
    --max-bytes 10737418240 \
    --controller-url http://localhost:7000 \
    --config configs/cluster.dev.yaml &

DN2_PID=$!
echo "DataNode 2 started with PID $DN2_PID"

echo ""
echo "=== Cluster Started ==="
echo "Controller: http://localhost:7000"
echo "DataNode 1: http://localhost:7001"
echo "DataNode 2: http://localhost:7002"
echo ""
echo "Environment variables for vLLM:"
echo "export RYBKKV_CONTROLLER_URL=http://localhost:7000"
echo ""
echo "Press Ctrl+C to stop all services"

trap "kill $CONTROLLER_PID $DN1_PID $DN2_PID 2>/dev/null; exit" INT TERM

wait
