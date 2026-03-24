import tempfile
import shutil
from pathlib import Path
from kvpilot.datanode.segment_log import SegmentLog
from kvpilot.common.models import ValueMeta


def test_segment_log_append_read():
    with tempfile.TemporaryDirectory() as tmpdir:
        log = SegmentLog(tmpdir, segment_size_bytes=1024 * 1024)

        meta = ValueMeta(
            key_hash="test_key",
            namespace="ns1",
            created_at_ms=1000,
            last_access_at_ms=1000,
            ttl_ms=3600000,
            logical_bytes=10,
        )

        blob = b"test_value"

        segment_id, offset, record_len = log.append(meta, blob)

        record = log.read(segment_id, offset)

        assert record is not None
        assert record.meta.key_hash == "test_key"
        assert record.blob == blob

        log.close()


def test_segment_log_recovery():
    with tempfile.TemporaryDirectory() as tmpdir:
        log1 = SegmentLog(tmpdir, segment_size_bytes=1024 * 1024)

        meta = ValueMeta(
            key_hash="test_key",
            namespace="ns1",
            created_at_ms=1000,
            last_access_at_ms=1000,
            ttl_ms=3600000,
            logical_bytes=10,
        )

        log1.append(meta, b"test_value")
        log1.close()

        log2 = SegmentLog(tmpdir, segment_size_bytes=1024 * 1024)
        count = 0
        for record in log2.iterate_all():
            count += 1
            assert record.meta.key_hash == "test_key"

        assert count == 1
        log2.close()
