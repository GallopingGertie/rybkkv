import logging
from typing import Optional
from kvpilot.sdk.errors import (
    RemoteBlockMissError,
    RemotePartialHitError,
    RemoteValidationError,
    RemoteLoadTimeoutError,
    RemoteSaveTimeoutError,
)

logger = logging.getLogger(__name__)


def should_fallback_on_error(exc: Exception) -> bool:
    
    fallback_exceptions = (
        RemoteBlockMissError,
        RemotePartialHitError,
        RemoteValidationError,
        RemoteLoadTimeoutError,
        RemoteSaveTimeoutError,
        TimeoutError,
        ConnectionError,
    )
    
    return isinstance(exc, fallback_exceptions)


def should_use_partial_hit(hit_report: dict, policy: str = "fail_open_all") -> bool:
    
    if policy == "fail_open_all":
        return False
    elif policy == "fail_open_partial":
        hit_ratio = hit_report.get("hit_ratio", 0.0)
        return hit_ratio > 0.0 and hit_ratio < 1.0
    elif policy == "fail_closed":
        return False
    else:
        return False


def record_fallback(
    reason: str,
    request_id: str,
    layer_name: Optional[str] = None,
    metrics: Optional[any] = None
):
    
    log_msg = f"Fallback triggered for request {request_id}: {reason}"
    if layer_name:
        log_msg += f" (layer: {layer_name})"
    
    logger.warning(log_msg)
    
    if metrics and hasattr(metrics, 'vllm_connector_fallback_total'):
        labels = {
            "model": "unknown",
            "namespace": "unknown",
            "role": "unknown",
            "mode": "unknown",
            "reason": reason,
        }
        metrics.vllm_connector_fallback_total.labels(**labels).inc()
