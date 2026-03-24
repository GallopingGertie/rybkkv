from typing import Dict
from kvpilot.common.time import now_ms


class HeatEntry:
    def __init__(self, key_hash: str):
        self.key_hash = key_hash
        self.counter = 0
        self.last_update_ms = now_ms()

    def increment(self):
        self.counter += 1
        self.last_update_ms = now_ms()


class HeatTracker:
    def __init__(self):
        self.heat_table: Dict[str, HeatEntry] = {}

    def report_hit(self, key_hash: str):
        if key_hash not in self.heat_table:
            self.heat_table[key_hash] = HeatEntry(key_hash)
        self.heat_table[key_hash].increment()

    def get_heat(self, key_hash: str) -> int:
        if key_hash in self.heat_table:
            return self.heat_table[key_hash].counter
        return 0

    def cleanup_old(self, ttl_ms: int = 3600000):
        current = now_ms()
        to_remove = [
            k
            for k, v in self.heat_table.items()
            if current - v.last_update_ms > ttl_ms
        ]
        for k in to_remove:
            del self.heat_table[k]
