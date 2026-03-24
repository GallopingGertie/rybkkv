from typing import Protocol, Optional
from collections import deque
from kvpilot.common.models import ValueMeta, AdmissionResult
from kvpilot.common.time import now_ms


class AdmissionPolicy(Protocol):
    def admit_on_put(self, key_hash: str, meta: ValueMeta) -> AdmissionResult:
        ...

    def on_get_hit(self, key_hash: str) -> None:
        ...

    def on_get_miss(self, key_hash: str) -> None:
        ...


class FIFOAdmission:
    def admit_on_put(self, key_hash: str, meta: ValueMeta) -> AdmissionResult:
        return AdmissionResult.ADMITTED

    def on_get_hit(self, key_hash: str) -> None:
        pass

    def on_get_miss(self, key_hash: str) -> None:
        pass


class FIFOGhostAdmission:
    def __init__(self, ghost_capacity_keys: int = 200000):
        self.ghost_capacity_keys = ghost_capacity_keys
        self.ghost_set: set = set()
        self.ghost_queue: deque = deque()

    def admit_on_put(self, key_hash: str, meta: ValueMeta) -> AdmissionResult:
        if key_hash in self.ghost_set:
            self.ghost_set.discard(key_hash)
            if key_hash in self.ghost_queue:
                self.ghost_queue.remove(key_hash)
            return AdmissionResult.ADMITTED

        self._add_to_ghost(key_hash)
        return AdmissionResult.REJECTED_GHOST_FIRST_SEEN

    def on_get_hit(self, key_hash: str) -> None:
        pass

    def on_get_miss(self, key_hash: str) -> None:
        if key_hash not in self.ghost_set:
            self._add_to_ghost(key_hash)

    def _add_to_ghost(self, key_hash: str):
        if key_hash in self.ghost_set:
            return

        if len(self.ghost_queue) >= self.ghost_capacity_keys:
            evicted = self.ghost_queue.popleft()
            self.ghost_set.discard(evicted)

        self.ghost_set.add(key_hash)
        self.ghost_queue.append(key_hash)


def create_admission_policy(policy_name: str, config: dict) -> AdmissionPolicy:
    if policy_name == "fifo":
        return FIFOAdmission()
    elif policy_name == "fifo_ghost":
        ghost_capacity = config.get("ghost_capacity_keys", 200000)
        return FIFOGhostAdmission(ghost_capacity)
    else:
        return FIFOAdmission()
