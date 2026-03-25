import logging
import asyncio
from typing import Any, Dict, List, Optional, Set, Tuple, Iterable
from kvpilot.integrations.vllm.versioning import assert_supported_vllm_version
from kvpilot.integrations.vllm.profile import RybkModelProfileResolver
from kvpilot.integrations.vllm.keys import compute_request_key, build_block_keys_for_layer
from kvpilot.integrations.vllm.block_codec import (
    extract_blocks_from_layer,
    inject_blocks_into_layer,
    UnsupportedKVLayoutError,
    compute_block_checksum,
)
from kvpilot.integrations.vllm.state import (
    ConnectorStateManager,
    RequestLoadPlan,
    RequestSavePlan,
    RequestStatus,
)
from kvpilot.integrations.vllm.transport import BlockTransport
from kvpilot.integrations.vllm.fallback import (
    should_fallback_on_error,
    record_fallback,
    FallbackPolicy,
    get_fallback_policy_from_config,
)
from kvpilot.common.time import now_ms
from kvpilot.common.models import BlockKey, BlockMeta

logger = logging.getLogger(__name__)


try:
    from vllm.worker.kv_connector import KVConnectorBase_V1
    VLLM_AVAILABLE = True
except ImportError:
    logger.warning("vLLM not available, using mock base class")
    KVConnectorBase_V1 = object
    VLLM_AVAILABLE = False


class RybkKVConnector(KVConnectorBase_V1):
    
    def __init__(
        self,
        vllm_config: Any,
        kv_transfer_config: Any,
    ):
        if VLLM_AVAILABLE:
            assert_supported_vllm_version(strict=True)
        
        self.vllm_config = vllm_config
        self.kv_transfer_config = kv_transfer_config
        
        extra_config = kv_transfer_config.kv_connector_extra_config or {}
        
        self.controller_url = extra_config.get("controller_url", "http://localhost:7000")
        self.tenant = extra_config.get("tenant", "default")
        self.stage = extra_config.get("stage", "exp")
        self.mode = extra_config.get("mode", "prefix_reuse")
        self.role = kv_transfer_config.kv_role or "kv_both"
        
        self.enable_async_load = extra_config.get("enable_async_load", True)
        self.enable_async_save = extra_config.get("enable_async_save", True)
        self.timeout_ms = extra_config.get("timeout_ms", 5000)
        self.compression = extra_config.get("compression", "none")
        
        self.fallback_policy = get_fallback_policy_from_config(extra_config)
        self.load_failure_policy = kv_transfer_config.kv_load_failure_policy or "recompute"
        
        profile = RybkModelProfileResolver.resolve_model_profile(vars(vllm_config))
        self.model_fingerprint = RybkModelProfileResolver.compute_model_fingerprint(profile)
        self.namespace = RybkModelProfileResolver.build_namespace(profile, self.tenant, self.stage)
        self.block_size_tokens = profile.block_size_tokens
        self.num_layers = profile.num_layers
        
        self.state_manager = ConnectorStateManager()
        self.transport = BlockTransport(
            controller_url=self.controller_url,
            timeout_ms=self.timeout_ms,
        )
        
        self.kv_caches: Dict[str, Any] = {}
        self.metrics = None
        
        logger.info(
            f"RybkKVConnector initialized: namespace={self.namespace}, "
            f"role={self.role}, mode={self.mode}, "
            f"fail_policy={self.fallback_policy}, "
            f"async_load={self.enable_async_load}, async_save={self.enable_async_save}"
        )
    
    @classmethod
    def get_required_kvcache_layout(cls, vllm_config: Any) -> Optional[str]:
        return None
    
    @classmethod
    def requires_piecewise_for_cudagraph(cls, extra_config: Dict[str, Any]) -> bool:
        enable_async_load = extra_config.get("enable_async_load", False)
        enable_async_save = extra_config.get("enable_async_save", False)
        return enable_async_load or enable_async_save
    
    @classmethod
    def build_kv_connector_stats(cls, data: Optional[Dict[str, Any]] = None) -> Optional[Any]:
        return None
    
    @classmethod
    def build_prom_metrics(
        cls,
        vllm_config: Any,
        metric_types: Dict[type, type],
        labelnames: List[str],
        per_engine_labelvalues: Dict[int, List[object]],
    ) -> Optional[Any]:
        return None
    
    @property
    def prefer_cross_layer_blocks(self) -> bool:
        return False
    
    def register_kv_caches(self, kv_caches: Dict[str, Any]) -> None:
        self.kv_caches = kv_caches
        logger.info(f"Registered KV caches for {len(kv_caches)} layers")
    
    def register_cross_layers_kv_cache(
        self,
        kv_cache: Any,
        attn_backend: type,
    ) -> None:
        pass
    
    def set_host_xfer_buffer_ops(self, copy_operation: Any) -> None:
        pass
    
    def get_handshake_metadata(self) -> Optional[Any]:
        return None
    
    def set_xfer_handshake_metadata(
        self,
        metadata: Dict[int, Any],
    ) -> None:
        pass
    
    def get_num_new_matched_tokens(
        self,
        request: Any,
        num_computed_tokens: int,
    ) -> Tuple[Optional[int], bool]:
        try:
            if self.role == "kv_producer":
                return (None, False)
            
            request_id = request.request_id
            token_ids = request.inputs.prompt_token_ids
            
            request_key = compute_request_key(token_ids, prefix_only=True)
            
            state = self.state_manager.create_request_state(
                request_id=request_id,
                request_key=request_key,
                namespace=self.namespace,
                model_fingerprint=self.model_fingerprint,
                mode=self.mode,
                role=self.role,
            )
            
            self.state_manager.mark_probe_started(request_id)
            
            prefix_length = (len(token_ids) // self.block_size_tokens) * self.block_size_tokens
            if prefix_length == 0:
                self.state_manager.mark_probe_finished(request_id, 0)
                return (None, False)
            
            num_blocks = prefix_length // self.block_size_tokens
            
            sample_block_keys = []
            for layer_idx in range(min(3, self.num_layers)):
                layer_name = f"layer.{layer_idx}"
                block_keys = build_block_keys_for_layer(
                    tenant=self.tenant,
                    namespace=self.namespace,
                    model_fingerprint=self.model_fingerprint,
                    request_key=request_key,
                    layer_name=layer_name,
                    block_ids=list(range(num_blocks)),
                    block_size_tokens=self.block_size_tokens,
                    token_start_offset=0,
                    kv_group_id=0,
                    is_prefill=True,
                )
                sample_block_keys.extend(block_keys[:min(2, len(block_keys))])
            
            try:
                probe_result = asyncio.run(
                    self.transport.probe_request_prefix(
                        sample_block_keys,
                        self.namespace,
                        self.model_fingerprint,
                        self.block_size_tokens,
                    )
                )
                
                matched_tokens = probe_result.max_matched_tokens
                self.state_manager.mark_probe_finished(request_id, matched_tokens)
                
                logger.info(
                    f"Request {request_id} probe: {matched_tokens} tokens matched "
                    f"({probe_result.matched_blocks} blocks)"
                )
                
                return (matched_tokens if matched_tokens > 0 else None, False)
                
            except Exception as e:
                logger.warning(f"Probe failed for request {request_id}: {str(e)}")
                if should_fallback_on_error(e, self.fallback_policy):
                    record_fallback("probe_failed", request_id, metrics=self.metrics)
                    return (None, False)
                raise
        
        except Exception as e:
            logger.error(f"get_num_new_matched_tokens failed: {str(e)}")
            if should_fallback_on_error(e, self.fallback_policy):
                return (None, False)
            raise
    
    def update_state_after_alloc(
        self,
        request: Any,
        blocks: Any,
        num_external_tokens: int,
    ) -> None:
        try:
            request_id = request.request_id
            state = self.state_manager.get_state(request_id)
            
            if not state:
                logger.warning(f"No state found for request {request_id} during alloc")
                return
            
            block_ids_tuple = blocks.get_block_ids()
            
            kv_group_to_block_ids = {}
            per_layer_block_ids = {}
            total_blocks = 0
            
            for group_idx, block_ids_list in enumerate(block_ids_tuple):
                kv_group_to_block_ids[group_idx] = list(block_ids_list)
                total_blocks += len(block_ids_list)
            
            plan = RequestLoadPlan(
                request_id=request_id,
                request_key=state.request_key,
                namespace=self.namespace,
                model_fingerprint=self.model_fingerprint,
                kv_group_to_block_ids=kv_group_to_block_ids,
                per_layer_block_ids=per_layer_block_ids,
                num_external_tokens=num_external_tokens,
                total_blocks=total_blocks,
            )
            
            self.state_manager.mark_alloc_done(request_id, plan)
            
            logger.debug(
                f"Request {request_id} alloc done: "
                f"{num_external_tokens} external tokens, {total_blocks} blocks"
            )
        
        except Exception as e:
            logger.error(f"update_state_after_alloc failed: {str(e)}")
            if not should_fallback_on_error(e, self.fallback_policy):
                raise
    
    def build_connector_meta(
        self,
        scheduler_output: Any,
    ) -> Any:
        return {}
    
    def build_connector_worker_meta(self) -> Optional[Any]:
        return None
    
    def update_connector_output(self, connector_output: Any) -> None:
        pass
    
    def handle_preemptions(self, preempted_req_ids: Set[str]) -> None:
        for req_id in preempted_req_ids:
            logger.info(f"Handling preemption for request {req_id}")
            self.state_manager.cleanup_request(req_id)
    
    def start_load_kv(
        self,
        forward_context: Any,
        **kwargs: Any,
    ) -> None:
        if self.role == "kv_producer":
            return
        
        try:
            pass
        
        except Exception as e:
            logger.error(f"start_load_kv failed: {str(e)}")
            if not should_fallback_on_error(e, self.fallback_policy):
                raise
    
    def wait_for_layer_load(self, layer_name: str) -> None:
        pass
    
    def save_kv_layer(
        self,
        layer_name: str,
        kv_layer: Any,
        attn_metadata: Any,
        **kwargs: Any,
    ) -> None:
        if self.role == "kv_consumer":
            return
        
        try:
            pass
        
        except Exception as e:
            logger.error(f"save_kv_layer failed for {layer_name}: {str(e)}")
            if not should_fallback_on_error(e, self.fallback_policy):
                raise
    
    def wait_for_save(self) -> None:
        pass
    
    def request_finished(
        self,
        request: Any,
        block_ids: List[int],
    ) -> Tuple[bool, Optional[Dict[str, Any]]]:
        request_id = request.request_id
        
        try:
            state = self.state_manager.get_state(request_id)
            
            if state:
                self.state_manager.mark_request_finished(request_id)
                
                report = {
                    "blocks_loaded": state.num_blocks_loaded,
                    "blocks_saved": state.num_blocks_saved,
                }
                
                logger.debug(f"Request {request_id} finished: {report}")
                
                return (True, report)
            
            return (True, None)
        
        except Exception as e:
            logger.error(f"request_finished failed: {str(e)}")
            return (True, None)
    
    def get_finished(
        self,
        finished_req_ids: Set[str],
    ) -> Tuple[Optional[Set[str]], Optional[Set[str]]]:
        cleaned_req_ids = set()
        
        for req_id in finished_req_ids:
            state = self.state_manager.get_state(req_id)
            if state:
                if state.status in [RequestStatus.FINISHED, RequestStatus.SAVE_COMPLETED]:
                    self.state_manager.cleanup_request(req_id)
                    cleaned_req_ids.add(req_id)
        
        return (cleaned_req_ids if cleaned_req_ids else None, None)
    
    def get_block_ids_with_load_errors(self) -> Set[int]:
        all_error_blocks = set()
        
        for state in self.state_manager.request_states.values():
            all_error_blocks.update(state.load_error_block_ids)
        
        return all_error_blocks
    
    def take_events(self) -> Iterable[Any]:
        return []
    
    def get_kv_connector_stats(self) -> Optional[Any]:
        return None
    
    def shutdown(self) -> None:
        logger.info("RybkKVConnector shutting down")
        self.state_manager.request_states.clear()
        self.state_manager.load_plans.clear()
        self.state_manager.save_plans.clear()
