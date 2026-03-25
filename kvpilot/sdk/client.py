import httpx
import random
from typing import Optional
from kvpilot.common.models import (
    GetRequest,
    GetResponse,
    PutRequest,
    PutResponse,
    DeleteRequest,
    DeleteResponse,
    ComputeBackedGetRequest,
    NamespaceDeleteRequest,
    CacheSource,
)
from kvpilot.common.hashing import canonical_key, hash_key, namespace_id
from kvpilot.common.time import now_ms
from kvpilot.sdk.local_cache import LocalCache
from kvpilot.sdk.router import Router
from kvpilot.sdk.errors import DataNodeUnavailable, WritebackFailed


class KVCacheClient:
    def __init__(
        self,
        controller_url: str,
        l1_capacity_bytes: int = 1073741824,
        l1_ttl_ms: int = 1800000,
        l1_shards: int = 64,
        l1_admit_on_remote_hit: bool = True,
        l1_admit_on_compute: bool = True,
        heat_report_sample_rate: float = 0.1,
        request_timeout_ms: int = 2000,
    ):
        self.controller_url = controller_url
        self.l1_admit_on_remote_hit = l1_admit_on_remote_hit
        self.l1_admit_on_compute = l1_admit_on_compute
        self.heat_report_sample_rate = heat_report_sample_rate
        self.request_timeout_ms = request_timeout_ms

        self.local_cache = LocalCache(l1_capacity_bytes, l1_shards, l1_ttl_ms)
        self.router = Router(controller_url)

    async def get(self, req: GetRequest) -> GetResponse:
        start = now_ms()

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

        local_value = self.local_cache.get(key_hash)
        if local_value:
            if random.random() < self.heat_report_sample_rate:
                await self._report_heat(req, key_hash)

            latency = now_ms() - start
            return GetResponse(
                found=True,
                source=CacheSource.LOCAL_HIT,
                value=local_value,
                latency_ms=latency,
            )

        ns = namespace_id(req.tenant, req.model_id, req.version, req.table)
        node = await self.router.route(ns, key_hash)
        if not node:
            return GetResponse(found=False, latency_ms=now_ms() - start)

        remote_value = await self._remote_get(node, req)
        if remote_value:
            if self.l1_admit_on_remote_hit:
                self.local_cache.put(key_hash, remote_value)

            latency = now_ms() - start
            return GetResponse(
                found=True,
                source=CacheSource.REMOTE_HIT,
                value=remote_value,
                latency_ms=latency,
            )

        latency = now_ms() - start
        return GetResponse(found=False, latency_ms=latency)

    async def put(self, req: PutRequest) -> PutResponse:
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

        node = await self.router.route(ns, key_hash)
        if not node:
            return PutResponse(admitted=False, reason="no_node")

        result = await self._remote_put(node, req)
        return result

    async def delete(self, req: DeleteRequest) -> DeleteResponse:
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

        self.local_cache.delete(key_hash)

        node = await self.router.route(ns, key_hash)
        if not node:
            return DeleteResponse(deleted=False)

        await self._remote_delete(node, req)
        return DeleteResponse(deleted=True)

    async def get_or_compute(self, req: ComputeBackedGetRequest) -> GetResponse:
        from kvpilot.compute.mock_backend import MockInferenceBackend

        start = now_ms()

        get_req = GetRequest(
            tenant=req.tenant,
            model_id=req.model_id,
            version=req.version,
            tokenizer_id=req.tokenizer_id,
            prefix_hash=req.prefix_hash,
            chunk_id=req.chunk_id,
            layer_group=req.layer_group,
            table=req.table,
        )

        get_resp = await self.get(get_req)
        if get_resp.found:
            return get_resp

        backend = MockInferenceBackend()
        compute_result = await backend.compute(
            model_size_tag=req.model_size_tag,
            tokens=req.tokens,
            kv_bytes=req.value_size_bytes,
        )

        put_req = PutRequest(
            tenant=req.tenant,
            model_id=req.model_id,
            version=req.version,
            tokenizer_id=req.tokenizer_id,
            prefix_hash=req.prefix_hash,
            chunk_id=req.chunk_id,
            layer_group=req.layer_group,
            table=req.table,
            value=compute_result["blob"],
            ttl_ms=3600000,
            compute_cost_ms=compute_result["compute_ms"],
            tokens=req.tokens,
            model_size_tag=req.model_size_tag,
        )

        try:
            await self.put(put_req)
        except Exception:
            pass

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

        if self.l1_admit_on_compute:
            self.local_cache.put(key_hash, compute_result["blob"])

        latency = now_ms() - start
        return GetResponse(
            found=True,
            source=CacheSource.RECOMPUTE,
            value=compute_result["blob"],
            latency_ms=latency,
        )

    async def namespace_delete(self, req: NamespaceDeleteRequest) -> DeleteResponse:
        ns = namespace_id(req.tenant, req.model_id, req.version, req.table)

        ring = await self.router.get_ring()
        for node in ring.nodes:
            try:
                await self._remote_namespace_delete(node, ns)
            except Exception:
                pass


class BlockClientMixin:
    
    async def put_blocks(self, blocks: list[dict], namespace: str, model_fingerprint: str, node=None):
        from kvpilot.sdk.protocol import BlockPutRequest
        from kvpilot.common.models import BatchPutBlocksResponse
        
        if not node:
            ring = await self.router.get_ring()
            if not ring.nodes:
                return BatchPutBlocksResponse(rejected_count=len(blocks), errors=["No nodes available"])
            node = ring.nodes[0]
        
        url = f"http://{node.host}:{node.port}/v1/blocks/put-batch"
        timeout = getattr(self, 'request_timeout_ms', 5000) / 1000.0
        
        payload = {
            "blocks": blocks,
            "namespace": namespace,
            "model_fingerprint": model_fingerprint,
        }
        
        async with httpx.AsyncClient() as client:
            try:
                resp = await client.post(url, json=payload, timeout=timeout)
                resp.raise_for_status()
                data = resp.json()
                return BatchPutBlocksResponse(**data)
            except Exception as e:
                return BatchPutBlocksResponse(
                    rejected_count=len(blocks),
                    errors=[str(e)]
                )
    
    async def get_blocks(self, block_keys: list[dict], namespace: str, model_fingerprint: str, node=None):
        from kvpilot.sdk.protocol import BlockGetRequest
        from kvpilot.common.models import BatchGetBlocksResponse
        
        if not node:
            ring = await self.router.get_ring()
            if not ring.nodes:
                return BatchGetBlocksResponse(misses=block_keys)
            node = ring.nodes[0]
        
        url = f"http://{node.host}:{node.port}/v1/blocks/get-batch"
        timeout = getattr(self, 'request_timeout_ms', 5000) / 1000.0
        
        payload = {
            "block_keys": block_keys,
            "namespace": namespace,
            "model_fingerprint": model_fingerprint,
        }
        
        async with httpx.AsyncClient() as client:
            try:
                resp = await client.post(url, json=payload, timeout=timeout)
                resp.raise_for_status()
                data = resp.json()
                return BatchGetBlocksResponse(**data)
            except Exception as e:
                return BatchGetBlocksResponse(misses=block_keys)
    
    async def head_blocks(self, block_keys: list[dict], namespace: str, model_fingerprint: str, node=None):
        from kvpilot.sdk.protocol import BlockHeadRequest
        from kvpilot.common.models import BatchGetBlocksResponse
        
        if not node:
            ring = await self.router.get_ring()
            if not ring.nodes:
                return BatchGetBlocksResponse(misses=block_keys)
            node = ring.nodes[0]
        
        url = f"http://{node.host}:{node.port}/v1/blocks/head-batch"
        timeout = getattr(self, 'request_timeout_ms', 5000) / 1000.0
        
        payload = {
            "block_keys": block_keys,
            "namespace": namespace,
            "model_fingerprint": model_fingerprint,
        }
        
        async with httpx.AsyncClient() as client:
            try:
                resp = await client.post(url, json=payload, timeout=timeout)
                resp.raise_for_status()
                data = resp.json()
                return BatchGetBlocksResponse(**data)
            except Exception:
                return BatchGetBlocksResponse(misses=block_keys)
    
    async def delete_request_prefix(self, namespace: str, request_key_prefix: str, node=None):
        if not node:
            ring = await self.router.get_ring()
            if not ring.nodes:
                return {"deleted": False, "count": 0}
            node = ring.nodes[0]
        
        url = f"http://{node.host}:{node.port}/v1/blocks/delete-prefix"
        params = {
            "namespace": namespace,
            "request_key_prefix": request_key_prefix,
        }
        
        async with httpx.AsyncClient() as client:
            try:
                resp = await client.delete(url, params=params, timeout=5.0)
                resp.raise_for_status()
                return resp.json()
            except Exception:
                return {"deleted": False, "count": 0}
    
    async def async_put_blocks(self, blocks: list[dict], namespace: str, model_fingerprint: str):
        import asyncio
        return await asyncio.create_task(self.put_blocks(blocks, namespace, model_fingerprint))
    
    async def async_get_blocks(self, block_keys: list[dict], namespace: str, model_fingerprint: str):
        import asyncio
        return await asyncio.create_task(self.get_blocks(block_keys, namespace, model_fingerprint))


class KVCacheBlockClient(KVCacheClient, BlockClientMixin):
    pass


        return DeleteResponse(deleted=True)

    async def _remote_get(self, node, req: GetRequest) -> Optional[bytes]:
        url = f"http://{node.host}:{node.port}/kv/get"
        timeout = self.request_timeout_ms / 1000.0

        payload = {
            "tenant": req.tenant,
            "model_id": req.model_id,
            "version": req.version,
            "tokenizer_id": req.tokenizer_id,
            "prefix_hash": req.prefix_hash,
            "chunk_id": req.chunk_id,
            "layer_group": req.layer_group,
            "table": req.table,
        }

        async with httpx.AsyncClient() as client:
            try:
                resp = await client.post(url, json=payload, timeout=timeout)
                if resp.status_code == 404:
                    return None
                resp.raise_for_status()
                data = resp.json()
                if data.get("found"):
                    return bytes.fromhex(data["blob"])
                return None
            except Exception:
                return None

    async def _remote_put(self, node, req: PutRequest) -> PutResponse:
        url = f"http://{node.host}:{node.port}/kv/put"
        timeout = self.request_timeout_ms / 1000.0

        payload = {
            "tenant": req.tenant,
            "model_id": req.model_id,
            "version": req.version,
            "tokenizer_id": req.tokenizer_id,
            "prefix_hash": req.prefix_hash,
            "chunk_id": req.chunk_id,
            "layer_group": req.layer_group,
            "table": req.table,
            "blob": req.value,
            "ttl_ms": req.ttl_ms,
            "compute_cost_ms": req.compute_cost_ms,
            "tokens": req.tokens,
            "model_size_tag": req.model_size_tag,
        }

        async with httpx.AsyncClient() as client:
            try:
                resp = await client.post(url, json=payload, timeout=timeout)
                resp.raise_for_status()
                data = resp.json()
                return PutResponse(**data)
            except Exception as e:
                raise WritebackFailed(str(e))

    async def _remote_delete(self, node, req: DeleteRequest):
        url = f"http://{node.host}:{node.port}/kv/delete"

        payload = {
            "tenant": req.tenant,
            "model_id": req.model_id,
            "version": req.version,
            "tokenizer_id": req.tokenizer_id,
            "prefix_hash": req.prefix_hash,
            "chunk_id": req.chunk_id,
            "layer_group": req.layer_group,
            "table": req.table,
        }

        async with httpx.AsyncClient() as client:
            await client.post(url, json=payload, timeout=2.0)

    async def _remote_namespace_delete(self, node, namespace: str):
        url = f"http://{node.host}:{node.port}/namespace/delete"
        async with httpx.AsyncClient() as client:
            await client.post(url, params={"namespace": namespace}, timeout=5.0)

    async def _report_heat(self, req: GetRequest, key_hash: str):
        ns = namespace_id(req.tenant, req.model_id, req.version, req.table)
        node = await self.router.route(ns, key_hash)
        if not node:
            return

        url = f"http://{node.host}:{node.port}/kv/heat"
        async with httpx.AsyncClient() as client:
            try:
                await client.post(url, json={"key_hash": key_hash}, timeout=1.0)
            except Exception:
                pass
