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


class ModelProfile(BaseModel):
    model_name: str
    model_revision: str = "main"
    kv_dtype: str = "float16"
    block_size_tokens: int = 16
    num_layers: int = 32
    num_kv_heads: int = 32
    head_size: int = 128
    attention_backend: str = "flash_attn"
    rope_scaling: Optional[Dict[str, Any]] = None
    tensor_parallel_size: int = 1
    pipeline_parallel_size: int = 1
    kv_layout_version: str = "v1"


class BlockKey(BaseModel):
    tenant: str
    namespace: str
    model_fingerprint: str
    request_key: str
    layer_name: str
    block_id: int
    chunk_id: int = 0
    is_prefill: bool = True
    token_start: int = 0
    token_end: int = 0
    kv_group_id: int = 0


class BlockMeta(BaseModel):
    block_key: BlockKey
    num_tokens: int
    dtype: str
    shape: list[int]
    layout_version: str = "v1"
    backend_type: str = "unknown"
    checksum: str
    created_at_ms: int
    expire_at_ms: int
    source_role: str


class BatchPutBlocksRequest(BaseModel):
    blocks: list[Dict[str, Any]]
    namespace: str
    model_fingerprint: str


class BatchPutBlocksResponse(BaseModel):
    success_count: int = 0
    rejected_count: int = 0
    admission_rejected_count: int = 0
    eviction_triggered_count: int = 0
    errors: list[str] = Field(default_factory=list)


class BatchGetBlocksRequest(BaseModel):
    block_keys: list[BlockKey]
    namespace: str
    model_fingerprint: str


class BatchGetBlocksResponse(BaseModel):
    hits: list[Dict[str, Any]] = Field(default_factory=list)
    misses: list[BlockKey] = Field(default_factory=list)
    per_layer_hit_summary: Dict[str, int] = Field(default_factory=dict)
    per_request_partial_hit_summary: Dict[str, int] = Field(default_factory=dict)


class PartialHitReport(BaseModel):
    request_key: str
    total_blocks: int
    hit_blocks: int
    miss_blocks: int
    hit_ratio: float


class ConnectorRequestState(BaseModel):
    request_id: str
    request_key: str
    namespace: str
    model_fingerprint: str
    status: str
    num_blocks_to_load: int = 0
    num_blocks_loaded: int = 0
    num_blocks_to_save: int = 0
    num_blocks_saved: int = 0
    load_start_ms: Optional[int] = None
    load_end_ms: Optional[int] = None
    save_start_ms: Optional[int] = None
    save_end_ms: Optional[int] = None


class VLLMExperimentResult(BaseModel):
    experiment_name: str
    model_name: str
    mode: str
    total_requests: int
    ttft_mean_ms: float = 0
    ttft_p50_ms: float = 0
    ttft_p95_ms: float = 0
    tpot_mean_ms: float = 0
    tpot_p50_ms: float = 0
    tpot_p95_ms: float = 0
    throughput_tokens_per_sec: float = 0
    block_hit_ratio: float = 0
    token_hit_ratio: float = 0
    remote_bytes_read: int = 0
    remote_bytes_written: int = 0
    fallback_count: int = 0


class KVLayoutInfo(BaseModel):
    backend_type: str
    is_mla: bool = False
    kv_rank: int = 4
    page_size: int = 16
    block_size_tokens: int = 16
    layout_version: str = "v1"


class EncodedBlock(BaseModel):
    key: BlockKey
    meta: BlockMeta
    payload: bytes
    
    class Config:
        arbitrary_types_allowed = True


class InjectionReport(BaseModel):
    loaded_blocks: int = 0
    loaded_tokens: int = 0
    missing_blocks: list[BlockKey] = Field(default_factory=list)
    checksum_failed_blocks: list[BlockKey] = Field(default_factory=list)


class ProbeResult(BaseModel):
    max_matched_tokens: int = 0
    matched_blocks: int = 0
    per_layer_hits: Dict[str, int] = Field(default_factory=dict)
    partial_hit: bool = False
    datanode_distribution: Dict[str, int] = Field(default_factory=dict)

