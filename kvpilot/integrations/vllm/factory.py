from typing import Any, Dict, Optional
from kvpilot.integrations.vllm.connector import RybkKVConnector
from kvpilot.integrations.vllm.profile import RybkModelProfileResolver


class RybkKVConnectorFactory:
    
    @staticmethod
    def create_connector(
        vllm_config: Dict[str, Any],
        controller_url: str,
        role: str = "kv_both",
        mode: str = "prefix_reuse",
        tenant: str = "default",
        stage: str = "exp",
        kv_cache_config: Optional[Dict[str, Any]] = None,
    ) -> RybkKVConnector:
        
        profile = RybkModelProfileResolver.resolve_model_profile(vllm_config)
        model_fingerprint = RybkModelProfileResolver.compute_model_fingerprint(profile)
        namespace = RybkModelProfileResolver.build_namespace(profile, tenant, stage)
        
        connector_config = kv_cache_config or {}
        
        connector = RybkKVConnector(
            controller_url=controller_url,
            namespace=namespace,
            model_fingerprint=model_fingerprint,
            role=role,
            mode=mode,
            tenant=tenant,
            fail_open=connector_config.get("fail_open", True),
            enable_async_save=connector_config.get("enable_async_save", True),
            enable_async_load=connector_config.get("enable_async_load", True),
            timeout_ms=connector_config.get("timeout_ms", 5000),
        )
        
        return connector
    
    @staticmethod
    def register_connector_aliases():
        
        pass
