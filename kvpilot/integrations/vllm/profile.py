import hashlib
from typing import Any, Dict, Optional
from kvpilot.common.models import ModelProfile


class RybkModelProfileResolver:
    
    @staticmethod
    def resolve_model_profile(vllm_config: Dict[str, Any]) -> ModelProfile:
        model_name = vllm_config.get("model", "unknown")
        model_revision = vllm_config.get("revision", "main")
        kv_dtype = vllm_config.get("dtype", "float16")
        block_size = vllm_config.get("block_size", 16)
        num_layers = vllm_config.get("num_hidden_layers", 32)
        num_kv_heads = vllm_config.get("num_key_value_heads", 32)
        head_size = vllm_config.get("head_dim", 128)
        attention_backend = vllm_config.get("attention_backend", "flash_attn")
        rope_scaling = vllm_config.get("rope_scaling", None)
        tensor_parallel_size = vllm_config.get("tensor_parallel_size", 1)
        pipeline_parallel_size = vllm_config.get("pipeline_parallel_size", 1)
        kv_layout_version = vllm_config.get("kv_layout_version", "v1")
        
        return ModelProfile(
            model_name=model_name,
            model_revision=model_revision,
            kv_dtype=kv_dtype,
            block_size_tokens=block_size,
            num_layers=num_layers,
            num_kv_heads=num_kv_heads,
            head_size=head_size,
            attention_backend=attention_backend,
            rope_scaling=rope_scaling,
            tensor_parallel_size=tensor_parallel_size,
            pipeline_parallel_size=pipeline_parallel_size,
            kv_layout_version=kv_layout_version,
        )
    
    @staticmethod
    def compute_model_fingerprint(profile: ModelProfile) -> str:
        fingerprint_str = (
            f"{profile.model_name}:{profile.model_revision}:{profile.kv_dtype}:"
            f"{profile.block_size_tokens}:{profile.num_layers}:{profile.num_kv_heads}:"
            f"{profile.head_size}:{profile.tensor_parallel_size}:{profile.pipeline_parallel_size}"
        )
        return hashlib.sha256(fingerprint_str.encode()).hexdigest()[:16]
    
    @staticmethod
    def build_namespace(profile: ModelProfile, tenant: str = "default", stage: str = "exp") -> str:
        template = "{tenant}:{model_name}:{model_revision}:{kv_dtype}:bs{block_size}:tp{tp}:pp{pp}"
        
        namespace = template.format(
            tenant=tenant,
            model_name=profile.model_name.replace("/", "_"),
            model_revision=profile.model_revision,
            kv_dtype=profile.kv_dtype,
            block_size=profile.block_size_tokens,
            tp=profile.tensor_parallel_size,
            pp=profile.pipeline_parallel_size,
        )
        
        if stage:
            namespace = f"{stage}:{namespace}"
        
        return namespace
