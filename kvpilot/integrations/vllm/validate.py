import sys
import logging
from kvpilot.integrations.vllm.profile import RybkModelProfileResolver
from kvpilot.integrations.vllm.factory import RybkKVConnectorFactory

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def main():
    
    logger.info("=== RybkKV vLLM Integration Validation ===")
    
    try:
        from kvpilot.integrations.vllm.connector import RybkKVConnector
        logger.info("✓ Can import RybkKVConnector")
    except ImportError as e:
        logger.error(f"✗ Failed to import RybkKVConnector: {str(e)}")
        return 1
    
    try:
        mock_vllm_config = {
            "model": "test-model",
            "revision": "main",
            "dtype": "float16",
            "block_size": 16,
            "num_hidden_layers": 32,
            "num_key_value_heads": 32,
            "head_dim": 128,
        }
        
        profile = RybkModelProfileResolver.resolve_model_profile(mock_vllm_config)
        fingerprint = RybkModelProfileResolver.compute_model_fingerprint(profile)
        namespace = RybkModelProfileResolver.build_namespace(profile, "test", "dev")
        
        logger.info(f"✓ Model profile resolved: {profile.model_name}")
        logger.info(f"  Fingerprint: {fingerprint}")
        logger.info(f"  Namespace: {namespace}")
        
    except Exception as e:
        logger.error(f"✗ Failed to resolve model profile: {str(e)}")
        return 1
    
    try:
        connector = RybkKVConnectorFactory.create_connector(
            vllm_config=mock_vllm_config,
            controller_url="http://localhost:8000",
            role="kv_both",
            mode="prefix_reuse",
        )
        logger.info("✓ Connector created successfully")
        logger.info(f"  Namespace: {connector.namespace}")
        logger.info(f"  Role: {connector.role}")
        logger.info(f"  Mode: {connector.mode}")
        
    except Exception as e:
        logger.error(f"✗ Failed to create connector: {str(e)}")
        return 1
    
    logger.info("\n=== Validation Summary ===")
    logger.info("✓ All checks passed")
    logger.info("vLLM integration is ready to use")
    
    return 0


if __name__ == "__main__":
    sys.exit(main())
