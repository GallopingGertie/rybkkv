import asyncio
from kvpilot.common.utils import deterministic_bytes
from kvpilot.common.hashing import hash_key


class MockInferenceBackend:
    def __init__(self):
        self.model_params = {
            "7b": {"base_ms": 8, "alpha": 0.015},
            "13b": {"base_ms": 12, "alpha": 0.025},
            "32b": {"base_ms": 25, "alpha": 0.05},
            "70b": {"base_ms": 45, "alpha": 0.09},
        }
        self.beta = 0.4

    async def compute(
        self, model_size_tag: str, tokens: int, kv_bytes: int, chunk_count: int = 1
    ) -> dict:
        params = self.model_params.get(model_size_tag, self.model_params["32b"])
        compute_ms = params["base_ms"] + params["alpha"] * tokens + self.beta * chunk_count

        await asyncio.sleep(compute_ms / 1000.0)

        seed = f"{model_size_tag}:{tokens}:{kv_bytes}"
        blob = deterministic_bytes(seed, kv_bytes)

        return {
            "blob": blob,
            "compute_ms": int(compute_ms),
            "model_size_tag": model_size_tag,
            "tokens": tokens,
        }
