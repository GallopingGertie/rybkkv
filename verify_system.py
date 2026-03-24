#!/usr/bin/env python3

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("=" * 60)
print("KVPilot System Verification")
print("=" * 60)

print("\n1. Testing hash ring...")
try:
    from kvpilot.controller.ring import ConsistentHashRing
    from kvpilot.common.models import DataNodeInfo
    
    nodes = [
        DataNodeInfo(id="node1", host="127.0.0.1", port=8001, max_bytes=1000000, data_dir="/tmp/node1"),
        DataNodeInfo(id="node2", host="127.0.0.1", port=8002, max_bytes=1000000, data_dir="/tmp/node2"),
    ]
    ring = ConsistentHashRing(nodes, virtual_nodes=128)
    node = ring.get_node("test:model:v1", "key123")
    assert node is not None
    print("   ✓ Hash ring working")
except Exception as e:
    print(f"   ✗ Error: {e}")
    sys.exit(1)

print("\n2. Testing local cache...")
try:
    from kvpilot.sdk.local_cache import LocalCache
    
    cache = LocalCache(capacity_bytes=1024, num_shards=4, ttl_ms=10000)
    cache.put("key1", b"value1")
    value = cache.get("key1")
    assert value == b"value1"
    print("   ✓ Local cache working")
except Exception as e:
    print(f"   ✗ Error: {e}")
    sys.exit(1)

print("\n3. Testing admission policies...")
try:
    from kvpilot.datanode.admission import FIFOGhostAdmission
    from kvpilot.common.models import ValueMeta, AdmissionResult
    
    policy = FIFOGhostAdmission(ghost_capacity_keys=100)
    meta = ValueMeta(
        key_hash="test",
        namespace="ns1",
        created_at_ms=1000,
        last_access_at_ms=1000,
        ttl_ms=3600000,
        logical_bytes=1024,
    )
    
    result1 = policy.admit_on_put("test", meta)
    assert result1 == AdmissionResult.REJECTED_GHOST_FIRST_SEEN
    
    result2 = policy.admit_on_put("test", meta)
    assert result2 == AdmissionResult.ADMITTED
    print("   ✓ FIFO+Ghost admission working")
except Exception as e:
    print(f"   ✗ Error: {e}")
    sys.exit(1)

print("\n4. Testing eviction policies...")
try:
    from kvpilot.datanode.eviction import CLOCKFIFOEviction
    from kvpilot.common.models import IndexEntry
    
    policy = CLOCKFIFOEviction(clock_writeback_ratio=0.5)
    entry = IndexEntry(
        segment_id=1, offset=0, record_len=100, logical_bytes=100,
        stored_bytes=100, created_at_ms=1000, last_access_at_ms=1000,
        expire_at_ms=2000, namespace="ns1", clock_ref=0
    )
    
    policy.on_insert("key1", entry)
    victim = policy.choose_victim()
    assert victim == "key1"
    print("   ✓ CLOCK-FIFO eviction working")
except Exception as e:
    print(f"   ✗ Error: {e}")
    sys.exit(1)

print("\n5. Testing segment log...")
try:
    import tempfile
    from kvpilot.datanode.segment_log import SegmentLog
    from kvpilot.common.models import ValueMeta
    
    with tempfile.TemporaryDirectory() as tmpdir:
        log = SegmentLog(tmpdir, segment_size_bytes=1024*1024)
        
        meta = ValueMeta(
            key_hash="test",
            namespace="ns1",
            created_at_ms=1000,
            last_access_at_ms=1000,
            ttl_ms=3600000,
            logical_bytes=10,
        )
        
        seg_id, offset, rec_len = log.append(meta, b"test_value")
        record = log.read(seg_id, offset)
        
        assert record is not None
        assert record.blob == b"test_value"
        log.close()
    print("   ✓ Segment log working")
except Exception as e:
    print(f"   ✗ Error: {e}")
    sys.exit(1)

print("\n6. Testing workload generator...")
try:
    from kvpilot.workloads.generators import WorkloadGenerator
    
    config = {
        "num_requests": 100,
        "num_unique_keys": 20,
        "zipf_alpha": 1.2,
        "value_size_bytes": 1024,
    }
    
    generator = WorkloadGenerator(config)
    trace = generator.generate_zipf()
    assert len(trace) == 100
    print("   ✓ Workload generator working")
except Exception as e:
    print(f"   ✗ Error: {e}")
    sys.exit(1)

print("\n" + "=" * 60)
print("✓ All core components verified successfully!")
print("=" * 60)
print("\nNext steps:")
print("1. Install dependencies: pip3 install --user fastapi uvicorn httpx pydantic orjson msgpack xxhash sortedcontainers prometheus-client typer pyyaml numpy pandas matplotlib")
print("2. Start cluster: ./scripts/run_local_cluster.sh")
print("3. Run demo: ./scripts/demo_prefill_and_query.sh")
print("4. Run benchmarks: ./scripts/bench_all.sh")
