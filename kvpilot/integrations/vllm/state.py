from typing import Dict, List, Optional, Any
from pydantic import BaseModel, Field


class InflightLoadState(BaseModel):
    request_id: str
    request_key: str
    namespace: str
    start_ms: int
    total_blocks: int = 0
    loaded_blocks: int = 0
    layers_completed: Dict[str, bool] = Field(default_factory=dict)
    status: str = "pending"
    error: Optional[str] = None


class InflightSaveState(BaseModel):
    request_id: str
    request_key: str
    namespace: str
    start_ms: int
    total_blocks: int = 0
    saved_blocks: int = 0
    layers_completed: Dict[str, bool] = Field(default_factory=dict)
    status: str = "pending"
    error: Optional[str] = None


class RequestLoadPlan(BaseModel):
    request_id: str
    request_key: str
    namespace: str
    model_fingerprint: str
    layers: Dict[str, List[int]] = Field(default_factory=dict)
    num_external_tokens: int = 0
    total_blocks: int = 0


class RequestSavePlan(BaseModel):
    request_id: str
    request_key: str
    namespace: str
    model_fingerprint: str
    layers: Dict[str, List[int]] = Field(default_factory=dict)
    total_blocks: int = 0


class ConnectorStateManager:
    
    def __init__(self):
        self.inflight_loads: Dict[str, InflightLoadState] = {}
        self.inflight_saves: Dict[str, InflightSaveState] = {}
        self.load_plans: Dict[str, RequestLoadPlan] = {}
        self.save_plans: Dict[str, RequestSavePlan] = {}
    
    def create_load_state(self, request_id: str, plan: RequestLoadPlan, start_ms: int) -> InflightLoadState:
        state = InflightLoadState(
            request_id=request_id,
            request_key=plan.request_key,
            namespace=plan.namespace,
            start_ms=start_ms,
            total_blocks=plan.total_blocks,
            status="loading",
        )
        self.inflight_loads[request_id] = state
        return state
    
    def create_save_state(self, request_id: str, plan: RequestSavePlan, start_ms: int) -> InflightSaveState:
        state = InflightSaveState(
            request_id=request_id,
            request_key=plan.request_key,
            namespace=plan.namespace,
            start_ms=start_ms,
            total_blocks=plan.total_blocks,
            status="saving",
        )
        self.inflight_saves[request_id] = state
        return state
    
    def update_load_progress(self, request_id: str, layer_name: str, blocks_loaded: int):
        if request_id in self.inflight_loads:
            state = self.inflight_loads[request_id]
            state.loaded_blocks += blocks_loaded
            state.layers_completed[layer_name] = True
    
    def update_save_progress(self, request_id: str, layer_name: str, blocks_saved: int):
        if request_id in self.inflight_saves:
            state = self.inflight_saves[request_id]
            state.saved_blocks += blocks_saved
            state.layers_completed[layer_name] = True
    
    def mark_load_completed(self, request_id: str):
        if request_id in self.inflight_loads:
            self.inflight_loads[request_id].status = "completed"
    
    def mark_save_completed(self, request_id: str):
        if request_id in self.inflight_saves:
            self.inflight_saves[request_id].status = "completed"
    
    def mark_load_failed(self, request_id: str, error: str):
        if request_id in self.inflight_loads:
            state = self.inflight_loads[request_id]
            state.status = "failed"
            state.error = error
    
    def mark_save_failed(self, request_id: str, error: str):
        if request_id in self.inflight_saves:
            state = self.inflight_saves[request_id]
            state.status = "failed"
            state.error = error
    
    def cleanup_request(self, request_id: str):
        self.inflight_loads.pop(request_id, None)
        self.inflight_saves.pop(request_id, None)
        self.load_plans.pop(request_id, None)
        self.save_plans.pop(request_id, None)
    
    def get_load_state(self, request_id: str) -> Optional[InflightLoadState]:
        return self.inflight_loads.get(request_id)
    
    def get_save_state(self, request_id: str) -> Optional[InflightSaveState]:
        return self.inflight_saves.get(request_id)
