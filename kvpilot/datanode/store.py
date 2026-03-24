from typing import Optional, Dict
from pathlib import Path
from kvpilot.common.models import ValueMeta, IndexEntry, AdmissionResult
from kvpilot.common.time import now_ms
from kvpilot.datanode.segment_log import SegmentLog
from kvpilot.datanode.index import Index
from kvpilot.datanode.manifest import Manifest
from kvpilot.datanode.admission import AdmissionPolicy, create_admission_policy
from kvpilot.datanode.eviction import EvictionPolicy, create_eviction_policy
from kvpilot.datanode.heat import HeatTracker
from kvpilot.datanode.ttl import TTLManager
from kvpilot.datanode.namespace import NamespaceManager
from kvpilot.datanode.capacity import CapacityManager


class Store:
    def __init__(
        self,
        node_id: str,
        data_dir: str,
        max_bytes: int,
        segment_size_bytes: int,
        high_watermark_ratio: float,
        low_watermark_ratio: float,
        default_ttl_ms: int,
        policy_config: dict,
    ):
        self.node_id = node_id
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)

        self.segment_log = SegmentLog(
            str(self.data_dir / "segments"), segment_size_bytes
        )
        self.index = Index()
        self.manifest = Manifest(str(self.data_dir / "manifest.json"))

        self.capacity = CapacityManager(
            max_bytes, high_watermark_ratio, low_watermark_ratio
        )
        self.heat_tracker = HeatTracker()
        self.ttl_manager = TTLManager()
        self.namespace_mgr = NamespaceManager()

        self.default_ttl_ms = default_ttl_ms

        self.admission_policy: AdmissionPolicy = create_admission_policy(
            policy_config.get("admission", "fifo"), policy_config
        )
        self.eviction_policy: EvictionPolicy = create_eviction_policy(
            policy_config.get("eviction", "fifo"), policy_config
        )

        self.total_logical_bytes_admitted = 0

        self._recover()

    def _recover(self):
        for record in self.segment_log.iterate_all():
            meta = record.meta
            key_hash = meta.key_hash

            if self.ttl_manager.is_expired(meta.created_at_ms + meta.ttl_ms):
                continue

            entry = IndexEntry(
                segment_id=record.segment_id,
                offset=record.offset,
                record_len=record.record_len,
                logical_bytes=meta.logical_bytes,
                stored_bytes=record.record_len,
                created_at_ms=meta.created_at_ms,
                last_access_at_ms=meta.last_access_at_ms,
                expire_at_ms=meta.created_at_ms + meta.ttl_ms,
                namespace=meta.namespace,
                hotness_counter=meta.hotness_counter,
                clock_ref=0,
                deleted=False,
            )

            self.index.upsert(key_hash, entry)
            self.eviction_policy.on_insert(key_hash, entry)
            self.capacity.add_bytes(entry.logical_bytes)
            self.namespace_mgr.add_item(entry.namespace, entry.logical_bytes)

    def get(self, key_hash: str) -> Optional[tuple[ValueMeta, bytes]]:
        entry = self.index.get(key_hash)
        if not entry:
            self.admission_policy.on_get_miss(key_hash)
            return None

        if self.ttl_manager.is_expired(entry.expire_at_ms):
            self.delete(key_hash)
            return None

        record = self.segment_log.read(entry.segment_id, entry.offset)
        if not record:
            return None

        entry.last_access_at_ms = now_ms()
        entry.hotness_counter += 1
        entry.clock_ref = 1
        self.index.upsert(key_hash, entry)
        self.eviction_policy.on_access(key_hash, entry)
        self.admission_policy.on_get_hit(key_hash)

        return (record.meta, record.blob)

    def put(self, key_hash: str, meta: ValueMeta, blob: bytes) -> AdmissionResult:
        admission_result = self.admission_policy.admit_on_put(key_hash, meta)

        if admission_result != AdmissionResult.ADMITTED:
            return admission_result

        if self.capacity.needs_eviction():
            self._run_eviction()

        segment_id, offset, record_len = self.segment_log.append(meta, blob)

        entry = IndexEntry(
            segment_id=segment_id,
            offset=offset,
            record_len=record_len,
            logical_bytes=meta.logical_bytes,
            stored_bytes=record_len,
            created_at_ms=meta.created_at_ms,
            last_access_at_ms=meta.last_access_at_ms,
            expire_at_ms=meta.created_at_ms + meta.ttl_ms,
            namespace=meta.namespace,
            hotness_counter=meta.hotness_counter,
            clock_ref=0,
            deleted=False,
        )

        old_entry = self.index.get(key_hash)
        if old_entry:
            self.capacity.remove_bytes(old_entry.logical_bytes)
            self.namespace_mgr.remove_item(old_entry.namespace, old_entry.logical_bytes)

        self.index.upsert(key_hash, entry)
        self.eviction_policy.on_insert(key_hash, entry)
        self.capacity.add_bytes(entry.logical_bytes)
        self.namespace_mgr.add_item(entry.namespace, entry.logical_bytes)
        self.total_logical_bytes_admitted += entry.logical_bytes

        return AdmissionResult.ADMITTED

    def delete(self, key_hash: str) -> bool:
        entry = self.index.get(key_hash)
        if not entry:
            return False

        self.capacity.remove_bytes(entry.logical_bytes)
        self.namespace_mgr.remove_item(entry.namespace, entry.logical_bytes)
        self.index.delete(key_hash)
        self.eviction_policy.on_delete(key_hash)

        return True

    def delete_namespace(self, namespace: str) -> int:
        keys = self.index.list_namespace_keys(namespace)
        count = 0
        for key_hash in keys:
            if self.delete(key_hash):
                count += 1
        return count

    def report_heat(self, key_hash: str):
        self.heat_tracker.report_hit(key_hash)
        entry = self.index.get(key_hash)
        if entry:
            entry.clock_ref = 1
            entry.hotness_counter += 1
            self.index.upsert(key_hash, entry)

    def _run_eviction(self):
        while self.capacity.needs_eviction() and not self.capacity.is_under_low_watermark():
            victim = self.eviction_policy.choose_victim()
            if not victim:
                break
            self.delete(victim)

    def sweep_expired(self) -> int:
        current = now_ms()
        expired_keys = []
        for key_hash, entry in list(self.index.entries.items()):
            if self.ttl_manager.is_expired(entry.expire_at_ms):
                expired_keys.append(key_hash)

        for key_hash in expired_keys:
            self.delete(key_hash)

        return len(expired_keys)

    def get_stats(self) -> dict:
        index_stats = self.index.get_all_stats()
        wa_ratio = 1.0
        if self.total_logical_bytes_admitted > 0:
            wa_ratio = (
                self.segment_log.total_disk_bytes_written
                / self.total_logical_bytes_admitted
            )

        return {
            "node_id": self.node_id,
            "live_items": index_stats["live_count"],
            "live_bytes": index_stats["live_bytes"],
            "capacity_bytes": self.capacity.max_bytes,
            "used_bytes": self.capacity.current_bytes,
            "usage_ratio": self.capacity.get_usage_ratio(),
            "write_amplification": wa_ratio,
            "total_disk_bytes_written": self.segment_log.total_disk_bytes_written,
            "total_logical_bytes_admitted": self.total_logical_bytes_admitted,
        }

    def close(self):
        self.segment_log.close()
        self.manifest.save()
