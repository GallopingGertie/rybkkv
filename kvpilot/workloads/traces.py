from typing import List, Dict, Any
import random


class TraceEntry:
    def __init__(
        self,
        tenant: str,
        model_id: str,
        version: str,
        prefix_hash: str,
        chunk_id: int,
        tokens: int,
        value_size: int,
        model_size_tag: str,
    ):
        self.tenant = tenant
        self.model_id = model_id
        self.version = version
        self.prefix_hash = prefix_hash
        self.chunk_id = chunk_id
        self.tokens = tokens
        self.value_size = value_size
        self.model_size_tag = model_size_tag

    def to_dict(self) -> Dict[str, Any]:
        return {
            "tenant": self.tenant,
            "model_id": self.model_id,
            "version": self.version,
            "prefix_hash": self.prefix_hash,
            "chunk_id": self.chunk_id,
            "tokens": self.tokens,
            "value_size": self.value_size,
            "model_size_tag": self.model_size_tag,
        }


class Trace:
    def __init__(self):
        self.entries: List[TraceEntry] = []

    def add(self, entry: TraceEntry):
        self.entries.append(entry)

    def __len__(self):
        return len(self.entries)

    def __getitem__(self, idx):
        return self.entries[idx]
