from typing import Dict, Optional, List
from collections import defaultdict
from kvpilot.common.models import IndexEntry


class Index:
    def __init__(self):
        self.entries: Dict[str, IndexEntry] = {}
        self.namespace_keys: Dict[str, set] = defaultdict(set)

    def upsert(self, key_hash: str, entry: IndexEntry):
        if key_hash in self.entries:
            old_entry = self.entries[key_hash]
            self.namespace_keys[old_entry.namespace].discard(key_hash)

        self.entries[key_hash] = entry
        self.namespace_keys[entry.namespace].add(key_hash)

    def get(self, key_hash: str) -> Optional[IndexEntry]:
        return self.entries.get(key_hash)

    def delete(self, key_hash: str):
        if key_hash in self.entries:
            entry = self.entries[key_hash]
            self.namespace_keys[entry.namespace].discard(key_hash)
            del self.entries[key_hash]

    def list_namespace_keys(self, namespace: str) -> List[str]:
        return list(self.namespace_keys.get(namespace, []))

    def get_namespace_stats(self, namespace: str) -> dict:
        keys = self.namespace_keys.get(namespace, [])
        total_bytes = sum(
            self.entries[k].logical_bytes for k in keys if k in self.entries
        )
        return {"key_count": len(keys), "total_bytes": total_bytes}

    def get_all_stats(self) -> dict:
        live_count = len(self.entries)
        live_bytes = sum(e.logical_bytes for e in self.entries.values())
        return {"live_count": live_count, "live_bytes": live_bytes}
