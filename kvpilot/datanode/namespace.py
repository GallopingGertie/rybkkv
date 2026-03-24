from typing import Dict


class NamespaceStats:
    def __init__(self, namespace: str):
        self.namespace = namespace
        self.live_bytes = 0
        self.live_items = 0

    def add_item(self, bytes_size: int):
        self.live_items += 1
        self.live_bytes += bytes_size

    def remove_item(self, bytes_size: int):
        self.live_items = max(0, self.live_items - 1)
        self.live_bytes = max(0, self.live_bytes - bytes_size)


class NamespaceManager:
    def __init__(self):
        self.stats: Dict[str, NamespaceStats] = {}

    def get_stats(self, namespace: str) -> NamespaceStats:
        if namespace not in self.stats:
            self.stats[namespace] = NamespaceStats(namespace)
        return self.stats[namespace]

    def add_item(self, namespace: str, bytes_size: int):
        self.get_stats(namespace).add_item(bytes_size)

    def remove_item(self, namespace: str, bytes_size: int):
        if namespace in self.stats:
            self.stats[namespace].remove_item(bytes_size)

    def get_all_stats(self) -> Dict[str, NamespaceStats]:
        return self.stats
