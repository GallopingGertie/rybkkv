import random
import numpy as np
from kvpilot.workloads.distributions import create_distribution
from kvpilot.workloads.traces import Trace, TraceEntry


class WorkloadGenerator:
    def __init__(self, config: dict):
        self.config = config
        self.num_requests = config.get("num_requests", 200000)
        self.num_unique_keys = config.get("num_unique_keys", 20000)
        self.zipf_alpha = config.get("zipf_alpha", 1.2)
        self.value_size_bytes = config.get("value_size_bytes", 262144)
        self.tokens_mean = config.get("tokens_mean", 1024)
        self.tokens_std = config.get("tokens_std", 256)
        self.model_size_tag = config.get("model_size_tag", "32b")
        self.tenant = config.get("tenant", "default")
        self.model_id = config.get("model_id", "model1")
        self.version = config.get("version", "v1")

    def generate_zipf(self) -> Trace:
        dist = create_distribution("zipf", self.num_unique_keys, zipf_alpha=self.zipf_alpha)
        trace = Trace()

        for _ in range(self.num_requests):
            key_idx = dist.sample(1)[0]
            tokens = max(1, int(np.random.normal(self.tokens_mean, self.tokens_std)))

            entry = TraceEntry(
                tenant=self.tenant,
                model_id=self.model_id,
                version=self.version,
                prefix_hash=f"prefix_{key_idx}",
                chunk_id=0,
                tokens=tokens,
                value_size=self.value_size_bytes,
                model_size_tag=self.model_size_tag,
            )
            trace.add(entry)

        return trace

    def generate_uniform(self) -> Trace:
        trace = Trace()

        for _ in range(self.num_requests):
            key_idx = random.randint(0, self.num_unique_keys - 1)
            tokens = max(1, int(np.random.normal(self.tokens_mean, self.tokens_std)))

            entry = TraceEntry(
                tenant=self.tenant,
                model_id=self.model_id,
                version=self.version,
                prefix_hash=f"prefix_{key_idx}",
                chunk_id=0,
                tokens=tokens,
                value_size=self.value_size_bytes,
                model_size_tag=self.model_size_tag,
            )
            trace.add(entry)

        return trace

    def generate_prefill_keys(self, fraction: float) -> list:
        num_prefill = int(self.num_unique_keys * fraction)
        dist = create_distribution("zipf", self.num_unique_keys, zipf_alpha=self.zipf_alpha)

        key_counts = {}
        for _ in range(self.num_requests * 10):
            key_idx = dist.sample(1)[0]
            key_counts[key_idx] = key_counts.get(key_idx, 0) + 1

        sorted_keys = sorted(key_counts.items(), key=lambda x: x[1], reverse=True)
        hot_keys = [k for k, _ in sorted_keys[:num_prefill]]

        return hot_keys
