import asyncio
import logging
from typing import List, Dict, Any, Optional
from kvpilot.sdk.client import KVCacheBlockClient
from kvpilot.common.models import BlockKey, BatchGetBlocksResponse, BatchPutBlocksResponse, ProbeResult
from kvpilot.sdk.errors import RemoteLoadTimeoutError, RemoteSaveTimeoutError

logger = logging.getLogger(__name__)


class BlockTransport:
    
    def __init__(
        self,
        controller_url: str,
        timeout_ms: int = 5000,
        max_batch_size: int = 1000,
    ):
        self.client = KVCacheBlockClient(
            controller_url=controller_url,
            request_timeout_ms=timeout_ms,
        )
        self.timeout_ms = timeout_ms
        self.max_batch_size = max_batch_size
    
    async def probe_request_prefix(
        self,
        block_keys: List[BlockKey],
        namespace: str,
        model_fingerprint: str,
        block_size_tokens: int = 16,
    ) -> ProbeResult:
        try:
            block_keys_dicts = [bk.model_dump() for bk in block_keys]
            
            response = await asyncio.wait_for(
                self.client.head_blocks(block_keys_dicts, namespace, model_fingerprint),
                timeout=self.timeout_ms / 1000.0
            )
            
            per_layer_hits = {}
            for hit in response.hits:
                layer_name = hit["key"]["layer_name"]
                per_layer_hits[layer_name] = per_layer_hits.get(layer_name, 0) + 1
            
            matched_blocks = len(response.hits)
            max_matched_tokens = matched_blocks * block_size_tokens
            partial_hit = matched_blocks > 0 and len(response.misses) > 0
            
            return ProbeResult(
                max_matched_tokens=max_matched_tokens,
                matched_blocks=matched_blocks,
                per_layer_hits=per_layer_hits,
                partial_hit=partial_hit,
                datanode_distribution={},
            )
            
        except asyncio.TimeoutError:
            logger.warning(f"Probe timeout after {self.timeout_ms}ms")
            return ProbeResult()
        except Exception as e:
            logger.error(f"Failed to probe request prefix: {str(e)}")
            return ProbeResult()
    
    async def fetch_blocks_for_request(
        self,
        block_keys: List[BlockKey],
        namespace: str,
        model_fingerprint: str,
    ) -> BatchGetBlocksResponse:
        try:
            block_keys_dicts = [bk.model_dump() for bk in block_keys]
            
            batches = [
                block_keys_dicts[i:i + self.max_batch_size]
                for i in range(0, len(block_keys_dicts), self.max_batch_size)
            ]
            
            all_hits = []
            all_misses = []
            
            for batch in batches:
                response = await asyncio.wait_for(
                    self.client.get_blocks(batch, namespace, model_fingerprint),
                    timeout=self.timeout_ms / 1000.0
                )
                all_hits.extend(response.hits)
                all_misses.extend(response.misses)
            
            return BatchGetBlocksResponse(
                hits=all_hits,
                misses=all_misses,
            )
            
        except asyncio.TimeoutError:
            raise RemoteLoadTimeoutError(f"Load timeout after {self.timeout_ms}ms")
        except Exception as e:
            logger.error(f"Failed to fetch blocks: {str(e)}")
            return BatchGetBlocksResponse(misses=block_keys)
    
    async def store_blocks_for_request(
        self,
        blocks: List[Dict[str, Any]],
        namespace: str,
        model_fingerprint: str,
    ) -> BatchPutBlocksResponse:
        try:
            batches = [
                blocks[i:i + self.max_batch_size]
                for i in range(0, len(blocks), self.max_batch_size)
            ]
            
            total_success = 0
            total_rejected = 0
            all_errors = []
            
            for batch in batches:
                response = await asyncio.wait_for(
                    self.client.put_blocks(batch, namespace, model_fingerprint),
                    timeout=self.timeout_ms / 1000.0
                )
                total_success += response.success_count
                total_rejected += response.rejected_count
                all_errors.extend(response.errors)
            
            return BatchPutBlocksResponse(
                success_count=total_success,
                rejected_count=total_rejected,
                errors=all_errors,
            )
            
        except asyncio.TimeoutError:
            raise RemoteSaveTimeoutError(f"Save timeout after {self.timeout_ms}ms")
        except Exception as e:
            logger.error(f"Failed to store blocks: {str(e)}")
            return BatchPutBlocksResponse(
                rejected_count=len(blocks),
                errors=[str(e)],
            )
    
    async def cleanup_request_prefix(
        self,
        namespace: str,
        request_key: str,
    ) -> int:
        try:
            result = await self.client.delete_request_prefix(namespace, request_key)
            return result.get("count", 0)
        except Exception as e:
            logger.error(f"Failed to cleanup request prefix: {str(e)}")
            return 0
