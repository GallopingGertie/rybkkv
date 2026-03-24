import asyncio
from typing import Dict, Any
from kvpilot.sdk.client import KVCacheClient
from kvpilot.common.models import ComputeBackedGetRequest
from kvpilot.workloads.generators import WorkloadGenerator
from kvpilot.benchmark.metrics_sink import MetricsSink, RequestResult
from kvpilot.common.time import now_ms


async def run_scenario_no_cache(config: Dict[str, Any]) -> MetricsSink:
    from kvpilot.compute.mock_backend import MockInferenceBackend

    workload = WorkloadGenerator(config.get("workload", {}))
    trace = workload.generate_zipf()

    backend = MockInferenceBackend()
    sink = MetricsSink()
    sink.start_time_ms = now_ms()

    concurrency = config.get("workload", {}).get("concurrency", 128)
    semaphore = asyncio.Semaphore(concurrency)

    async def process_request(entry):
        async with semaphore:
            start = now_ms()
            try:
                await backend.compute(
                    model_size_tag=entry.model_size_tag,
                    tokens=entry.tokens,
                    kv_bytes=entry.value_size,
                )
                latency = now_ms() - start
                result = RequestResult(
                    latency_ms=latency,
                    source="recompute",
                    found=True,
                    timestamp_ms=now_ms(),
                )
                sink.record(result)
            except Exception:
                sink.record_error()

    tasks = [process_request(entry) for entry in trace.entries]
    await asyncio.gather(*tasks)

    sink.end_time_ms = now_ms()
    return sink


async def run_scenario_remote_only(config: Dict[str, Any]) -> MetricsSink:
    controller_url = f"http://{config['controller']['host']}:{config['controller']['port']}"

    client = KVCacheClient(
        controller_url=controller_url,
        l1_capacity_bytes=0,
    )

    workload = WorkloadGenerator(config.get("workload", {}))
    trace = workload.generate_zipf()

    sink = MetricsSink()
    sink.start_time_ms = now_ms()

    concurrency = config.get("workload", {}).get("concurrency", 128)
    semaphore = asyncio.Semaphore(concurrency)

    async def process_request(entry):
        async with semaphore:
            try:
                req = ComputeBackedGetRequest(
                    tenant=entry.tenant,
                    model_id=entry.model_id,
                    version=entry.version,
                    tokenizer_id="default",
                    prefix_hash=entry.prefix_hash,
                    chunk_id=entry.chunk_id,
                    value_size_bytes=entry.value_size,
                    model_size_tag=entry.model_size_tag,
                    tokens=entry.tokens,
                )
                resp = await client.get_or_compute(req)

                result = RequestResult(
                    latency_ms=resp.latency_ms,
                    source=resp.source.value if resp.source else "unknown",
                    found=resp.found,
                    timestamp_ms=now_ms(),
                )
                sink.record(result)
            except Exception:
                sink.record_error()

    tasks = [process_request(entry) for entry in trace.entries]
    await asyncio.gather(*tasks)

    sink.end_time_ms = now_ms()
    return sink


async def run_scenario_local_and_remote(config: Dict[str, Any]) -> MetricsSink:
    controller_url = f"http://{config['controller']['host']}:{config['controller']['port']}"

    sdk_config = config.get("sdk", {})
    client = KVCacheClient(
        controller_url=controller_url,
        l1_capacity_bytes=sdk_config.get("l1_capacity_bytes", 1073741824),
        l1_ttl_ms=sdk_config.get("l1_ttl_ms", 1800000),
        l1_shards=sdk_config.get("l1_shards", 64),
        l1_admit_on_remote_hit=sdk_config.get("l1_admit_on_remote_hit", True),
        l1_admit_on_compute=sdk_config.get("l1_admit_on_compute", True),
    )

    workload = WorkloadGenerator(config.get("workload", {}))
    trace = workload.generate_zipf()

    sink = MetricsSink()
    sink.start_time_ms = now_ms()

    concurrency = config.get("workload", {}).get("concurrency", 128)
    semaphore = asyncio.Semaphore(concurrency)

    async def process_request(entry):
        async with semaphore:
            try:
                req = ComputeBackedGetRequest(
                    tenant=entry.tenant,
                    model_id=entry.model_id,
                    version=entry.version,
                    tokenizer_id="default",
                    prefix_hash=entry.prefix_hash,
                    chunk_id=entry.chunk_id,
                    value_size_bytes=entry.value_size,
                    model_size_tag=entry.model_size_tag,
                    tokens=entry.tokens,
                )
                resp = await client.get_or_compute(req)

                result = RequestResult(
                    latency_ms=resp.latency_ms,
                    source=resp.source.value if resp.source else "unknown",
                    found=resp.found,
                    timestamp_ms=now_ms(),
                )
                sink.record(result)
            except Exception:
                sink.record_error()

    tasks = [process_request(entry) for entry in trace.entries]
    await asyncio.gather(*tasks)

    sink.end_time_ms = now_ms()
    return sink
