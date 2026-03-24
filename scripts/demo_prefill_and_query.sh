#!/bin/bash

set -e

echo "Running prefill and query demo..."

CONFIG="configs/cluster.dev.yaml"

echo "Step 1: Prefilling hot keys..."
python -m kvpilot.tools.prefill run \
  --cluster $CONFIG \
  --namespace default:model1:v1:default \
  --num-keys 1000 \
  --prefill-fraction 0.30 \
  --value-size 262144 \
  --model-size-tag 32b

echo ""
echo "Step 2: Running query workload..."
python -m kvpilot.benchmark.runner run \
  --config $CONFIG \
  --scenario local_and_remote

echo ""
echo "Demo complete!"
