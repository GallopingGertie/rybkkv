from typing import Optional, Dict, Any
from pydantic import BaseModel, Field
from enum import Enum


class CacheSource(str, Enum):
    LOCAL_HIT = "local_hit"
    REMOTE_HIT = "remote_hit"
    RECOMPUTE = "recompute"


class AdmissionResult(str, Enum):
    ADMITTED = "admitted"
    REJECTED_GHOST_FIRST_SEEN = "rejected_ghost_first_seen"
    REJECTED_SIZE = "rejected_size"
    REJECTED_QUOTA = "rejected_quota"


class ValueMeta(BaseModel):
    key_hash: str
    namespace: str
    created_at_ms: int
    last_access_at_ms: int
    ttl_ms: int
    logical_bytes: int
    blob_checksum: str = ""
    admission_policy: str = "fifo"
    eviction_policy: str = "fifo"
    compute_cost_ms: int = 0
    tokens: int = 0
    model_size_tag: str = ""
    hotness_counter: int = 0
    generation: int = 0


class IndexEntry(BaseModel):
    segment_id: int
    offset: int
    record_len: int
    logical_bytes: int
    stored_bytes: int
    created_at_ms: int
    last_access_at_ms: int
    expire_at_ms: int
    namespace: str
    hotness_counter: int = 0
    clock_ref: int = 0
    deleted: bool = False


class GetRequest(BaseModel):
    tenant: str
    model_id: str
    version: str
    tokenizer_id: str
    prefix_hash: str
    chunk_id: int
    layer_group: str = "all"
    table: str = "default"


class GetResponse(BaseModel):
    found: bool
    source: Optional[CacheSource] = None
    value: Optional[bytes] = None
    meta: Optional[ValueMeta] = None
    latency_ms: float = 0


class PutRequest(BaseModel):
    tenant: str
    model_id: str
    version: str
    tokenizer_id: str
    prefix_hash: str
    chunk_id: int
    layer_group: str = "all"
    table: str = "default"
    value: bytes
    ttl_ms: int
    compute_cost_ms: int = 0
    tokens: int = 0
    model_size_tag: str = ""


class PutResponse(BaseModel):
    admitted: bool
    reason: str = ""
    current_usage_bytes: int = 0


class DeleteRequest(BaseModel):
    tenant: str
    model_id: str
    version: str
    tokenizer_id: str
    prefix_hash: str
    chunk_id: int
    layer_group: str = "all"
    table: str = "default"


class DeleteResponse(BaseModel):
    deleted: bool


class ComputeBackedGetRequest(GetRequest):
    value_size_bytes: int = 262144
    model_size_tag: str = "32b"
    tokens: int = 1024


class NamespaceDeleteRequest(BaseModel):
    tenant: str
    model_id: str
    version: str
    table: str = "default"


class DataNodeInfo(BaseModel):
    id: str
    host: str
    port: int
    max_bytes: int
    data_dir: str


class RingInfo(BaseModel):
    version: int
    nodes: list[DataNodeInfo]
    virtual_nodes: int
    hash_function: str = "xxh3_64"
    replication_factor: int = 1


class NamespaceInfo(BaseModel):
    tenant: str
    model_id: str
    version: str
    table: str = "default"
    ttl_ms: int = 3600000
    quota_bytes: int = 10737418240
    active: bool = True
    created_at_ms: int = 0


class StoreStats(BaseModel):
    node_id: str
    live_items: int = 0
    live_bytes: int = 0
    dead_bytes: int = 0
    total_segments: int = 0
    namespaces: Dict[str, int] = Field(default_factory=dict)
