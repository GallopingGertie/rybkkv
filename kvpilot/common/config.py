import yaml
from pathlib import Path
from typing import Any, Dict, Optional
from pydantic import BaseModel


class ClusterConfig(BaseModel):
    controller: Dict[str, Any]
    datanodes: list[Dict[str, Any]]
    ring: Dict[str, Any]
    sdk: Dict[str, Any]
    store: Dict[str, Any]
    policy: Dict[str, Any]
    namespaces: Dict[str, Any]


def load_config(config_path: str) -> ClusterConfig:
    with open(config_path, "r") as f:
        data = yaml.safe_load(f)
    return ClusterConfig(**data)


def load_yaml(path: str) -> Dict[str, Any]:
    with open(path, "r") as f:
        return yaml.safe_load(f)


def save_yaml(data: Dict[str, Any], path: str):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        yaml.safe_dump(data, f, default_flow_style=False)


class VLLMConnectorConfig(BaseModel):
    enable_async_save: bool = True
    enable_async_load: bool = True
    request_timeout_ms: int = 5000
    batch_get_max_blocks: int = 1000
    batch_put_max_blocks: int = 1000
    namespace_template: str = "{tenant}:{model_name}:{model_revision}:{kv_dtype}:bs{block_size}:tp{tp}:pp{pp}"
    fail_open: bool = True
    partial_hit_policy: str = "fail_open_all"
    max_inflight_loads: int = 10
    max_inflight_saves: int = 10
    io_workers: int = 4


class ModelProfileConfig(BaseModel):
    model_name: str
    model_revision: str = "main"
    kv_dtype: str = "float16"
    block_size_tokens: int = 16
    num_layers: int = 32
    num_kv_heads: int = 32
    head_size: int = 128
    attention_backend: str = "flash_attn"
    rope_scaling: Optional[Dict[str, Any]] = None
    tensor_parallel_size: int = 1
    pipeline_parallel_size: int = 1
    kv_layout_version: str = "v1"


def load_vllm_connector_config(config_path: str) -> VLLMConnectorConfig:
    data = load_yaml(config_path)
    return VLLMConnectorConfig(**data.get("vllm_connector", {}))


def load_model_profile_config(config_path: str) -> ModelProfileConfig:
    data = load_yaml(config_path)
    return ModelProfileConfig(**data.get("model_profile", {}))

