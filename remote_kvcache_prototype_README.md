# Remote KVCache Prototype for LLM Inference

> Goal: build a **research-grade prototype** that reproduces the core ideas of the uploaded ABase KVCache material, but in a scope small enough to be fully implemented by a coding agent in one repository. This is **not** a production clone of ABase. It is a **minimal, end-to-end, runnable system** for studying: 1) local + remote hierarchical KV cache, 2) admission and eviction policies, 3) request routing and hot-key locality, 4) network/storage bottlenecks, 5) offline prefill + online lookup + miss write-back.

This README is intentionally written as an **implementation contract**. A coding agent should follow this document literally and produce a working project without asking for design questions.

---

## 1. What to build

Build a project named **`kvpilot`**.

It is a prototype for **remote hierarchical KVCache** in LLM inference. The system should simulate the following flow:

1. A request arrives with a `(tenant, model_id, version, prefix_key)`.
2. The client first checks a **local in-memory L1 cache**.
3. On an L1 miss, the client routes directly to a **remote storage shard** using **consistent hashing**.
4. The remote storage layer stores KV blobs on local disk using an **append-only log + metadata index**.
5. Remote storage supports:
   - TTL expiration
   - capacity-based eviction
   - admission policies
   - eviction policies
   - hotness reporting
6. On a remote miss, the client calls a **mock compute backend** to “recompute KV”, then writes the result back through the cache path.
7. Benchmark tools compare:
   - no cache
   - remote cache only
   - local + remote cache
   - FIFO vs FIFO+Ghost
   - FIFO vs CLOCK-FIFO
   - different local/remote capacity ratios
   - different request distributions (Zipf/hot-cold/temporal locality)

The final repo must be runnable on **one laptop** and also scalable to **multiple local processes**.

---

## 2. Scope and philosophy

### 2.1 In-scope

Implement these **must-have** capabilities:

- Two-level cache:
  - **L1**: client-side DRAM cache (in-process)
  - **L2**: remote SSD-like cache (disk-backed shard service)
- Direct client-to-data-node routing (no proxy in the main data path)
- Consistent hashing across shards
- Tenant/model/version namespace isolation
- Offline prefill
- Online lookup
- Miss-triggered recomputation and write-back
- TTL expiration
- Capacity-based eviction
- Admission policy:
  - plain FIFO admission
  - FIFO + Ghost admission
- Eviction policy:
  - FIFO
  - LRU
  - CLOCK-FIFO (required)
- Metrics:
  - hit rate
  - byte hit rate
  - avg/p95/p99 latency
  - read/write throughput
  - write amplification (prototype approximation)
  - local-vs-remote hit breakdown
  - recompute count and recompute “GPU cost” approximation
- Reproducible experiment scripts
- Local dashboard or JSON/CSV outputs for plotting

### 2.2 Optional but nice-to-have

- L1.5 pooled memory cache as a separate process
- replica mode with one primary + one follower
- backup request for tail latency
- gRPC transport
- zero-copy or msgpack payload path
- direct I/O for append log files where supported
- multi-version model cache lifecycle controller

### 2.3 Explicit non-goals for v1

Do **not** implement these in v1 unless the core system is already complete:

- actual RDMA/GDR
- real GPU KV tensors from vLLM/TensorRT-LLM
- exact ABase internals
- large-scale HA control plane
- multi-region deployment
- real CXL support
- production auth/ACL

---

## 3. Fixed technology choices

To maximize the chance that a coding agent succeeds, use the following exact stack.

### 3.1 Language and runtime

- **Python 3.11** for the whole prototype
- use `uv` or `pip` for packaging
- `asyncio` for concurrent clients and servers

### 3.2 Libraries

Required:

- `fastapi`
- `uvicorn`
- `httpx`
- `pydantic`
- `orjson`
- `msgpack`
- `xxhash`
- `sortedcontainers`
- `cachetools`
- `prometheus-client`
- `typer`
- `pyyaml`
- `numpy`
- `pandas`
- `matplotlib`

Preferred:

- `diskcache` for simple durable metadata cache if needed
- `lmdb` for metadata/index if simple enough

Do **not** require Redis, Kafka, Kubernetes, or external databases for v1. The entire system should run from the repository.

### 3.3 Storage engine choice

Use a **custom append-only segment log + in-memory index + on-disk manifest**.

Reason:
- easier for a coding agent than wrapping RocksDB
- supports TTL, capacity management, approximate write amplification accounting, and log-structured behavior
- closer to the “append + delayed reclaim” design idea than a generic key-value DB

---

## 4. Concrete system architecture

### 4.1 Processes

The repo must support starting these processes:

1. **controller**
   - serves cluster metadata
   - knows shard membership
   - exposes config and health
   - can rebalance only on startup or manual command

2. **datanode** (one or more)
   - owns a subset of hash ranges / virtual nodes
   - stores KV blobs on local disk
   - supports GET/PUT/DELETE/STATS/HEAT_REPORT endpoints
   - runs admission and eviction policies

3. **client-sdk**
   - Python package used by benchmarks and demo app
   - contains local L1 cache
   - talks directly to controller for ring info and directly to datanodes for data

4. **mock-inference-backend**
   - a fake compute engine that returns a synthetic KV blob
   - sleep time should simulate compute cost based on token length and model size

5. **benchmark runner**
   - generates workloads
   - runs experiments
   - writes metrics to CSV/JSON

### 4.2 Data path

Normal read path:

```text
Client Request
  -> L1 Local Cache lookup
      hit => return
      miss => route by consistent hash to remote shard
           -> remote GET
               hit => optionally populate L1 and return
               miss => call mock compute backend
                    -> compute KV blob
                    -> remote PUT
                    -> populate L1
                    -> return
```

Normal write path:

```text
PUT from prefill or miss-writeback
  -> client computes shard by consistent hash
  -> direct PUT to datanode
  -> datanode applies admission policy
      admitted => append to segment log and index
      rejected => only update ghost / stats
```

### 4.3 Control path

```text
controller maintains:
- shard list
- virtual nodes
- hash ring
- policy config
- capacity config
- namespace metadata
```

Client refreshes ring every N seconds and also on 307/308 redirect or ring-version mismatch.

---

## 5. Exact repository layout

Create exactly this structure:

```text
kvpilot/
  README.md
  pyproject.toml
  Makefile
  configs/
    cluster.dev.yaml
    workload.default.yaml
    policy.fifo.yaml
    policy.fifo_ghost.yaml
    policy.clock_fifo.yaml
  kvpilot/
    __init__.py
    common/
      config.py
      hashing.py
      models.py
      metrics.py
      time.py
      utils.py
    controller/
      app.py
      ring.py
      state.py
      api.py
    datanode/
      app.py
      api.py
      store.py
      segment_log.py
      index.py
      manifest.py
      eviction.py
      admission.py
      ttl.py
      heat.py
      capacity.py
      namespace.py
      background.py
    sdk/
      client.py
      local_cache.py
      router.py
      protocol.py
      errors.py
    compute/
      mock_backend.py
    workloads/
      generators.py
      traces.py
      distributions.py
    benchmark/
      runner.py
      scenarios.py
      metrics_sink.py
      plots.py
    tools/
      prefill.py
      cluster.py
      generate_trace.py
      inspect_store.py
      namespace.py
  scripts/
    run_local_cluster.sh
    demo_prefill_and_query.sh
    bench_all.sh
  tests/
    test_hash_ring.py
    test_local_cache.py
    test_fifo_ghost.py
    test_clock_fifo.py
    test_ttl.py
    test_segment_log.py
    test_end_to_end.py
```

---

## 6. Exact data model

### 6.1 Namespace

Every object belongs to:

- `tenant: str`
- `model_id: str`
- `version: str`
- `table: str = "default"`

Composite namespace ID:

```text
ns = "{tenant}:{model_id}:{version}:{table}"
```

### 6.2 Cache key

Use a **prefix-based cache key** because this prototype represents reusable KV for a prefix or prefix chunk.

Key fields:

- `tenant`
- `model_id`
- `version`
- `tokenizer_id`
- `prefix_hash`
- `chunk_id`
- `layer_group` (optional, default `all`)

Canonical key string:

```text
{tenant}|{model_id}|{version}|{tokenizer_id}|{prefix_hash}|{chunk_id}|{layer_group}
```

Hash this canonical string with `xxh3_128_hex`.

### 6.3 Value format

The remote value is a binary blob plus metadata.

Metadata fields:

- `key_hash: str`
- `namespace: str`
- `created_at_ms: int`
- `last_access_at_ms: int`
- `ttl_ms: int`
- `logical_bytes: int`
- `blob_checksum: str`
- `admission_policy: str`
- `eviction_policy: str`
- `compute_cost_ms: int`
- `tokens: int`
- `model_size_tag: str`
- `hotness_counter: int`
- `generation: int`

Blob format:

- use raw bytes for storage
- for synthetic benchmark data, generate deterministic bytes based on key hash and requested size
- for human inspection, also allow a msgpack-encoded structured payload in debug mode

### 6.4 Segment record format

Append-only segment record on disk:

```text
[magic 4B][version 1B][flags 1B][header_len 4B][blob_len 8B][header_json_or_msgpack][blob_bytes][crc32 4B]
```

Each record contains enough information to rebuild the index during recovery.

---

## 7. Local L1 cache design

### 7.1 Algorithm

Implement local cache as **sharded LRU with TTL**.

Requirements:

- N shards, default `64`
- each shard protected by its own lock
- total capacity expressed in bytes, not item count
- item stores `value_bytes`, `expire_at_ms`, `last_access_at_ms`
- use recency ordering per shard
- evict until shard capacity is under limit

### 7.2 L1 semantics

- on local hit: return immediately
- on local miss + remote hit: populate L1
- on write-back: populate L1 after successful remote admit
- on remote delete or expiry: L1 may remain stale until TTL expiry; this is acceptable in v1
- client must still send **heat report** to remote on L1 hit every `heat_report_sample_rate`

### 7.3 L1 configuration

Default:

- `l1_capacity_bytes = 1 GiB`
- `l1_ttl_ms = 30 min`
- `l1_shards = 64`
- `l1_admit_on_remote_hit = true`
- `l1_admit_on_compute = true`

---

## 8. Remote datanode storage design

### 8.1 Storage layout

Each datanode stores data under:

```text
./data/{node_id}/
  manifest.json
  segments/
    segment-000001.log
    segment-000002.log
  tombstones/
  snapshots/
  stats/
```

### 8.2 In-memory structures

Maintain:

1. `index: Dict[key_hash, IndexEntry]`
   - current live entry location
2. `namespace_usage: Dict[namespace, NamespaceStats]`
3. `fifo_queue` for FIFO eviction
4. `clock_fifo_state` for CLOCK-FIFO
5. `ghost_set` / `ghost_queue` if FIFO+Ghost is enabled
6. `heat_table: Dict[key_hash, HeatEntry]`
7. `segment_table`

### 8.3 IndexEntry

Fields:

- `segment_id: int`
- `offset: int`
- `record_len: int`
- `logical_bytes: int`
- `stored_bytes: int`
- `created_at_ms: int`
- `last_access_at_ms: int`
- `expire_at_ms: int`
- `namespace: str`
- `hotness_counter: int`
- `clock_ref: int`
- `deleted: bool`

### 8.4 Recovery

On startup:

1. load `manifest.json`
2. scan segment files in order
3. rebuild index from latest live records
4. discard expired records during rebuild
5. reconstruct FIFO queue and CLOCK ring from live entries sorted by insertion order

### 8.5 Segment rotation

- default segment size: `256 MiB`
- append until full, then rotate
- compaction is optional in v1; implement a simple **vacuum** command that rewrites live entries into a new segment when dead bytes ratio exceeds threshold

---

## 9. Admission policies

Implement these exactly.

### 9.1 Plain FIFO admission

Rule:
- every PUT is admitted if namespace/quota allows
- item enters storage and FIFO queue

### 9.2 FIFO + Ghost admission

Ghost cache stores only key hashes and minimal metadata.

Behavior:

- if incoming key is **not** in ghost:
  - do **not** admit to remote storage
  - insert key hash into ghost structure
  - count as `admission_rejected_ghost_first_seen`
- if incoming key **is** in ghost:
  - admit to remote storage
  - remove or refresh ghost entry
  - count as `admission_admitted_ghost_second_seen`

Ghost cache requirements:

- byte capacity expressed as number of keys, default = `10x expected item count admitted during a short window`
- implement as FIFO by default
- optional LRU mode behind config

This policy exists to approximate the document’s idea of reducing write frequency while preserving hit rate.

### 9.3 Configuration knobs

- `admission_policy: fifo | fifo_ghost`
- `ghost_capacity_keys: int`
- `ghost_eviction_policy: fifo | lru`
- `admission_min_bytes: int = 0`
- `admission_max_bytes: int = unlimited`

---

## 10. Eviction policies

Implement these exactly.

### 10.1 FIFO

- maintain insertion order queue
- on capacity pressure, evict from oldest live entry forward
- skip dead/expired entries lazily

### 10.2 LRU

- maintain access-ordered structure
- used mainly for comparison baseline

### 10.3 CLOCK-FIFO (required)

Implement a simplified but explicit version, not a placeholder.

#### 10.3.1 Motivation

The point is to combine FIFO insertion order with a low-cost “second chance” based on observed access frequency / recent use.

#### 10.3.2 Required state

For each live entry maintain:

- `clock_ref` in `{0,1}`
- `hotness_counter: int`
- `queue_position`

Maintain:

- circular array or deque over live keys in insertion order
- `clock_hand` pointer

#### 10.3.3 Access update

On remote GET hit or sampled L1 hit report:

- increment `hotness_counter`
- set `clock_ref = 1`
- update `last_access_at_ms`

#### 10.3.4 Eviction behavior

When capacity exceeded:

1. inspect key at clock hand
2. if key expired or dead: reclaim immediately and advance
3. if `clock_ref == 0`: evict it
4. if `clock_ref == 1`: clear it to `0`, optionally **rewrite/requeue** depending on `clock_writeback_ratio`, then advance

#### 10.3.5 Write-back / requeue ratio

Implement config:

- `clock_writeback_ratio in {0.0, 0.3, 0.5, 0.7, 1.0}`

Behavior:
- when a key with `clock_ref == 1` gets a second chance, generate random number `r`
- if `r <= clock_writeback_ratio`, move key to tail of FIFO order by re-enqueueing it logically
- otherwise only clear `clock_ref` and keep relative place

This is not identical to industrial systems, but it gives a controllable knob matching the document’s discussion about higher write-back ratio improving hit rate at extra write cost.

#### 10.3.6 Metrics

Track:

- `clock_second_chance_count`
- `clock_requeue_count`
- `clock_evict_count`
- `clock_scan_steps_total`

---

## 11. TTL and deletion semantics

### 11.1 TTL

- every entry has `expire_at_ms = created_at_ms + ttl_ms`
- expired entries are invalid on read
- expired entries may be reclaimed lazily or by background sweeper

### 11.2 Delete

- `DELETE /kv/{key}` marks tombstone and removes index entry
- tombstones are appended to log
- background vacuum can reclaim dead data later

### 11.3 Namespace delete

Required endpoint:

- `DELETE /namespace/{ns}`

Behavior:
- mark all keys in that namespace dead
- append namespace tombstone record
- remove namespace entries from live index lazily or immediately using a namespace-to-key map

This is needed for the “multi-version model rollout / rollback / cleanup” scenario.

---

## 12. Consistent hashing and routing

### 12.1 Ring

Use rendezvous hashing or virtual-node consistent hashing. Prefer **virtual-node consistent hashing** because easier to introspect.

Requirements:

- each datanode has `virtual_nodes = 128` by default
- ring key = `xxh3_64(ns + key_hash)`
- controller serves current ring version
- client caches ring locally

### 12.2 Group routing mode

Implement optional routing group semantics:

- `routing_group_size = K`
- for each key, the client computes top-K candidate datanodes on the ring
- primary = first node
- if `group_sticky_locality=true`, a specific client instance prefers a stable subset to improve L1 locality

In v1 only the primary node needs to be written to. Group mode mainly supports experiments on locality and hot-key spreading.

### 12.3 Ring APIs

Controller endpoints:

- `GET /ring`
- `GET /nodes`
- `POST /nodes/reload`
- `GET /health`

Returned ring object includes:

- ring version
- list of nodes
- virtual node count
- hash function name
- replication factor (1 in v1, optional 2 in v2)

---

## 13. Client SDK contract

The SDK must expose exactly this high-level API:

```python
class KVCacheClient:
    async def get(self, req: GetRequest) -> GetResponse: ...
    async def put(self, req: PutRequest) -> PutResponse: ...
    async def delete(self, req: DeleteRequest) -> DeleteResponse: ...
    async def get_or_compute(self, req: ComputeBackedGetRequest) -> GetResponse: ...
    async def namespace_delete(self, req: NamespaceDeleteRequest) -> DeleteResponse: ...
```

### 13.1 `get_or_compute`

This is the main demo path.

Behavior:

1. local get
2. remote get
3. if miss, call mock backend
4. remote put
5. local put
6. return payload with fields indicating source:
   - `source = local_hit | remote_hit | recompute`

### 13.2 Error handling

- if remote GET times out, optionally try one backup request if enabled
- if remote PUT fails, still return computed result to caller but record `writeback_failed`
- if controller is unavailable, continue using cached ring until TTL expires

### 13.3 Transport

Use HTTP+msgpack for payload body and JSON for metadata. For large blobs, allow raw bytes body with metadata in headers or sidecar JSON.

---

## 14. Mock inference backend

Implement a deterministic backend that simulates compute cost.

### 14.1 Request fields

- `model_size_tag`: `7b | 13b | 32b | 70b`
- `tokens: int`
- `chunk_count: int`
- `kv_bytes: int`

### 14.2 Compute latency model

Use:

```text
compute_ms = base_ms(model_size_tag) + alpha(model_size_tag) * tokens + beta * chunk_count
```

Suggested defaults:

- 7b: base 8ms, alpha 0.015
- 13b: base 12ms, alpha 0.025
- 32b: base 25ms, alpha 0.05
- 70b: base 45ms, alpha 0.09
- beta = 0.4ms

The backend should `await asyncio.sleep(compute_ms / 1000)` and return deterministic bytes of length `kv_bytes`.

### 14.3 Deterministic payload generation

Generate bytes from repeated hash stream so the same request returns identical blob content.

---

## 15. Multi-version namespace lifecycle

Implement a small controller-side namespace manager to support:

- create namespace
- list namespaces
- mark namespace active/inactive
- delete namespace
- assign namespace to an experiment run

This supports the doc’s scenario where multiple model versions coexist and old versions are cleaned later.

Required CLI:

```bash
python -m kvpilot.tools.namespace create --tenant t1 --model modelA --version v1
python -m kvpilot.tools.namespace create --tenant t1 --model modelA --version v2
python -m kvpilot.tools.namespace delete --tenant t1 --model modelA --version v1
```

---

## 16. Metrics and observability

### 16.1 Prometheus metrics

Expose `/metrics` on controller and every datanode.

Required counters/gauges/histograms:

- `kvpilot_get_total{source=local_hit|remote_hit|miss}`
- `kvpilot_put_total{result=admitted|rejected}`
- `kvpilot_delete_total`
- `kvpilot_namespace_delete_total`
- `kvpilot_local_cache_items`
- `kvpilot_local_cache_bytes`
- `kvpilot_remote_live_items`
- `kvpilot_remote_live_bytes`
- `kvpilot_remote_dead_bytes`
- `kvpilot_remote_expired_total`
- `kvpilot_remote_evictions_total{policy=...}`
- `kvpilot_admission_rejections_total{reason=ghost_first_seen|size|quota}`
- `kvpilot_heat_reports_total`
- `kvpilot_recompute_total`
- `kvpilot_recompute_cost_ms_total`
- `kvpilot_request_latency_ms_bucket`
- `kvpilot_remote_get_latency_ms_bucket`
- `kvpilot_remote_put_latency_ms_bucket`
- `kvpilot_write_amplification_ratio`
- `kvpilot_clock_requeue_total`
- `kvpilot_clock_second_chance_total`

### 16.2 CSV/JSON experiment outputs

Each benchmark run must write:

```text
results/{timestamp}/{scenario_name}/
  config.snapshot.yaml
  summary.json
  per_second.csv
  request_samples.csv
  plots/
```

Summary JSON must include:

- workload parameters
- cache capacities
- policy settings
- total requests
- overall hit rate
- local hit rate
- remote hit rate
- miss rate
- average latency
- p95 latency
- p99 latency
- bytes read/written local/remote
- write amplification estimate
- recompute count
- recompute avoided count
- estimated compute time saved

---

## 17. Benchmark workload model

### 17.1 Workload generator types

Implement these workload modes:

1. `zipf_prefix`
   - keys sampled from Zipf distribution
   - controls hot-key skew

2. `sliding_window`
   - temporal locality with slowly moving hot set

3. `prefill_then_query`
   - offline prefill hottest N% keys
   - online query mixture

4. `version_rollout`
   - v1 and v2 coexist
   - ramp v2 traffic from 0% to 100%
   - cleanup v1 later

5. `long_context_growth`
   - increase blob sizes over time to mimic longer context

### 17.2 Workload config

Parameters:

- `num_requests`
- `concurrency`
- `num_unique_keys`
- `zipf_alpha`
- `hotset_fraction`
- `prefill_fraction`
- `ttl_ms`
- `value_size_bytes`
- `value_size_distribution`
- `model_size_tag`
- `tokens_distribution`
- `read_write_ratio`

### 17.3 Synthetic trace defaults

Use these default values for a meaningful first experiment:

- `num_requests = 200_000`
- `concurrency = 128`
- `num_unique_keys = 20_000`
- `zipf_alpha = 1.2`
- `prefill_fraction = 0.30`
- `read_write_ratio = 9:1`
- `ttl_ms = 3_600_000`
- `value_size_bytes = 256 KiB`

Also support `1 MiB` and `5 MiB` values for throughput stress.

---

## 18. Exact experiment matrix to implement

The benchmark runner must include named scenarios below.

### Scenario A: no cache baseline

- local disabled
- remote disabled
- every request recomputes

### Scenario B: remote cache only

- local disabled
- remote enabled
- admission=fifo
- eviction=fifo

### Scenario C: local + remote

- local enabled
- remote enabled
- admission=fifo
- eviction=fifo

### Scenario D: FIFO vs FIFO+Ghost

- local disabled
- same workload
- compare write count, remote hit rate, total latency

### Scenario E: FIFO vs LRU vs CLOCK-FIFO

- fixed remote capacity
- compare hit rate and write amplification
- run `clock_writeback_ratio` in `{0.0, 0.3, 0.5, 0.7, 1.0}`

### Scenario F: local/remote capacity split sweep

- keep total cache budget fixed
- vary `L1:L2` as:
  - 0:100
  - 10:90
  - 20:80
  - 40:60
  - 60:40

### Scenario G: prefill benefit

- prefill hottest 30% keys
- then run online queries
- measure hit rate, recompute reduction, estimated compute cost saved

### Scenario H: multi-version rollout

- namespace `v1` receives 100% traffic initially
- prefill v1
- create `v2`
- ramp `v2` traffic from 10% to 100%
- then namespace delete `v1`
- verify capacity is reclaimed

---

## 19. API specification

Implement exact endpoints.

### 19.1 Controller

#### `GET /health`
Return 200 and basic process info.

#### `GET /ring`
Return current ring metadata.

#### `GET /namespaces`
List known namespaces.

#### `POST /namespaces`
Create namespace.

Body:

```json
{
  "tenant": "t1",
  "model_id": "qwen32b",
  "version": "v1",
  "table": "default",
  "ttl_ms": 3600000,
  "quota_bytes": 10737418240
}
```

#### `DELETE /namespaces/{namespace}`
Mark namespace deleted.

### 19.2 Datanode

#### `GET /health`
Return node health and disk usage.

#### `GET /stats`
Return store stats.

#### `POST /kv/get`
Body contains namespace + key_hash or canonical key.

Response:
- hit: metadata + blob bytes
- miss: 404 with structured body

#### `POST /kv/put`
Body contains metadata + blob bytes.

Response indicates:
- admitted true/false
- reason
- current usage

#### `POST /kv/delete`
Delete single key.

#### `POST /kv/heat`
Update heat/hotness for sampled L1 hits.

#### `POST /namespace/delete`
Delete whole namespace.

#### `POST /vacuum`
Run compaction/vacuum.

---

## 20. Capacity and quota rules

### 20.1 Global node capacity

Each datanode has:

- `max_bytes`
- `high_watermark_ratio = 0.95`
- `low_watermark_ratio = 0.90`

Behavior:
- if `used_bytes <= high_watermark`: no action
- if `used_bytes > high_watermark`: run eviction until `used_bytes <= low_watermark`

### 20.2 Namespace quota

Each namespace may have `quota_bytes`.

If namespace quota exceeded:
- either evict within namespace first if `namespace_scoped_eviction=true`
- otherwise reject with `quota_exceeded`

Default for v1:
- namespace-scoped eviction disabled
- just rely on global eviction and report quota overflow metric

---

## 21. Write amplification approximation

Because we are not implementing a full LSM engine, estimate write amplification as:

```text
write_amplification_ratio = total_disk_bytes_written / total_logical_value_bytes_admitted
```

Count these as disk bytes written:

- append log writes
- tombstones
- requeue writes for CLOCK-FIFO if implemented as append
- vacuum/compaction rewritten bytes

---

## 22. Approximate “GPU savings” model

The document frames value in terms of reduced compute cost. This prototype should expose a simple saved-compute estimate.

For each request:

- if source is `recompute`, pay `compute_cost_ms`
- if source is `local_hit` or `remote_hit`, saved cost = `compute_cost_ms`

Aggregate:

- `compute_cost_saved_ms_total`
- `compute_cost_paid_ms_total`
- `compute_savings_ratio = saved / (saved + paid)`

Also report a rough card-equivalent estimate:

```text
estimated_gpu_fraction_saved = compute_cost_saved_ms_total / (compute_cost_saved_ms_total + compute_cost_paid_ms_total)
```

Do not claim this equals real GPU count; label clearly as **prototype compute-savings proxy**.

---

## 23. Configuration files

Provide these sample configs.

### 23.1 `configs/cluster.dev.yaml`

Must define:

- controller host/port
- datanodes list
- node capacities
- virtual node count
- default namespace TTL/quota
- default policy selection

### 23.2 `configs/policy.fifo.yaml`

- admission=fifo
- eviction=fifo

### 23.3 `configs/policy.fifo_ghost.yaml`

- admission=fifo_ghost
- ghost_capacity_keys=200000
- ghost_eviction_policy=fifo
- eviction=fifo

### 23.4 `configs/policy.clock_fifo.yaml`

- admission=fifo
- eviction=clock_fifo
- clock_writeback_ratio=0.5

### 23.5 `configs/workload.default.yaml`

Contains a complete benchmark workload spec.

---

## 24. Demo flows that must work

### Demo 1: single key get-or-compute

Steps:

1. start controller
2. start 3 datanodes
3. run a single `get_or_compute`
4. first call should be `recompute`
5. second call should be `local_hit` or `remote_hit` depending on SDK restart

### Demo 2: offline prefill + online query

Steps:

1. generate 10k keys with hotness ranking
2. prefill hottest 30%
3. run online zipf workload
4. observe hit rate > no-prefill baseline

### Demo 3: FIFO+Ghost

Steps:

1. same workload under FIFO admission and FIFO+Ghost admission
2. FIFO+Ghost should reduce admitted writes substantially
3. hit rate should stay close to FIFO under hot-key workloads

### Demo 4: CLOCK-FIFO sweep

Steps:

1. fixed capacity
2. run writeback ratios 0.0/0.3/0.5/0.7/1.0
3. save comparison plots

### Demo 5: model version rollout

Steps:

1. create namespace `t1:modelA:v1:default`
2. prefill v1
3. create `v2`
4. send mixed traffic to both
5. delete v1 namespace
6. verify store usage decreases after vacuum

---

## 25. CLI commands to implement

Implement via `typer`.

### 25.1 Cluster commands

```bash
python -m kvpilot.tools.cluster start-controller --config configs/cluster.dev.yaml
python -m kvpilot.tools.cluster start-datanode --config configs/cluster.dev.yaml --node-id node1
python -m kvpilot.tools.cluster start-datanode --config configs/cluster.dev.yaml --node-id node2
python -m kvpilot.tools.cluster start-datanode --config configs/cluster.dev.yaml --node-id node3
```

### 25.2 Prefill

```bash
python -m kvpilot.tools.prefill run \
  --cluster configs/cluster.dev.yaml \
  --namespace t1:qwen32b:v1:default \
  --num-keys 10000 \
  --prefill-fraction 0.30 \
  --value-size 262144 \
  --model-size-tag 32b
```

### 25.3 Benchmark

```bash
python -m kvpilot.benchmark.runner run --cluster configs/cluster.dev.yaml --scenario fifo_vs_clock
python -m kvpilot.benchmark.runner run --cluster configs/cluster.dev.yaml --scenario prefill_benefit
python -m kvpilot.benchmark.runner run --cluster configs/cluster.dev.yaml --scenario l1_l2_split
```

### 25.4 Inspect store

```bash
python -m kvpilot.tools.inspect_store stats --node-id node1
python -m kvpilot.tools.inspect_store keys --node-id node1 --limit 20
python -m kvpilot.tools.inspect_store namespace --node-id node1 --namespace t1:qwen32b:v1:default
```

---

## 26. Implementation notes by module

### 26.1 `segment_log.py`

Must provide:

- append record
- read record by `(segment_id, offset)`
- iterate records
- verify CRC
- rotate segments

### 26.2 `index.py`

Must provide:

- upsert live entry
- lookup by key
- delete key
- stats by namespace
- list live keys for namespace delete

### 26.3 `admission.py`

Must expose:

```python
class AdmissionPolicy(Protocol):
    def admit_on_put(self, key_hash: str, meta: ValueMeta) -> AdmissionDecision: ...
    def on_get_hit(self, key_hash: str) -> None: ...
    def on_get_miss(self, key_hash: str) -> None: ...
```

### 26.4 `eviction.py`

Must expose:

```python
class EvictionPolicy(Protocol):
    def on_insert(self, key_hash: str, entry: IndexEntry) -> None: ...
    def on_access(self, key_hash: str, entry: IndexEntry) -> None: ...
    def choose_victim(self) -> str | None: ...
    def on_delete(self, key_hash: str) -> None: ...
```

### 26.5 `heat.py`

Heat reports from SDK should:

- be sampled to avoid overload
- update `hotness_counter`
- set `clock_ref=1`

### 26.6 `background.py`

Background jobs:

- TTL sweeper every 5s
- manifest flush every 10s
- metrics snapshot every 5s
- optional vacuum trigger check every 30s

---

## 27. Failure handling requirements

Even as a prototype, implement basic resilience.

### 27.1 Datanode restart

- after restart, node must recover index from segments
- existing keys should remain readable

### 27.2 Controller restart

- clients must continue using cached ring if node set unchanged

### 27.3 PUT during capacity pressure

- node must evict or reject cleanly
- must never corrupt manifest or segment files

### 27.4 Partial write protection

- append writes should use fsync policy configurable as:
  - `never`
  - `interval`
  - `always`
- on corrupted tail record, recovery may truncate the tail segment at last valid record

---

## 28. Testing requirements

The coding agent must write real tests.

### 28.1 Unit tests

- hash ring determinism
- local LRU byte-capacity eviction
- FIFO+Ghost first-seen reject / second-seen admit
- CLOCK-FIFO second chance behavior
- TTL expiry
- segment append/recover

### 28.2 Integration tests

- client -> controller -> datanode routing
- get_or_compute path
- namespace delete
- restart recovery

### 28.3 Acceptance tests

A single command should run a smoke test:

```bash
make test-smoke
```

It must:
- start local controller + 2 datanodes
- run a short workload
- assert non-zero remote hits after warmup
- produce a small result summary

---

## 29. Minimal dashboard / plotting

Implement `kvpilot.benchmark.plots` to generate at least these PNGs:

1. hit rate by scenario
2. p95/p99 latency by scenario
3. write amplification by policy
4. recompute cost saved by scenario
5. local-vs-remote hit breakdown
6. CLOCK-FIFO writeback ratio sweep curve

Use plain matplotlib. No web frontend required.

---

## 30. Makefile targets

Provide these exact targets:

```make
make install
make fmt
make lint
make test
make test-smoke
make run-cluster
make demo
make bench
```

Behavior:

- `make run-cluster` starts controller + 3 datanodes in background or tmux
- `make demo` runs the single-key and prefill demo
- `make bench` runs at least scenarios C, D, E, G

---

## 31. Success criteria

The project is complete when all of the following are true:

1. A local cluster can be started with 1 controller + 3 datanodes.
2. `get_or_compute` works end to end.
3. Offline prefill works.
4. FIFO+Ghost behaves correctly.
5. CLOCK-FIFO is real, not a placeholder.
6. Benchmark runner can execute the required scenario matrix.
7. Results are written to disk and plots are generated.
8. Restart recovery works.
9. Namespace version lifecycle works.
10. The repo includes clear setup instructions and one-command demo scripts.

---

## 32. Suggested default parameters

Use these defaults unless overridden:

```yaml
controller:
  host: 127.0.0.1
  port: 18080

ring:
  virtual_nodes: 128
  routing_group_size: 1

sdk:
  l1_capacity_bytes: 1073741824
  l1_ttl_ms: 1800000
  heat_report_sample_rate: 0.1
  ring_refresh_sec: 10
  request_timeout_ms: 2000

store:
  segment_size_bytes: 268435456
  fsync_mode: interval
  fsync_interval_ms: 1000
  high_watermark_ratio: 0.95
  low_watermark_ratio: 0.90
  default_ttl_ms: 3600000
  max_bytes_per_node: 21474836480

policy:
  admission: fifo_ghost
  ghost_capacity_keys: 200000
  ghost_eviction_policy: fifo
  eviction: clock_fifo
  clock_writeback_ratio: 0.5
```

---

## 33. What good results should look like

The prototype should usually show these qualitative outcomes under skewed workloads:

- local+remote beats remote-only on latency
- remote-only beats no-cache on recompute cost
- FIFO+Ghost cuts admitted writes substantially under one-hit-wonder workloads
- CLOCK-FIFO beats plain FIFO on hit rate at the cost of more writes when writeback ratio increases
- prefill of hottest 30% should noticeably improve early hit rate
- multi-version rollout should temporarily increase capacity pressure and then recover after old-version deletion

Do not hard-code these outcomes; the benchmarks should naturally reveal them.

---

## 34. Final instruction to the coding agent

Implement the repository exactly as specified above. When design choices are ambiguous, choose the simplest implementation that preserves:

- end-to-end correctness
- observability
- reproducible experiments
- faithful reproduction of the **research ideas**: hierarchical cache, direct shard routing, admission/eviction tradeoffs, offline prefill, online write-back, and compute-cost reduction by cache reuse

Do not spend time on production polish before the experiment pipeline works.

