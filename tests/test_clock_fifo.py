from kvpilot.datanode.eviction import CLOCKFIFOEviction
from kvpilot.common.models import IndexEntry


def test_clock_fifo_basic():
    policy = CLOCKFIFOEviction(clock_writeback_ratio=0.5)

    entry1 = IndexEntry(
        segment_id=1,
        offset=0,
        record_len=100,
        logical_bytes=100,
        stored_bytes=100,
        created_at_ms=1000,
        last_access_at_ms=1000,
        expire_at_ms=2000,
        namespace="ns1",
        clock_ref=0,
    )

    policy.on_insert("key1", entry1)
    victim = policy.choose_victim()

    assert victim == "key1"


def test_clock_fifo_second_chance():
    policy = CLOCKFIFOEviction(clock_writeback_ratio=0.0)

    entry1 = IndexEntry(
        segment_id=1,
        offset=0,
        record_len=100,
        logical_bytes=100,
        stored_bytes=100,
        created_at_ms=1000,
        last_access_at_ms=1000,
        expire_at_ms=2000,
        namespace="ns1",
        clock_ref=1,
    )

    policy.on_insert("key1", entry1)

    victim = policy.choose_victim()

    assert victim is not None
    assert policy.clock_second_chance_count > 0
