import threading
from collections import OrderedDict
from typing import Optional
from kvpilot.common.time import now_ms


class L1CacheEntry:
    def __init__(self, value: bytes, expire_at_ms: int, size: int):
        self.value = value
        self.expire_at_ms = expire_at_ms
        self.size = size
        self.last_access_ms = now_ms()


class L1CacheShard:
    def __init__(self, capacity_bytes: int):
        self.capacity_bytes = capacity_bytes
        self.current_bytes = 0
        self.cache: OrderedDict[str, L1CacheEntry] = OrderedDict()
        self.lock = threading.Lock()

    def get(self, key: str) -> Optional[bytes]:
        with self.lock:
            if key not in self.cache:
                return None

            entry = self.cache[key]
            if now_ms() >= entry.expire_at_ms:
                del self.cache[key]
                self.current_bytes -= entry.size
                return None

            self.cache.move_to_end(key)
            entry.last_access_ms = now_ms()
            return entry.value

    def put(self, key: str, value: bytes, ttl_ms: int):
        with self.lock:
            expire_at_ms = now_ms() + ttl_ms
            size = len(value)

            if key in self.cache:
                old_entry = self.cache[key]
                self.current_bytes -= old_entry.size
                del self.cache[key]

            while self.current_bytes + size > self.capacity_bytes and self.cache:
                _, evicted = self.cache.popitem(last=False)
                self.current_bytes -= evicted.size

            if size <= self.capacity_bytes:
                entry = L1CacheEntry(value, expire_at_ms, size)
                self.cache[key] = entry
                self.current_bytes += size

    def delete(self, key: str):
        with self.lock:
            if key in self.cache:
                entry = self.cache[key]
                self.current_bytes -= entry.size
                del self.cache[key]

    def stats(self) -> dict:
        with self.lock:
            return {
                "items": len(self.cache),
                "bytes": self.current_bytes,
                "capacity": self.capacity_bytes,
            }


class LocalCache:
    def __init__(self, capacity_bytes: int, num_shards: int = 64, ttl_ms: int = 1800000):
        self.capacity_bytes = capacity_bytes
        self.num_shards = num_shards
        self.ttl_ms = ttl_ms

        shard_capacity = capacity_bytes // num_shards
        self.shards = [L1CacheShard(shard_capacity) for _ in range(num_shards)]

    def _shard_for_key(self, key: str) -> L1CacheShard:
        shard_idx = hash(key) % self.num_shards
        return self.shards[shard_idx]

    def get(self, key: str) -> Optional[bytes]:
        return self._shard_for_key(key).get(key)

    def put(self, key: str, value: bytes, ttl_ms: Optional[int] = None):
        if ttl_ms is None:
            ttl_ms = self.ttl_ms
        self._shard_for_key(key).put(key, value, ttl_ms)

    def delete(self, key: str):
        self._shard_for_key(key).delete(key)

    def stats(self) -> dict:
        total_items = 0
        total_bytes = 0
        for shard in self.shards:
            s = shard.stats()
            total_items += s["items"]
            total_bytes += s["bytes"]
        return {
            "items": total_items,
            "bytes": total_bytes,
            "capacity": self.capacity_bytes,
        }
