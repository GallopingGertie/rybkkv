from kvpilot.datanode.ttl import TTLManager
from kvpilot.common.time import now_ms


def test_ttl_not_expired():
    ttl_mgr = TTLManager()
    expire_at = now_ms() + 10000
    assert not ttl_mgr.is_expired(expire_at)


def test_ttl_expired():
    ttl_mgr = TTLManager()
    expire_at = now_ms() - 1000
    assert ttl_mgr.is_expired(expire_at)


def test_compute_expire_at():
    ttl_mgr = TTLManager()
    ttl_ms = 5000
    expire_at = ttl_mgr.compute_expire_at(ttl_ms)
    assert expire_at > now_ms()
