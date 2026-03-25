import logging
from typing import Dict

logger = logging.getLogger(__name__)

SUPPORTED_VLLM_VERSION = "0.18.0"
SUPPORTED_VLLM_TAG = "v0.18.0"
SUPPORTED_VLLM_COMMIT = "bcf2be9"


class VLLMVersionError(Exception):
    pass


def get_vllm_runtime_info() -> Dict[str, str]:
    try:
        import vllm
        vllm_version = getattr(vllm, "__version__", "unknown")
        
        try:
            import importlib.metadata
            vllm_metadata = importlib.metadata.metadata("vllm")
            vllm_version = vllm_metadata.get("Version", vllm_version)
        except Exception:
            pass
        
        return {
            "version": vllm_version,
            "expected_version": SUPPORTED_VLLM_VERSION,
            "expected_tag": SUPPORTED_VLLM_TAG,
            "expected_commit": SUPPORTED_VLLM_COMMIT,
        }
    except ImportError:
        return {
            "version": "not_installed",
            "expected_version": SUPPORTED_VLLM_VERSION,
            "expected_tag": SUPPORTED_VLLM_TAG,
            "expected_commit": SUPPORTED_VLLM_COMMIT,
        }


def assert_supported_vllm_version(strict: bool = True) -> None:
    info = get_vllm_runtime_info()
    
    if info["version"] == "not_installed":
        raise VLLMVersionError(
            "vLLM is not installed. Please install with: pip install vllm==0.18.0"
        )
    
    if info["version"] != SUPPORTED_VLLM_VERSION:
        error_msg = (
            f"Unsupported vLLM version: {info['version']}\n"
            f"Expected version: {SUPPORTED_VLLM_VERSION}\n"
            f"Expected tag: {SUPPORTED_VLLM_TAG}\n"
            f"Expected commit: {SUPPORTED_VLLM_COMMIT}\n\n"
            f"RybkKV connector is only tested and validated with vLLM {SUPPORTED_VLLM_VERSION}.\n"
            f"The KVConnectorBase_V1 interface is experimental and subject to change.\n\n"
            f"Solution:\n"
            f"  pip uninstall vllm\n"
            f"  pip install vllm=={SUPPORTED_VLLM_VERSION}\n"
        )
        
        if strict:
            raise VLLMVersionError(error_msg)
        else:
            logger.warning(error_msg)
            logger.warning("Continuing with unsupported version at your own risk...")


def check_kv_connector_interface() -> bool:
    try:
        from vllm.worker.kv_connector import KVConnectorBase_V1
        
        required_methods = [
            "get_required_kvcache_layout",
            "requires_piecewise_for_cudagraph",
            "build_kv_connector_stats",
            "build_prom_metrics",
            "prefer_cross_layer_blocks",
            "register_kv_caches",
            "register_cross_layers_kv_cache",
            "set_host_xfer_buffer_ops",
            "get_handshake_metadata",
            "set_xfer_handshake_metadata",
            "get_num_new_matched_tokens",
            "update_state_after_alloc",
            "build_connector_meta",
            "build_connector_worker_meta",
            "update_connector_output",
            "handle_preemptions",
            "start_load_kv",
            "wait_for_layer_load",
            "save_kv_layer",
            "wait_for_save",
            "request_finished",
            "get_finished",
            "get_block_ids_with_load_errors",
            "take_events",
            "get_kv_connector_stats",
            "shutdown",
        ]
        
        missing_methods = []
        for method_name in required_methods:
            if not hasattr(KVConnectorBase_V1, method_name):
                missing_methods.append(method_name)
        
        if missing_methods:
            logger.error(f"KVConnectorBase_V1 is missing methods: {missing_methods}")
            return False
        
        logger.info("KVConnectorBase_V1 interface check passed")
        return True
        
    except ImportError as e:
        logger.error(f"Cannot import KVConnectorBase_V1: {e}")
        return False
