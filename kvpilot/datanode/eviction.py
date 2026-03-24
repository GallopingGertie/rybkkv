from typing import Protocol, Optional
from collections import deque, OrderedDict
import random
from kvpilot.common.models import IndexEntry


class EvictionPolicy(Protocol):
    def on_insert(self, key_hash: str, entry: IndexEntry) -> None:
        ...

    def on_access(self, key_hash: str, entry: IndexEntry) -> None:
        ...

    def choose_victim(self) -> Optional[str]:
        ...

    def on_delete(self, key_hash: str) -> None:
        ...


class FIFOEviction:
    def __init__(self):
        self.queue: deque = deque()
        self.in_queue: set = set()

    def on_insert(self, key_hash: str, entry: IndexEntry) -> None:
        if key_hash not in self.in_queue:
            self.queue.append(key_hash)
            self.in_queue.add(key_hash)

    def on_access(self, key_hash: str, entry: IndexEntry) -> None:
        pass

    def choose_victim(self) -> Optional[str]:
        while self.queue:
            victim = self.queue.popleft()
            self.in_queue.discard(victim)
            return victim
        return None

    def on_delete(self, key_hash: str) -> None:
        if key_hash in self.in_queue:
            self.in_queue.discard(key_hash)


class LRUEviction:
    def __init__(self):
        self.order: OrderedDict = OrderedDict()

    def on_insert(self, key_hash: str, entry: IndexEntry) -> None:
        if key_hash in self.order:
            self.order.move_to_end(key_hash)
        else:
            self.order[key_hash] = True

    def on_access(self, key_hash: str, entry: IndexEntry) -> None:
        if key_hash in self.order:
            self.order.move_to_end(key_hash)

    def choose_victim(self) -> Optional[str]:
        if self.order:
            victim, _ = self.order.popitem(last=False)
            return victim
        return None

    def on_delete(self, key_hash: str) -> None:
        self.order.pop(key_hash, None)


class CLOCKFIFOEviction:
    def __init__(self, clock_writeback_ratio: float = 0.5):
        self.clock_writeback_ratio = clock_writeback_ratio
        self.queue: deque = deque()
        self.in_queue: set = set()
        self.clock_refs: dict[str, int] = {}
        self.clock_second_chance_count = 0
        self.clock_requeue_count = 0
        self.clock_evict_count = 0

    def on_insert(self, key_hash: str, entry: IndexEntry) -> None:
        if key_hash not in self.in_queue:
            self.queue.append(key_hash)
            self.in_queue.add(key_hash)
            self.clock_refs[key_hash] = entry.clock_ref

    def on_access(self, key_hash: str, entry: IndexEntry) -> None:
        self.clock_refs[key_hash] = 1

    def choose_victim(self) -> Optional[str]:
        scanned = 0
        max_scan = len(self.queue) * 2

        while self.queue and scanned < max_scan:
            scanned += 1
            candidate = self.queue[0]

            ref_bit = self.clock_refs.get(candidate, 0)

            if ref_bit == 0:
                victim = self.queue.popleft()
                self.in_queue.discard(victim)
                self.clock_refs.pop(victim, None)
                self.clock_evict_count += 1
                return victim
            else:
                self.clock_second_chance_count += 1
                self.clock_refs[candidate] = 0

                if random.random() <= self.clock_writeback_ratio:
                    key = self.queue.popleft()
                    self.queue.append(key)
                    self.clock_requeue_count += 1
                else:
                    self.queue.rotate(-1)

        if self.queue:
            victim = self.queue.popleft()
            self.in_queue.discard(victim)
            self.clock_refs.pop(victim, None)
            return victim

        return None

    def on_delete(self, key_hash: str) -> None:
        if key_hash in self.in_queue:
            self.in_queue.discard(key_hash)
            self.clock_refs.pop(key_hash, None)


def create_eviction_policy(policy_name: str, config: dict) -> EvictionPolicy:
    if policy_name == "fifo":
        return FIFOEviction()
    elif policy_name == "lru":
        return LRUEviction()
    elif policy_name == "clock_fifo":
        writeback_ratio = config.get("clock_writeback_ratio", 0.5)
        return CLOCKFIFOEviction(writeback_ratio)
    else:
        return FIFOEviction()
