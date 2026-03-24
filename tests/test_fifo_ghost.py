from kvpilot.datanode.admission import FIFOGhostAdmission
from kvpilot.common.models import ValueMeta, AdmissionResult


def test_fifo_ghost_first_seen():
    policy = FIFOGhostAdmission(ghost_capacity_keys=100)

    meta = ValueMeta(
        key_hash="test_key",
        namespace="ns1",
        created_at_ms=1000,
        last_access_at_ms=1000,
        ttl_ms=3600000,
        logical_bytes=1024,
    )

    result = policy.admit_on_put("test_key", meta)
    assert result == AdmissionResult.REJECTED_GHOST_FIRST_SEEN


def test_fifo_ghost_second_seen():
    policy = FIFOGhostAdmission(ghost_capacity_keys=100)

    meta = ValueMeta(
        key_hash="test_key",
        namespace="ns1",
        created_at_ms=1000,
        last_access_at_ms=1000,
        ttl_ms=3600000,
        logical_bytes=1024,
    )

    policy.admit_on_put("test_key", meta)
    result = policy.admit_on_put("test_key", meta)

    assert result == AdmissionResult.ADMITTED
