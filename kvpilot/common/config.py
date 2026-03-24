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
