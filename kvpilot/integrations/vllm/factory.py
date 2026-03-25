from typing import Any, Dict, Optional
from kvpilot.integrations.vllm.connector import RybkKVConnector


class RybkKVConnectorFactory:
    
    @staticmethod
    def create_connector(
        vllm_config: Any,
        kv_transfer_config: Any,
    ) -> RybkKVConnector:
        connector = RybkKVConnector(
            vllm_config=vllm_config,
            kv_transfer_config=kv_transfer_config,
        )
        
        return connector
    
    @staticmethod
    def register_connector():
        try:
            from vllm.worker.kv_connector import KVConnectorFactory
            
            KVConnectorFactory.register_connector(
                "RybkKVConnector",
                RybkKVConnector
            )
            
            return True
        except ImportError:
            return False
