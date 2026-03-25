from typing import Dict, List, Optional, Set, Tuple
from dataclasses import dataclass, field
from enum import Enum
import logging

logger = logging.getLogger(__name__)


class RequestStatus(str, Enum):
    PENDING = "pending"
    PROBE_STARTED = "probe_started"
    PROBE_FINISHED = "probe_finished"
    ALLOC_DONE = "alloc_done"
    LOAD_STARTED = "load_started"
    LOADING = "loading"
    LOAD_COMPLETED = "load_completed"
    LOAD_FAILED = "load_failed"
    SAVE_STARTED = "save_started"
    SAVING = "saving"
    SAVE_COMPLETED = "save_completed"
    SAVE_FAILED = "save_failed"
    FINISHED = "finished"
    CLEANED_UP = "cleaned_up"


@dataclass
class RequestLoadPlan:
    request_id: str
    request_key: str
    namespace: str
    model_fingerprint: str
    kv_group_to_block_ids: Dict[int, List[int]] = field(default_factory=dict)
    per_layer_block_ids: Dict[str, List[int]] = field(default_factory=dict)
    num_external_tokens: int = 0
    total_blocks: int = 0


@dataclass
class RequestSavePlan:
    request_id: str
    request_key: str
    namespace: str
    model_fingerprint: str
    kv_group_to_block_ids: Dict[int, List[int]] = field(default_factory=dict)
    per_layer_block_ids: Dict[str, List[int]] = field(default_factory=dict)
    total_blocks: int = 0


@dataclass
class ConnectorRequestState:
    request_id: str
    request_key: str
    namespace: str
    model_fingerprint: str
    mode: str
    role: str
    status: RequestStatus = RequestStatus.PENDING
    
    num_local_tokens: int = 0
    num_external_tokens: int = 0
    
    kv_group_to_block_ids: Dict[int, List[int]] = field(default_factory=dict)
    per_layer_load_plan: Dict[str, List[int]] = field(default_factory=dict)
    per_layer_save_plan: Dict[str, List[int]] = field(default_factory=dict)
    
    layers_loaded: Set[str] = field(default_factory=set)
    layers_saved: Set[str] = field(default_factory=set)
    
    num_blocks_to_load: int = 0
    num_blocks_loaded: int = 0
    num_blocks_to_save: int = 0
    num_blocks_saved: int = 0
    
    load_error_block_ids: Set[int] = field(default_factory=set)
    
    load_start_ms: Optional[int] = None
    load_end_ms: Optional[int] = None
    save_start_ms: Optional[int] = None
    save_end_ms: Optional[int] = None
    
    fallback_reason: Optional[str] = None
    error_message: Optional[str] = None


class ConnectorStateManager:
    
    def __init__(self):
        self.request_states: Dict[str, ConnectorRequestState] = {}
        self.load_plans: Dict[str, RequestLoadPlan] = {}
        self.save_plans: Dict[str, RequestSavePlan] = {}
    
    def create_request_state(
        self,
        request_id: str,
        request_key: str,
        namespace: str,
        model_fingerprint: str,
        mode: str,
        role: str,
    ) -> ConnectorRequestState:
        state = ConnectorRequestState(
            request_id=request_id,
            request_key=request_key,
            namespace=namespace,
            model_fingerprint=model_fingerprint,
            mode=mode,
            role=role,
            status=RequestStatus.PENDING,
        )
        self.request_states[request_id] = state
        return state
    
    def get_state(self, request_id: str) -> Optional[ConnectorRequestState]:
        return self.request_states.get(request_id)
    
    def update_status(self, request_id: str, status: RequestStatus):
        if request_id in self.request_states:
            self.request_states[request_id].status = status
            logger.debug(f"Request {request_id} status: {status.value}")
    
    def mark_probe_started(self, request_id: str):
        self.update_status(request_id, RequestStatus.PROBE_STARTED)
    
    def mark_probe_finished(self, request_id: str, matched_tokens: int):
        if request_id in self.request_states:
            self.request_states[request_id].num_external_tokens = matched_tokens
            self.update_status(request_id, RequestStatus.PROBE_FINISHED)
    
    def mark_alloc_done(self, request_id: str, plan: RequestLoadPlan):
        if request_id in self.request_states:
            state = self.request_states[request_id]
            state.kv_group_to_block_ids = plan.kv_group_to_block_ids
            state.per_layer_load_plan = plan.per_layer_block_ids
            state.num_blocks_to_load = plan.total_blocks
            self.load_plans[request_id] = plan
            self.update_status(request_id, RequestStatus.ALLOC_DONE)
    
    def mark_load_started(self, request_id: str, start_ms: int):
        if request_id in self.request_states:
            self.request_states[request_id].load_start_ms = start_ms
            self.update_status(request_id, RequestStatus.LOAD_STARTED)
    
    def mark_layer_loaded(self, request_id: str, layer_name: str, blocks_loaded: int):
        if request_id in self.request_states:
            state = self.request_states[request_id]
            state.layers_loaded.add(layer_name)
            state.num_blocks_loaded += blocks_loaded
            self.update_status(request_id, RequestStatus.LOADING)
    
    def mark_load_completed(self, request_id: str, end_ms: int):
        if request_id in self.request_states:
            self.request_states[request_id].load_end_ms = end_ms
            self.update_status(request_id, RequestStatus.LOAD_COMPLETED)
    
    def mark_load_failed(self, request_id: str, reason: str, error_block_ids: Set[int]):
        if request_id in self.request_states:
            state = self.request_states[request_id]
            state.fallback_reason = reason
            state.load_error_block_ids.update(error_block_ids)
            self.update_status(request_id, RequestStatus.LOAD_FAILED)
    
    def mark_save_started(self, request_id: str, start_ms: int, plan: RequestSavePlan):
        if request_id in self.request_states:
            state = self.request_states[request_id]
            state.save_start_ms = start_ms
            state.per_layer_save_plan = plan.per_layer_block_ids
            state.num_blocks_to_save = plan.total_blocks
            self.save_plans[request_id] = plan
            self.update_status(request_id, RequestStatus.SAVE_STARTED)
    
    def mark_layer_saved(self, request_id: str, layer_name: str, blocks_saved: int):
        if request_id in self.request_states:
            state = self.request_states[request_id]
            state.layers_saved.add(layer_name)
            state.num_blocks_saved += blocks_saved
            self.update_status(request_id, RequestStatus.SAVING)
    
    def mark_save_completed(self, request_id: str, end_ms: int):
        if request_id in self.request_states:
            self.request_states[request_id].save_end_ms = end_ms
            self.update_status(request_id, RequestStatus.SAVE_COMPLETED)
    
    def mark_save_failed(self, request_id: str, reason: str):
        if request_id in self.request_states:
            state = self.request_states[request_id]
            state.fallback_reason = reason
            self.update_status(request_id, RequestStatus.SAVE_FAILED)
    
    def mark_request_finished(self, request_id: str):
        self.update_status(request_id, RequestStatus.FINISHED)
    
    def cleanup_request(self, request_id: str):
        self.update_status(request_id, RequestStatus.CLEANED_UP)
        self.request_states.pop(request_id, None)
        self.load_plans.pop(request_id, None)
        self.save_plans.pop(request_id, None)
    
    def is_layer_loaded(self, request_id: str, layer_name: str) -> bool:
        state = self.get_state(request_id)
        if not state:
            return True
        return layer_name in state.layers_loaded
    
    def get_load_error_block_ids(self, request_id: str) -> Set[int]:
        state = self.get_state(request_id)
        if not state:
            return set()
        return state.load_error_block_ids
