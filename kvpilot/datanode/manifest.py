import orjson
from pathlib import Path
from typing import Dict, Any


class Manifest:
    def __init__(self, manifest_path: str):
        self.manifest_path = Path(manifest_path)
        self.manifest_path.parent.mkdir(parents=True, exist_ok=True)
        self.data: Dict[str, Any] = {"version": 1, "segments": [], "metadata": {}}
        self._load()

    def _load(self):
        if self.manifest_path.exists():
            with open(self.manifest_path, "rb") as f:
                self.data = orjson.loads(f.read())

    def save(self):
        with open(self.manifest_path, "wb") as f:
            f.write(orjson.dumps(self.data))

    def set_metadata(self, key: str, value: Any):
        self.data["metadata"][key] = value

    def get_metadata(self, key: str, default=None):
        return self.data["metadata"].get(key, default)

    def add_segment(self, segment_id: int):
        if segment_id not in self.data["segments"]:
            self.data["segments"].append(segment_id)

    def get_segments(self) -> list:
        return self.data["segments"]
