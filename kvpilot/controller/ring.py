import bisect
from typing import List, Optional
from kvpilot.common.models import DataNodeInfo
from kvpilot.common.hashing import consistent_hash_key


class ConsistentHashRing:
    def __init__(self, nodes: List[DataNodeInfo], virtual_nodes: int = 128):
        self.nodes = {node.id: node for node in nodes}
        self.virtual_nodes = virtual_nodes
        self.ring: List[tuple[int, str]] = []
        self._build_ring()

    def _build_ring(self):
        self.ring = []
        for node_id in self.nodes:
            for vnode_idx in range(self.virtual_nodes):
                vnode_key = f"{node_id}:vnode:{vnode_idx}"
                hash_val = consistent_hash_key("ring", vnode_key)
                self.ring.append((hash_val, node_id))
        self.ring.sort()

    def get_node(self, namespace: str, key_hash: str) -> Optional[DataNodeInfo]:
        if not self.ring:
            return None
        hash_val = consistent_hash_key(namespace, key_hash)
        idx = bisect.bisect_right(self.ring, (hash_val, ""))
        if idx == len(self.ring):
            idx = 0
        _, node_id = self.ring[idx]
        return self.nodes.get(node_id)

    def add_node(self, node: DataNodeInfo):
        if node.id in self.nodes:
            return
        self.nodes[node.id] = node
        self._build_ring()

    def remove_node(self, node_id: str):
        if node_id not in self.nodes:
            return
        del self.nodes[node_id]
        self._build_ring()

    def get_all_nodes(self) -> List[DataNodeInfo]:
        return list(self.nodes.values())
