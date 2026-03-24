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
