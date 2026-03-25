from typing import Dict, List, Any, Optional


def build_scheduler_metadata(
    request_id: str,
    request_key: str,
    namespace: str,
    model_fingerprint: str,
    num_external_tokens: int,
    per_layer_block_ids: Dict[str, List[int]],
    role: str,
) -> Dict[str, Any]:
    
    return {
        "request_id": request_id,
        "request_key": request_key,
        "namespace": namespace,
        "model_fingerprint": model_fingerprint,
        "num_external_tokens": num_external_tokens,
        "per_layer_block_ids": per_layer_block_ids,
        "role": role,
        "connector_type": "rybkkv",
    }


def build_worker_metadata(
    request_id: str,
    request_key: str,
    namespace: str,
    model_fingerprint: str,
    layer_name: str,
    block_ids: List[int],
    role: str,
) -> Dict[str, Any]:
    
    return {
        "request_id": request_id,
        "request_key": request_key,
        "namespace": namespace,
        "model_fingerprint": model_fingerprint,
        "layer_name": layer_name,
        "block_ids": block_ids,
        "role": role,
        "connector_type": "rybkkv",
    }


def parse_forward_context(forward_metadata: Dict[str, Any]) -> Dict[str, Any]:
    
    return {
        "request_id": forward_metadata.get("request_id", ""),
        "request_key": forward_metadata.get("request_key", ""),
        "namespace": forward_metadata.get("namespace", ""),
        "model_fingerprint": forward_metadata.get("model_fingerprint", ""),
        "layer_name": forward_metadata.get("layer_name", ""),
        "block_ids": forward_metadata.get("block_ids", []),
        "role": forward_metadata.get("role", "kv_both"),
    }


def build_transfer_report(
    request_id: str,
    blocks_loaded: int = 0,
    blocks_saved: int = 0,
    bytes_loaded: int = 0,
    bytes_saved: int = 0,
    load_latency_ms: float = 0,
    save_latency_ms: float = 0,
    fallback_triggered: bool = False,
    fallback_reason: Optional[str] = None,
) -> Dict[str, Any]:
    
    return {
        "request_id": request_id,
        "blocks_loaded": blocks_loaded,
        "blocks_saved": blocks_saved,
        "bytes_loaded": bytes_loaded,
        "bytes_saved": bytes_saved,
        "load_latency_ms": load_latency_ms,
        "save_latency_ms": save_latency_ms,
        "fallback_triggered": fallback_triggered,
        "fallback_reason": fallback_reason,
    }
