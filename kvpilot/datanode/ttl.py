from kvpilot.common.time import now_ms


class TTLManager:
    def __init__(self):
        pass

    def is_expired(self, expire_at_ms: int) -> bool:
        return now_ms() >= expire_at_ms

    def compute_expire_at(self, ttl_ms: int) -> int:
        return now_ms() + ttl_ms
