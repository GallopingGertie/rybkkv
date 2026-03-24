#!/bin/bash

set -e

echo "Running smoke test..."

CONFIG="configs/cluster.dev.yaml"

cleanup() {
    echo "Cleaning up..."
    pkill -f "kvpilot.controller.app" || true
    pkill -f "kvpilot.datanode.app" || true
    sleep 1
}

trap cleanup EXIT

cleanup

echo "Starting controller..."
python -m kvpilot.tools.cluster start-controller --config $CONFIG &
sleep 3

echo "Starting datanodes..."
python -m kvpilot.tools.cluster start-datanode --config $CONFIG --node-id node1 &
sleep 2
python -m kvpilot.tools.cluster start-datanode --config $CONFIG --node-id node2 &
sleep 2

echo "Running quick workload..."
python -c "
import asyncio
from kvpilot.sdk.client import KVCacheClient
from kvpilot.common.models import ComputeBackedGetRequest

async def test():
    client = KVCacheClient('http://127.0.0.1:18080')
    
    req = ComputeBackedGetRequest(
        tenant='test',
        model_id='model1',
        version='v1',
        tokenizer_id='default',
        prefix_hash='prefix_0',
        chunk_id=0,
        value_size_bytes=1024,
        model_size_tag='7b',
        tokens=100,
    )
    
    # First call should recompute
    resp1 = await client.get_or_compute(req)
    assert resp1.source.value == 'recompute', f'Expected recompute, got {resp1.source}'
    
    # Second call should hit cache
    resp2 = await client.get_or_compute(req)
    assert resp2.source.value in ['local_hit', 'remote_hit'], f'Expected cache hit, got {resp2.source}'
    
    print('✓ Smoke test passed!')
    print(f'  First call: {resp1.source.value} ({resp1.latency_ms:.2f}ms)')
    print(f'  Second call: {resp2.source.value} ({resp2.latency_ms:.2f}ms)')

asyncio.run(test())
"

echo ""
echo "Smoke test complete!"
