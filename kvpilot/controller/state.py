from typing import Dict
from kvpilot.common.models import NamespaceInfo, RingInfo, DataNodeInfo
from kvpilot.controller.ring import ConsistentHashRing


class ControllerState:
    def __init__(self):
        self.ring_version = 1
        self.namespaces: Dict[str, NamespaceInfo] = {}
        self.ring: ConsistentHashRing = ConsistentHashRing([])

    def init_ring(self, nodes: list[DataNodeInfo], virtual_nodes: int):
        self.ring = ConsistentHashRing(nodes, virtual_nodes)

    def get_ring_info(self) -> RingInfo:
        return RingInfo(
            version=self.ring_version,
            nodes=self.ring.get_all_nodes(),
            virtual_nodes=self.ring.virtual_nodes,
        )

    def add_namespace(self, ns: NamespaceInfo):
        ns_id = f"{ns.tenant}:{ns.model_id}:{ns.version}:{ns.table}"
        self.namespaces[ns_id] = ns

    def get_namespace(self, ns_id: str) -> NamespaceInfo | None:
        return self.namespaces.get(ns_id)

    def delete_namespace(self, ns_id: str):
        if ns_id in self.namespaces:
            ns = self.namespaces[ns_id]
            ns.active = False

    def list_namespaces(self) -> list[NamespaceInfo]:
        return list(self.namespaces.values())
