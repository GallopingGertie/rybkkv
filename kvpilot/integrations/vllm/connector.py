import logging
import asyncio
from typing import Any, Dict, List, Optional
from kvpilot.integrations.vllm.profile import RybkModelProfileResolver
from kvpilot.integrations.vllm.keys import compute_request_key, build_block_keys_for_layer
from kvpilot.integrations.vllm.block_codec import extract_blocks_from_layer, inject_blocks_into_layer
from kvpilot.integrations.vllm.state import ConnectorStateManager, RequestLoadPlan, RequestSavePlan
from kvpilot.integrations.vllm.transport import BlockTransport
from kvpilot.integrations.vllm.fallback import should_fallback_on_error, record_fallback
from kvpilot.integrations.vllm.metadata import build_scheduler_metadata, build_worker_metadata, build_transfer_report
from kvpilot.common.time import now_ms
from kvpilot.common.models import BlockKey

logger = logging.getLogger(__name__)


class RybkKVConnector:
    
    def __init__(
        self,
        controller_url: str,
        namespace: str,
        model_fingerprint: str,
        role: str = "kv_both",
        mode: str = "prefix_reuse",
        tenant: str = "default",
        fail_open: bool = True,
        enable_async_save: bool = True,
        enable_async_load: bool = True,
        timeout_ms: int = 5000,
    ):
        self.controller_url = controller_url
        self.namespace = namespace
        self.model_fingerprint = model_fingerprint
        self.role = role
        self.mode = mode
        self.tenant = tenant
        self.fail_open = fail_open
        self.enable_async_save = enable_async_save
        self.enable_async_load = enable_async_load
        self.timeout_ms = timeout_ms
        
        self.state_manager = ConnectorStateManager()
        self.transport = BlockTransport(
            controller_url=controller_url,
            timeout_ms=timeout_ms,
        )
        
        self.metrics = None
        
        logger.info(
            f"RybkKVConnector initialized: namespace={namespace}, "
            f"role={role}, mode={mode}, fail_open={fail_open}"
        )
    
    def build_connector_meta(
        self,
        request_id: str,
        prompt_token_ids: List[int],
        allocated_blocks: Optional[Dict[str, List[int]]] = None,
        **kwargs
    ) -> Dict[str, Any]:
        
        try:
            request_key = compute_request_key(prompt_token_ids)
            
            num_external_tokens = 0
            per_layer_block_ids = {}
            
            if allocated_blocks:
                per_layer_block_ids = allocated_blocks
                for block_ids in allocated_blocks.values():
                    num_external_tokens += len(block_ids) * 16
            
            metadata = build_scheduler_metadata(
                request_id=request_id,
                request_key=request_key,
                namespace=self.namespace,
                model_fingerprint=self.model_fingerprint,
                num_external_tokens=num_external_tokens,
                per_layer_block_ids=per_layer_block_ids,
                role=self.role,
            )
            
            return metadata
            
        except Exception as e:
            logger.error(f"Failed to build connector metadata: {str(e)}")
            if not self.fail_open:
                raise
            return {}
    
    def update_state_after_alloc(
        self,
        request_id: str,
        metadata: Dict[str, Any],
        allocated_block_table: Dict[str, List[int]],
        **kwargs
    ):
        
        try:
            request_key = metadata.get("request_key", "")
            
            plan = RequestLoadPlan(
                request_id=request_id,
                request_key=request_key,
                namespace=self.namespace,
                model_fingerprint=self.model_fingerprint,
                layers=allocated_block_table,
                total_blocks=sum(len(blocks) for blocks in allocated_block_table.values()),
            )
            
            self.state_manager.load_plans[request_id] = plan
            
            logger.debug(f"Updated state for request {request_id}: {plan.total_blocks} blocks")
            
        except Exception as e:
            logger.error(f"Failed to update state after alloc: {str(e)}")
            if not self.fail_open:
                raise
    
    async def start_load_kv(
        self,
        request_id: str,
        metadata: Dict[str, Any],
        **kwargs
    ):
        
        if self.role == "kv_producer":
            logger.debug(f"Skipping load for producer role: request {request_id}")
            return
        
        try:
            plan = self.state_manager.load_plans.get(request_id)
            if not plan:
                logger.warning(f"No load plan found for request {request_id}")
                return
            
            start_ms = now_ms()
            state = self.state_manager.create_load_state(request_id, plan, start_ms)
            
            if self.enable_async_load:
                asyncio.create_task(self._async_load_all_layers(request_id, plan))
            else:
                await self._sync_load_all_layers(request_id, plan)
            
        except Exception as e:
            logger.error(f"Failed to start load KV: {str(e)}")
            if self.fail_open:
                record_fallback("start_load_error", request_id, metrics=self.metrics)
            else:
                raise
    
    async def wait_for_layer_load(
        self,
        request_id: str,
        layer_name: str,
        **kwargs
    ) -> bool:
        
        try:
            state = self.state_manager.get_load_state(request_id)
            if not state:
                return True
            
            max_wait_ms = self.timeout_ms
            wait_interval_ms = 10
            elapsed_ms = 0
            
            while elapsed_ms < max_wait_ms:
                if state.layers_completed.get(layer_name, False):
                    return True
                
                if state.status == "failed":
                    if self.fail_open:
                        record_fallback("layer_load_failed", request_id, layer_name, self.metrics)
                        return True
                    return False
                
                await asyncio.sleep(wait_interval_ms / 1000.0)
                elapsed_ms += wait_interval_ms
            
            if self.fail_open:
                record_fallback("layer_load_timeout", request_id, layer_name, self.metrics)
                return True
            
            return False
            
        except Exception as e:
            logger.error(f"Failed to wait for layer load: {str(e)}")
            if self.fail_open:
                record_fallback("wait_error", request_id, layer_name, self.metrics)
                return True
            return False
    
    async def save_kv_layer(
        self,
        request_id: str,
        layer_name: str,
        kv_layer: Any,
        attn_metadata: Optional[Any] = None,
        **kwargs
    ):
        
        if self.role == "kv_consumer":
            logger.debug(f"Skipping save for consumer role: request {request_id}")
            return
        
        try:
            plan = self.state_manager.save_plans.get(request_id)
            if not plan:
                block_ids = list(range(10))
                plan = RequestSavePlan(
                    request_id=request_id,
                    request_key=compute_request_key([]),
                    namespace=self.namespace,
                    model_fingerprint=self.model_fingerprint,
                    layers={layer_name: block_ids},
                    total_blocks=len(block_ids),
                )
                self.state_manager.save_plans[request_id] = plan
            
            block_ids = plan.layers.get(layer_name, [])
            if not block_ids:
                return
            
            extracted_blocks = extract_blocks_from_layer(kv_layer, block_ids, attn_metadata)
            
            blocks_to_save = []
            for block_id, block_bytes, meta in extracted_blocks:
                block_key = BlockKey(
                    tenant=self.tenant,
                    namespace=self.namespace,
                    model_fingerprint=self.model_fingerprint,
                    request_key=plan.request_key,
                    layer_name=layer_name,
                    block_id=block_id,
                    chunk_id=0,
                    is_prefill=True,
                    token_start=0,
                    token_end=0,
                )
                
                blocks_to_save.append({
                    "key": block_key.model_dump(),
                    "data": block_bytes.hex(),
                    "meta": meta,
                })
            
            if self.enable_async_save:
                asyncio.create_task(
                    self._async_save_blocks(request_id, layer_name, blocks_to_save)
                )
            else:
                await self._sync_save_blocks(request_id, layer_name, blocks_to_save)
            
        except NotImplementedError as e:
            logger.warning(f"Block extraction not implemented: {str(e)}")
            if self.fail_open:
                record_fallback("save_not_implemented", request_id, layer_name, self.metrics)
        except Exception as e:
            logger.error(f"Failed to save KV layer: {str(e)}")
            if self.fail_open:
                record_fallback("save_error", request_id, layer_name, self.metrics)
            else:
                raise
    
    async def wait_for_save(self, request_id: str, **kwargs) -> bool:
        
        try:
            state = self.state_manager.get_save_state(request_id)
            if not state:
                return True
            
            max_wait_ms = self.timeout_ms
            wait_interval_ms = 10
            elapsed_ms = 0
            
            while elapsed_ms < max_wait_ms:
                if state.status == "completed":
                    return True
                
                if state.status == "failed":
                    if self.fail_open:
                        record_fallback("save_failed", request_id, metrics=self.metrics)
                        return True
                    return False
                
                await asyncio.sleep(wait_interval_ms / 1000.0)
                elapsed_ms += wait_interval_ms
            
            if self.fail_open:
                record_fallback("save_timeout", request_id, metrics=self.metrics)
                return True
            
            return False
            
        except Exception as e:
            logger.error(f"Failed to wait for save: {str(e)}")
            if self.fail_open:
                return True
            return False
    
    def request_finished(self, request_id: str, **kwargs) -> Dict[str, Any]:
        
        try:
            load_state = self.state_manager.get_load_state(request_id)
            save_state = self.state_manager.get_save_state(request_id)
            
            blocks_loaded = load_state.loaded_blocks if load_state else 0
            blocks_saved = save_state.saved_blocks if save_state else 0
            
            report = build_transfer_report(
                request_id=request_id,
                blocks_loaded=blocks_loaded,
                blocks_saved=blocks_saved,
            )
            
            self.state_manager.cleanup_request(request_id)
            
            logger.debug(f"Request finished: {request_id}, report: {report}")
            
            return report
            
        except Exception as e:
            logger.error(f"Failed to handle request_finished: {str(e)}")
            return {}
    
    async def _async_load_all_layers(self, request_id: str, plan: RequestLoadPlan):
        
        try:
            for layer_name, block_ids in plan.layers.items():
                block_keys = build_block_keys_for_layer(
                    self.tenant,
                    self.namespace,
                    self.model_fingerprint,
                    plan.request_key,
                    layer_name,
                    block_ids,
                )
                
                response = await self.transport.fetch_blocks_for_request(
                    block_keys,
                    self.namespace,
                    self.model_fingerprint,
                )
                
                self.state_manager.update_load_progress(request_id, layer_name, len(response.hits))
            
            self.state_manager.mark_load_completed(request_id)
            
        except Exception as e:
            logger.error(f"Async load failed: {str(e)}")
            self.state_manager.mark_load_failed(request_id, str(e))
    
    async def _sync_load_all_layers(self, request_id: str, plan: RequestLoadPlan):
        
        await self._async_load_all_layers(request_id, plan)
    
    async def _async_save_blocks(self, request_id: str, layer_name: str, blocks: List[Dict]):
        
        try:
            response = await self.transport.store_blocks_for_request(
                blocks,
                self.namespace,
                self.model_fingerprint,
            )
            
            self.state_manager.update_save_progress(request_id, layer_name, response.success_count)
            
        except Exception as e:
            logger.error(f"Async save failed: {str(e)}")
            state = self.state_manager.get_save_state(request_id)
            if state:
                state.error = str(e)
    
    async def _sync_save_blocks(self, request_id: str, layer_name: str, blocks: List[Dict]):
        
        await self._async_save_blocks(request_id, layer_name, blocks)
