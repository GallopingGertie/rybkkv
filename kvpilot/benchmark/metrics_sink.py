import asyncio
from typing import List, Dict, Any
from dataclasses import dataclass, field
from kvpilot.common.time import now_ms


@dataclass
class RequestResult:
    latency_ms: float
    source: str
    found: bool
    timestamp_ms: int


@dataclass
class MetricsSink:
    results: List[RequestResult] = field(default_factory=list)
    local_hits: int = 0
    remote_hits: int = 0
    misses: int = 0
    recomputes: int = 0
    errors: int = 0
    total_latency_ms: float = 0
    start_time_ms: int = 0
    end_time_ms: int = 0

    def record(self, result: RequestResult):
        self.results.append(result)
        self.total_latency_ms += result.latency_ms

        if result.source == "local_hit":
            self.local_hits += 1
        elif result.source == "remote_hit":
            self.remote_hits += 1
        elif result.source == "recompute":
            self.recomputes += 1
        elif not result.found:
            self.misses += 1

    def record_error(self):
        self.errors += 1

    def summary(self) -> Dict[str, Any]:
        total = len(self.results)
        if total == 0:
            return {}

        latencies = sorted([r.latency_ms for r in self.results])
        p50 = latencies[int(total * 0.5)]
        p95 = latencies[int(total * 0.95)] if total > 20 else latencies[-1]
        p99 = latencies[int(total * 0.99)] if total > 100 else latencies[-1]

        duration_sec = (self.end_time_ms - self.start_time_ms) / 1000.0
        throughput = total / duration_sec if duration_sec > 0 else 0

        return {
            "total_requests": total,
            "local_hits": self.local_hits,
            "remote_hits": self.remote_hits,
            "recomputes": self.recomputes,
            "misses": self.misses,
            "errors": self.errors,
            "local_hit_rate": self.local_hits / total if total > 0 else 0,
            "remote_hit_rate": self.remote_hits / total if total > 0 else 0,
            "overall_hit_rate": (self.local_hits + self.remote_hits) / total
            if total > 0
            else 0,
            "recompute_rate": self.recomputes / total if total > 0 else 0,
            "avg_latency_ms": self.total_latency_ms / total if total > 0 else 0,
            "p50_latency_ms": p50,
            "p95_latency_ms": p95,
            "p99_latency_ms": p99,
            "duration_sec": duration_sec,
            "throughput_rps": throughput,
        }

    def to_csv_rows(self) -> List[Dict[str, Any]]:
        return [
            {
                "timestamp_ms": r.timestamp_ms,
                "latency_ms": r.latency_ms,
                "source": r.source,
                "found": r.found,
            }
            for r in self.results
        ]
