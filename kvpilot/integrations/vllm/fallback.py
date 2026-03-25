import logging
from typing import Optional, Dict, Any
from kvpilot.sdk.errors import (
    RemoteBlockMissError,
    RemotePartialHitError,
    RemoteValidationError,
    RemoteLoadTimeoutError,
    RemoteSaveTimeoutError,
)
from kvpilot.integrations.vllm.block_codec import UnsupportedKVLayoutError

logger = logging.getLogger(__name__)


class FallbackPolicy:
    FAIL_OPEN_ALL = "fail_open_all"
    FAIL_OPEN_PARTIAL = "fail_open_partial"
    FAIL_CLOSED = "fail_closed"


def should_fallback_on_error(exc: Exception, policy: str = FallbackPolicy.FAIL_OPEN_ALL) -> bool:
    fallback_exceptions = (
        RemoteBlockMissError,
        RemotePartialHitError,
        RemoteValidationError,
        RemoteLoadTimeoutError,
        RemoteSaveTimeoutError,
        UnsupportedKVLayoutError,
        TimeoutError,
        ConnectionError,
    )
    
    if policy == FallbackPolicy.FAIL_CLOSED:
        return False
    
    return isinstance(exc, fallback_exceptions)


def should_use_partial_hit(
    hit_report: Dict[str, Any],
    policy: str = FallbackPolicy.FAIL_OPEN_ALL
) -> bool:
    if policy == FallbackPolicy.FAIL_OPEN_ALL:
        return False
    
    elif policy == FallbackPolicy.FAIL_OPEN_PARTIAL:
        total_blocks = hit_report.get("total_blocks", 0)
        hit_blocks = hit_report.get("hit_blocks", 0)
        
        if total_blocks == 0:
            return False
        
        hit_ratio = hit_blocks / total_blocks
        
        return hit_ratio > 0.0 and hit_ratio < 1.0
    
    elif policy == FallbackPolicy.FAIL_CLOSED:
        return False
    
    else:
        logger.warning(f"Unknown fallback policy: {policy}, using fail_open_all")
        return False


def record_fallback(
    reason: str,
    request_id: str,
    layer_name: Optional[str] = None,
    metrics: Optional[Any] = None,
    labels: Optional[Dict[str, str]] = None,
):
    log_msg = f"Fallback triggered for request {request_id}: {reason}"
    if layer_name:
        log_msg += f" (layer: {layer_name})"
    
    logger.warning(log_msg)
    
    if metrics and hasattr(metrics, 'vllm_connector_fallback_total'):
        metric_labels = labels or {
            "model": "unknown",
            "namespace": "unknown",
            "role": "unknown",
            "mode": "unknown",
            "reason": reason,
        }
        metrics.vllm_connector_fallback_total.labels(**metric_labels).inc()


def get_fallback_policy_from_config(config: Dict[str, Any]) -> str:
    policy = config.get("fallback_policy", FallbackPolicy.FAIL_OPEN_ALL)
    
    if policy not in [
        FallbackPolicy.FAIL_OPEN_ALL,
        FallbackPolicy.FAIL_OPEN_PARTIAL,
        FallbackPolicy.FAIL_CLOSED
    ]:
        logger.warning(f"Invalid fallback policy: {policy}, using fail_open_all")
        return FallbackPolicy.FAIL_OPEN_ALL
    
    return policy


def should_recompute_on_failure(
    load_failure_policy: str = "recompute"
) -> bool:
    return load_failure_policy == "recompute"
