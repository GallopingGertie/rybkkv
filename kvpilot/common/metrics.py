from prometheus_client import Counter, Gauge, Histogram, CollectorRegistry
from typing import Optional


class Metrics:
    def __init__(self, registry: Optional[CollectorRegistry] = None):
        self.registry = registry or CollectorRegistry()

        self.get_total = Counter(
            "kvpilot_get_total",
            "Total GET requests",
            ["source"],
            registry=self.registry,
        )

        self.put_total = Counter(
            "kvpilot_put_total",
            "Total PUT requests",
            ["result"],
            registry=self.registry,
        )

        self.delete_total = Counter(
            "kvpilot_delete_total",
            "Total DELETE requests",
            registry=self.registry,
        )

        self.namespace_delete_total = Counter(
            "kvpilot_namespace_delete_total",
            "Total namespace DELETE requests",
            registry=self.registry,
        )

        self.local_cache_items = Gauge(
            "kvpilot_local_cache_items",
            "Current local cache items",
            registry=self.registry,
        )

        self.local_cache_bytes = Gauge(
            "kvpilot_local_cache_bytes",
            "Current local cache bytes",
            registry=self.registry,
        )

        self.remote_live_items = Gauge(
            "kvpilot_remote_live_items",
            "Current remote live items",
            registry=self.registry,
        )

        self.remote_live_bytes = Gauge(
            "kvpilot_remote_live_bytes",
            "Current remote live bytes",
            registry=self.registry,
        )

        self.remote_dead_bytes = Gauge(
            "kvpilot_remote_dead_bytes",
            "Current remote dead bytes",
            registry=self.registry,
        )

        self.remote_expired_total = Counter(
            "kvpilot_remote_expired_total",
            "Total expired entries",
            registry=self.registry,
        )

        self.remote_evictions_total = Counter(
            "kvpilot_remote_evictions_total",
            "Total evictions",
            ["policy"],
            registry=self.registry,
        )

        self.admission_rejections_total = Counter(
            "kvpilot_admission_rejections_total",
            "Total admission rejections",
            ["reason"],
            registry=self.registry,
        )

        self.heat_reports_total = Counter(
            "kvpilot_heat_reports_total",
            "Total heat reports",
            registry=self.registry,
        )

        self.recompute_total = Counter(
            "kvpilot_recompute_total",
            "Total recomputes",
            registry=self.registry,
        )

        self.recompute_cost_ms_total = Counter(
            "kvpilot_recompute_cost_ms_total",
            "Total recompute cost in ms",
            registry=self.registry,
        )

        self.request_latency_ms = Histogram(
            "kvpilot_request_latency_ms",
            "Request latency in ms",
            buckets=[1, 5, 10, 25, 50, 100, 250, 500, 1000, 2500, 5000],
            registry=self.registry,
        )

        self.remote_get_latency_ms = Histogram(
            "kvpilot_remote_get_latency_ms",
            "Remote GET latency in ms",
            buckets=[1, 5, 10, 25, 50, 100, 250, 500, 1000],
            registry=self.registry,
        )

        self.remote_put_latency_ms = Histogram(
            "kvpilot_remote_put_latency_ms",
            "Remote PUT latency in ms",
            buckets=[1, 5, 10, 25, 50, 100, 250, 500, 1000],
            registry=self.registry,
        )

        self.write_amplification_ratio = Gauge(
            "kvpilot_write_amplification_ratio",
            "Write amplification ratio",
            registry=self.registry,
        )

        self.clock_requeue_total = Counter(
            "kvpilot_clock_requeue_total",
            "Total CLOCK requeues",
            registry=self.registry,
        )

        self.clock_second_chance_total = Counter(
            "kvpilot_clock_second_chance_total",
            "Total CLOCK second chances",
            registry=self.registry,
        )

        self.vllm_connector_load_requests_total = Counter(
            "kvpilot_vllm_connector_load_requests_total",
            "Total vLLM connector load requests",
            ["model", "namespace", "role", "mode"],
            registry=self.registry,
        )

        self.vllm_connector_save_requests_total = Counter(
            "kvpilot_vllm_connector_save_requests_total",
            "Total vLLM connector save requests",
            ["model", "namespace", "role", "mode"],
            registry=self.registry,
        )

        self.vllm_connector_load_blocks_total = Counter(
            "kvpilot_vllm_connector_load_blocks_total",
            "Total blocks loaded by vLLM connector",
            ["model", "namespace", "role", "mode"],
            registry=self.registry,
        )

        self.vllm_connector_save_blocks_total = Counter(
            "kvpilot_vllm_connector_save_blocks_total",
            "Total blocks saved by vLLM connector",
            ["model", "namespace", "role", "mode"],
            registry=self.registry,
        )

        self.vllm_connector_partial_hit_total = Counter(
            "kvpilot_vllm_connector_partial_hit_total",
            "Total partial hits in vLLM connector",
            ["model", "namespace", "role", "mode"],
            registry=self.registry,
        )

        self.vllm_connector_fallback_total = Counter(
            "kvpilot_vllm_connector_fallback_total",
            "Total fallbacks in vLLM connector",
            ["model", "namespace", "role", "mode", "reason"],
            registry=self.registry,
        )

        self.vllm_connector_load_latency_seconds = Histogram(
            "kvpilot_vllm_connector_load_latency_seconds",
            "vLLM connector load latency in seconds",
            ["model", "namespace", "role", "mode"],
            buckets=[0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0],
            registry=self.registry,
        )

        self.vllm_connector_save_latency_seconds = Histogram(
            "kvpilot_vllm_connector_save_latency_seconds",
            "vLLM connector save latency in seconds",
            ["model", "namespace", "role", "mode"],
            buckets=[0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0],
            registry=self.registry,
        )

        self.vllm_connector_inflight_loads = Gauge(
            "kvpilot_vllm_connector_inflight_loads",
            "Current inflight load operations",
            ["model", "namespace", "role", "mode"],
            registry=self.registry,
        )

        self.vllm_connector_inflight_saves = Gauge(
            "kvpilot_vllm_connector_inflight_saves",
            "Current inflight save operations",
            ["model", "namespace", "role", "mode"],
            registry=self.registry,
        )

        self.vllm_ttft_seconds = Histogram(
            "kvpilot_vllm_ttft_seconds",
            "vLLM Time To First Token in seconds",
            ["model", "namespace", "role", "mode"],
            buckets=[0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0],
            registry=self.registry,
        )

        self.vllm_tpot_seconds = Histogram(
            "kvpilot_vllm_tpot_seconds",
            "vLLM Time Per Output Token in seconds",
            ["model", "namespace", "role", "mode"],
            buckets=[0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5],
            registry=self.registry,
        )

        self.vllm_block_hit_ratio = Gauge(
            "kvpilot_vllm_block_hit_ratio",
            "vLLM block hit ratio",
            ["model", "namespace", "role", "mode"],
            registry=self.registry,
        )

        self.vllm_token_hit_ratio = Gauge(
            "kvpilot_vllm_token_hit_ratio",
            "vLLM token hit ratio",
            ["model", "namespace", "role", "mode"],
            registry=self.registry,
        )

        self.vllm_remote_bytes_read_total = Counter(
            "kvpilot_vllm_remote_bytes_read_total",
            "Total bytes read from remote KVCache",
            ["model", "namespace", "role", "mode"],
            registry=self.registry,
        )

        self.vllm_remote_bytes_written_total = Counter(
            "kvpilot_vllm_remote_bytes_written_total",
            "Total bytes written to remote KVCache",
            ["model", "namespace", "role", "mode"],
            registry=self.registry,
        )

