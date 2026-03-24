from kvpilot.controller.ring import ConsistentHashRing
from kvpilot.common.models import DataNodeInfo


def test_ring_consistency():
    nodes = [
        DataNodeInfo(id="node1", host="127.0.0.1", port=8001, max_bytes=1000000, data_dir="/tmp/node1"),
        DataNodeInfo(id="node2", host="127.0.0.1", port=8002, max_bytes=1000000, data_dir="/tmp/node2"),
        DataNodeInfo(id="node3", host="127.0.0.1", port=8003, max_bytes=1000000, data_dir="/tmp/node3"),
    ]

    ring = ConsistentHashRing(nodes, virtual_nodes=128)

    key_hash = "test_key_hash"
    namespace = "test:model:v1:default"

    node1 = ring.get_node(namespace, key_hash)
    node2 = ring.get_node(namespace, key_hash)

    assert node1 is not None
    assert node2 is not None
    assert node1.id == node2.id


def test_ring_distribution():
    nodes = [
        DataNodeInfo(id=f"node{i}", host="127.0.0.1", port=8000 + i, max_bytes=1000000, data_dir=f"/tmp/node{i}")
        for i in range(3)
    ]

    ring = ConsistentHashRing(nodes, virtual_nodes=128)

    counts = {node.id: 0 for node in nodes}
    namespace = "test:model:v1:default"

    for i in range(1000):
        key_hash = f"key_{i}"
        node = ring.get_node(namespace, key_hash)
        if node:
            counts[node.id] += 1

    for node_id, count in counts.items():
        assert count > 0, f"Node {node_id} received no keys"
