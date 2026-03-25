from pydantic import BaseModel
from typing import Any


class RemoteGetRequest(BaseModel):
    tenant: str
    model_id: str
    version: str
    tokenizer_id: str
    prefix_hash: str
    chunk_id: int
    layer_group: str = "all"
    table: str = "default"


class RemotePutRequest(BaseModel):
    tenant: str
    model_id: str
    version: str
    tokenizer_id: str
    prefix_hash: str
    chunk_id: int
    layer_group: str = "all"
    table: str = "default"
    blob: bytes
    ttl_ms: int
    compute_cost_ms: int = 0
    tokens: int = 0
    model_size_tag: str = ""


class BlockPutRequest(BaseModel):
    blocks: list[dict[str, Any]]
    namespace: str
    model_fingerprint: str


class BlockGetRequest(BaseModel):
    block_keys: list[dict[str, Any]]
    namespace: str
    model_fingerprint: str


class BlockHeadRequest(BaseModel):
    block_keys: list[dict[str, Any]]
    namespace: str
    model_fingerprint: str

