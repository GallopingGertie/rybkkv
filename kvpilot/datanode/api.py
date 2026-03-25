from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel
import orjson
from kvpilot.common.models import AdmissionResult
from kvpilot.common.hashing import canonical_key, hash_key
from kvpilot.datanode.store import Store

router = APIRouter()
store: Store = None


def init_api(datanode_store: Store):
    global store
    store = datanode_store


class KVGetRequest(BaseModel):
    tenant: str
    model_id: str
    version: str
    tokenizer_id: str
    prefix_hash: str
    chunk_id: int
    layer_group: str = "all"
    table: str = "default"


class KVPutRequest(BaseModel):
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


class KVDeleteRequest(BaseModel):
    tenant: str
    model_id: str
    version: str
    tokenizer_id: str
    prefix_hash: str
    chunk_id: int
    layer_group: str = "all"
    table: str = "default"


class HeatReportRequest(BaseModel):
    key_hash: str


@router.get("/health")
async def health():
    return {"status": "ok", "node_id": store.node_id}


@router.get("/stats")
async def get_stats():
    return store.get_stats()


@router.post("/kv/get")
async def kv_get(req: KVGetRequest):
    from kvpilot.common.hashing import namespace_id

    key = canonical_key(
        req.tenant,
        req.model_id,
        req.version,
        req.tokenizer_id,
        req.prefix_hash,
        req.chunk_id,
        req.layer_group,
    )
    key_hash = hash_key(key)

    result = store.get(key_hash)
    if not result:
        return Response(
            content=orjson.dumps({"found": False}),
            media_type="application/json",
            status_code=404,
        )

    meta, blob = result
    return {
        "found": True,
        "meta": meta.model_dump(),
        "blob": blob.hex(),
    }


@router.post("/kv/put")
async def kv_put(req: KVPutRequest):
    from kvpilot.common.models import ValueMeta
    from kvpilot.common.hashing import namespace_id
    from kvpilot.common.time import now_ms
    import hashlib

    key = canonical_key(
        req.tenant,
        req.model_id,
        req.version,
        req.tokenizer_id,
        req.prefix_hash,
        req.chunk_id,
        req.layer_group,
    )
    key_hash = hash_key(key)
    ns = namespace_id(req.tenant, req.model_id, req.version, req.table)

    blob = req.blob
    blob_checksum = hashlib.md5(blob).hexdigest()

    meta = ValueMeta(
        key_hash=key_hash,
        namespace=ns,
        created_at_ms=now_ms(),
        last_access_at_ms=now_ms(),
        ttl_ms=req.ttl_ms,
        logical_bytes=len(blob),
        blob_checksum=blob_checksum,
        compute_cost_ms=req.compute_cost_ms,
        tokens=req.tokens,
        model_size_tag=req.model_size_tag,
    )

    result = store.put(key_hash, meta, blob)

    return {
        "admitted": result == AdmissionResult.ADMITTED,
        "reason": result.value,
        "current_usage_bytes": store.capacity.current_bytes,
    }


@router.post("/kv/delete")
async def kv_delete(req: KVDeleteRequest):
    key = canonical_key(
        req.tenant,
        req.model_id,
        req.version,
        req.tokenizer_id,
        req.prefix_hash,
        req.chunk_id,
        req.layer_group,
    )
    key_hash = hash_key(key)

    deleted = store.delete(key_hash)
    return {"deleted": deleted}


@router.post("/kv/heat")
async def kv_heat(req: HeatReportRequest):
    store.report_heat(req.key_hash)
    return {"ok": True}


@router.post("/namespace/delete")
async def namespace_delete(namespace: str):
    count = store.delete_namespace(namespace)
    return {"deleted": True, "count": count}


@router.post("/vacuum")
async def vacuum():
    return {"ok": True, "message": "Vacuum not implemented in v1"}


@router.post("/v1/blocks/put-batch")
async def put_batch_blocks(request: Request):
    from kvpilot.common.models import BatchPutBlocksRequest, BatchPutBlocksResponse
    
    body = await request.json()
    req = BatchPutBlocksRequest(**body)
    
    if not hasattr(store, 'put_blocks'):
        raise HTTPException(status_code=501, detail="Batch block API not implemented")
    
    result = store.put_blocks(req.blocks, req.namespace, req.model_fingerprint)
    return result.model_dump()


@router.post("/v1/blocks/get-batch")
async def get_batch_blocks(request: Request):
    from kvpilot.common.models import BatchGetBlocksRequest, BatchGetBlocksResponse
    
    body = await request.json()
    req = BatchGetBlocksRequest(**body)
    
    if not hasattr(store, 'get_blocks'):
        raise HTTPException(status_code=501, detail="Batch block API not implemented")
    
    result = store.get_blocks(req.block_keys, req.namespace, req.model_fingerprint)
    return result.model_dump()


@router.post("/v1/blocks/head-batch")
async def head_batch_blocks(request: Request):
    from kvpilot.common.models import BatchGetBlocksRequest
    
    body = await request.json()
    req = BatchGetBlocksRequest(**body)
    
    if not hasattr(store, 'head_blocks'):
        raise HTTPException(status_code=501, detail="Batch block API not implemented")
    
    result = store.head_blocks(req.block_keys, req.namespace, req.model_fingerprint)
    return result.model_dump()


@router.delete("/v1/blocks/delete-prefix")
async def delete_prefix_blocks(namespace: str, request_key_prefix: str):
    if not hasattr(store, 'delete_request_prefix'):
        raise HTTPException(status_code=501, detail="Batch block API not implemented")
    
    count = store.delete_request_prefix(namespace, request_key_prefix)
    return {"deleted": True, "count": count}


@router.get("/v1/blocks/stats")
async def get_block_stats(namespace: str = None):
    if not hasattr(store, 'get_block_stats'):
        return {"blocks": 0, "bytes": 0, "layers": {}}
    
    stats = store.get_block_stats(namespace)
    return stats

