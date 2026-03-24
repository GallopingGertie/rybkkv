import httpx
from typing import Optional
from kvpilot.common.models import RingInfo, DataNodeInfo
from kvpilot.common.hashing import consistent_hash_key


class Router:
    def __init__(self, controller_url: str, ring_refresh_sec: int = 10):
        self.controller_url = controller_url
        self.ring_refresh_sec = ring_refresh_sec
        self.ring: Optional[RingInfo] = None
        self.ring_map: dict[str, DataNodeInfo] = {}
        self.last_refresh_time = 0

    async def get_ring(self) -> RingInfo:
        from kvpilot.common.time import now_sec

        if self.ring and (now_sec() - self.last_refresh_time) < self.ring_refresh_sec:
            return self.ring

        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{self.controller_url}/ring", timeout=5.0)
            resp.raise_for_status()
            data = resp.json()
            self.ring = RingInfo(**data)
            self.ring_map = {node.id: node for node in self.ring.nodes}
            self.last_refresh_time = now_sec()

        return self.ring

    async def route(self, namespace: str, key_hash: str) -> Optional[DataNodeInfo]:
        ring = await self.get_ring()
        if not ring.nodes:
            return None

        from kvpilot.controller.ring import ConsistentHashRing

        temp_ring = ConsistentHashRing(ring.nodes, ring.virtual_nodes)
        return temp_ring.get_node(namespace, key_hash)
