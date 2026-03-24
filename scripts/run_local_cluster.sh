#!/bin/bash

set -e

echo "Starting KVPilot local cluster..."

CONFIG="configs/cluster.dev.yaml"

cleanup() {
    echo "Stopping cluster..."
    pkill -f "kvpilot.controller.app" || true
    pkill -f "kvpilot.datanode.app" || true
    sleep 1
}

trap cleanup EXIT

cleanup

echo "Starting controller..."
python -m kvpilot.tools.cluster start-controller --config $CONFIG &
CONTROLLER_PID=$!
sleep 2

echo "Starting datanodes..."
python -m kvpilot.tools.cluster start-datanode --config $CONFIG --node-id node1 &
NODE1_PID=$!
sleep 1

python -m kvpilot.tools.cluster start-datanode --config $CONFIG --node-id node2 &
NODE2_PID=$!
sleep 1

python -m kvpilot.tools.cluster start-datanode --config $CONFIG --node-id node3 &
NODE3_PID=$!
sleep 1

echo "Cluster started!"
echo "Controller: http://127.0.0.1:18080"
echo "Node1: http://127.0.0.1:18081"
echo "Node2: http://127.0.0.1:18082"
echo "Node3: http://127.0.0.1:18083"
echo ""
echo "Press Ctrl+C to stop the cluster"

wait
