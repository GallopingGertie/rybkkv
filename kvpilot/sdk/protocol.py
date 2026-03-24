from pydantic import BaseModel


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
