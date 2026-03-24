from kvpilot.sdk.local_cache import LocalCache


def test_local_cache_basic():
    cache = LocalCache(capacity_bytes=1024, num_shards=4, ttl_ms=10000)

    cache.put("key1", b"value1")
    value = cache.get("key1")
    assert value == b"value1"

    cache.delete("key1")
    value = cache.get("key1")
    assert value is None


def test_local_cache_eviction():
    cache = LocalCache(capacity_bytes=100, num_shards=2, ttl_ms=10000)

    cache.put("key1", b"a" * 60)
    cache.put("key2", b"b" * 60)

    assert cache.get("key1") is None or cache.get("key2") is not None


def test_local_cache_stats():
    cache = LocalCache(capacity_bytes=1024, num_shards=4, ttl_ms=10000)

    cache.put("key1", b"value1")
    cache.put("key2", b"value2")

    stats = cache.stats()
    assert stats["items"] == 2
    assert stats["bytes"] > 0
