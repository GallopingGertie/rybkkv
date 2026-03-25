# rybkkv -> vLLM 真机接入开发任务书

本文档是给 **vibecoding / AI coding agent** 的实现合同。目标是在现有 `rybkkv` 研究原型上，补齐一个**可接入 vLLM、可在真机上部署、可跑真实实验**的版本。  
不要推倒重来；优先**复用当前 controller / datanode / sdk / benchmark**，只在必要处扩展。

---

## 1. 目标

### 1.1 最终目标
把当前 `rybkkv` 从“研究级 Remote KVCache 原型”升级为“**支持 vLLM KVConnector V1 的实验平台**”，满足以下能力：

1. 能与 **vLLM V1 connector API** 对接。
2. 能在 **单实例 prefix reuse 模式**下工作：
   - 第一次请求 miss，正常推理并保存 KV。
   - 后续相同前缀请求，能从远端 KVCache 加载并减少 prefill 成本。
3. 能在 **Prefill / Decode Disaggregation (1P1D)** 模式下工作：
   - prefill 实例保存 KV。
   - decode 实例通过 connector 加载 KV。
4. 能部署在真机上跑实验，并输出以下指标：
   - TTFT
   - TPOT / decode latency
   - 吞吐
   - 远端 KV 命中率
   - token 级命中率
   - block 级命中率
   - save/load 延迟
   - 网络字节量
   - GPU 显存节省估算
5. 遇到远端 miss、超时、部分 block 丢失时，系统必须**自动回退到正常 vLLM 计算路径**，不能把服务跑挂。

### 1.2 非目标
以下内容 **不是本次必须实现**，禁止为了这些内容把工程拖复杂：

1. 不做 RDMA / GPUDirect Storage / DIO / kernel bypass。
2. 不做多副本强一致。
3. 不做生产级权限系统。
4. 不做 K8s Operator。
5. 不做跨机房复制。
6. 不追求极致性能；本次优先级是：
   - **能接通**
   - **能稳定跑实验**
   - **指标完整**
   - **代码结构清晰**

---

## 2. 当前仓库基线（必须复用）

当前仓库已经有以下可复用模块：

- `kvpilot/common/`：配置、模型、哈希、指标
- `kvpilot/controller/`：一致性哈希环、命名空间管理
- `kvpilot/datanode/`：日志存储、索引、TTL、admission/eviction、API
- `kvpilot/sdk/`：本地缓存、路由、客户端
- `kvpilot/compute/mock_backend.py`：当前是 mock 推理后端
- `kvpilot/benchmark/`：研究原型 benchmark
- `kvpilot/tools/`：namespace / prefill / inspect 等工具
- `scripts/`：本地 cluster 与 benchmark 脚本

本次工作不是新建项目，而是在此基础上增加一个 `vLLM integration` 层，并适度增强 DataNode / SDK。

---

## 3. 总体架构

### 3.1 目标部署形态

支持两种模式：

#### 模式 A：单实例 Prefix Reuse
- 1 个 vLLM 实例
- 1 个 Controller
- N 个 DataNode
- vLLM 内通过自定义 connector 进行 KV save / load

#### 模式 B：Prefill / Decode 分离（1P1D）
- 1 个 vLLM Prefill 实例
- 1 个 vLLM Decode 实例
- 1 个 Controller
- N 个 DataNode
- 两个 vLLM 实例都加载自定义 connector
- Prefill 侧负责 save
- Decode 侧负责 load

### 3.2 关键原则

1. **远端 KV 的最小单位统一为 vLLM block/page 相关的“块”**，不是用户级字符串 key。
2. **命名空间必须和模型强绑定**：模型名、版本、dtype、block size、head 配置不一致时不能复用。
3. Connector 侧必须支持：
   - 调度侧 metadata 生成
   - worker 侧 load/save
   - 异步等待
   - request 生命周期管理
4. DataNode 必须支持：
   - block 批量读写
   - block 元数据校验
   - 部分命中返回
5. 所有失败必须**软失败**，回退到 vLLM 正常计算路径。

---

## 4. 目录与文件级改造计划

以下为**必须新增或修改**的文件清单。所有路径基于当前仓库。

---

## 5. 依赖与构建

### 5.1 修改文件

#### `pyproject.toml`
修改为支持 vLLM 集成扩展，不要破坏现有原型功能。

需要新增：

- `project.optional-dependencies.vllm`
  - `vllm`
  - `torch`
  - `aiofiles`
  - `tenacity`
  - `prometheus-client`（若已存在则复用）
- `project.optional-dependencies.dev-vllm`
  - `pytest`
  - `pytest-asyncio`
  - `pytest-timeout`
  - `httpx`

要求：

1. 默认安装仍可运行原型，不强制用户装 vLLM。
2. `pip install -e .[vllm]` 后能导入 vLLM integration 模块。
3. 新增 console script：
   - `kvpilot-vllm-validate`
   - `kvpilot-vllm-bench`

---

## 6. 公共模型与配置扩展

### 6.1 修改 `kvpilot/common/models.py`

新增以下数据模型：

1. `ModelProfile`
   - `model_name`
   - `model_revision`
   - `kv_dtype`
   - `block_size_tokens`
   - `num_layers`
   - `num_kv_heads`
   - `head_size`
   - `attention_backend`
   - `rope_scaling`
   - `tensor_parallel_size`
   - `pipeline_parallel_size`
   - `kv_layout_version`

2. `BlockKey`
   - `tenant`
   - `namespace`
   - `model_fingerprint`
   - `request_key`
   - `layer_name`
   - `block_id`
   - `chunk_id`
   - `is_prefill`
   - `token_start`
   - `token_end`

3. `BlockMeta`
   - `block_key`
   - `num_tokens`
   - `dtype`
   - `shape`
   - `checksum`
   - `created_at_ms`
   - `expire_at_ms`
   - `source_role` (`kv_producer` / `kv_consumer` / `kv_both`)

4. `BatchPutBlocksRequest`
5. `BatchPutBlocksResponse`
6. `BatchGetBlocksRequest`
7. `BatchGetBlocksResponse`
8. `PartialHitReport`
9. `ConnectorRequestState`
10. `VLLMExperimentResult`

要求：

- 所有模型使用 Pydantic。
- 所有模型必须可 JSON 序列化。
- `model_fingerprint` 需要稳定，可用模型名 + revision + dtype + block_size + num_layers + num_kv_heads + head_size 计算哈希。

### 6.2 修改 `kvpilot/common/config.py`

支持加载以下新配置：

- `configs/vllm/connector.yaml`
- `configs/vllm/prefill.yaml`
- `configs/vllm/decode.yaml`
- `configs/vllm/models/*.yaml`

需要新增配置结构：

1. `vllm_connector`
   - `enable_async_save`
   - `enable_async_load`
   - `request_timeout_ms`
   - `batch_get_max_blocks`
   - `batch_put_max_blocks`
   - `namespace_template`
   - `fail_open`
   - `partial_hit_policy`
   - `max_inflight_loads`
   - `max_inflight_saves`
   - `io_workers`

2. `model_profile`
   - 对应 `ModelProfile`

### 6.3 修改 `kvpilot/common/metrics.py`

新增指标：

1. `kvpilot_vllm_connector_load_requests_total`
2. `kvpilot_vllm_connector_save_requests_total`
3. `kvpilot_vllm_connector_load_blocks_total`
4. `kvpilot_vllm_connector_save_blocks_total`
5. `kvpilot_vllm_connector_partial_hit_total`
6. `kvpilot_vllm_connector_fallback_total`
7. `kvpilot_vllm_connector_load_latency_seconds`
8. `kvpilot_vllm_connector_save_latency_seconds`
9. `kvpilot_vllm_connector_inflight_loads`
10. `kvpilot_vllm_connector_inflight_saves`
11. `kvpilot_vllm_ttft_seconds`
12. `kvpilot_vllm_tpot_seconds`
13. `kvpilot_vllm_block_hit_ratio`
14. `kvpilot_vllm_token_hit_ratio`
15. `kvpilot_vllm_remote_bytes_read_total`
16. `kvpilot_vllm_remote_bytes_written_total`

要求标签至少包含：
- `model`
- `namespace`
- `role`
- `mode` (`prefix_reuse` / `pd_disagg`)

---

## 7. DataNode 扩展：从 KV 对象存储升级为 Block 批量服务

### 7.1 修改 `kvpilot/datanode/api.py`

新增 HTTP API：

1. `POST /v1/blocks/put-batch`
2. `POST /v1/blocks/get-batch`
3. `POST /v1/blocks/head-batch`
4. `DELETE /v1/blocks/delete-prefix`
5. `GET /v1/blocks/stats`

接口要求：

#### `put-batch`
- 输入多个 block
- 每个 block 带 metadata
- 返回成功数 / 拒绝数 / admission 拒绝数 / eviction 触发数

#### `get-batch`
- 输入多个 `BlockKey`
- 返回：
  - hits
  - misses
  - per-layer hit summary
  - per-request partial hit summary
- 必须支持**部分命中**

#### `head-batch`
- 只查 metadata，不取内容
- 用于 connector 预探测命中率

#### `delete-prefix`
- 根据 namespace + request_key 前缀删除
- 用于模型版本回滚和数据清理

### 7.2 修改 `kvpilot/datanode/store.py`

新增能力：

1. `put_blocks(batch)`
2. `get_blocks(batch)`
3. `head_blocks(batch)`
4. `delete_request_prefix(namespace, request_key_prefix)`
5. `validate_block_meta(meta, model_profile)`

要求：

- 现有单 KV API 继续保留。
- block API 走独立逻辑，但可复用 segment log / index / admission / eviction。
- `get_blocks` 返回顺序必须和输入一致，便于 connector 注入。
- 支持 namespace/model fingerprint 校验。

### 7.3 修改 `kvpilot/datanode/index.py`

支持 block 维度索引：

- `(namespace, request_key, layer_name, block_id)` -> segment position
- 可按 request_key 前缀列举 block
- 可按 namespace 统计 block 数、字节数、层分布

### 7.4 修改 `kvpilot/datanode/manifest.py`

新增持久化信息：

- block schema version
- model fingerprint
- namespace -> model profile mapping

### 7.5 修改 `kvpilot/datanode/namespace.py`

支持 namespace 与模型 profile 绑定；namespace 创建后不允许 block_size/dtype 改写。

### 7.6 修改 `kvpilot/datanode/capacity.py`

增加 block 维度统计：
- 总 block 数
- 每层 block 数
- 平均 block 字节大小
- eviction by block 数

---

## 8. SDK 扩展：给 vLLM connector 提供批量块客户端

### 8.1 修改 `kvpilot/sdk/protocol.py`

新增与 block 批量 API 对应的请求/响应模型。

### 8.2 修改 `kvpilot/sdk/client.py`

新增 `BlockClientMixin`，提供：

1. `put_blocks(...)`
2. `get_blocks(...)`
3. `head_blocks(...)`
4. `delete_request_prefix(...)`
5. `async_put_blocks(...)`
6. `async_get_blocks(...)`

要求：

- 继续保留当前 `get/put/get_or_compute`。
- block 接口优先用于 vLLM connector。
- 支持超时、重试、fail-open。
- 支持按 layer 分批传输。
- 支持可选压缩（先实现 `none` 和 `zstd` 两种模式，默认 `none`）。

### 8.3 修改 `kvpilot/sdk/router.py`

支持 block 请求路由：

- 默认仍基于一致性哈希
- 路由 key = `namespace + request_key + layer_name + block_id`
- 必须提供一个“按 request 聚合路由”的优化：
  - 同一请求尽量路由到尽量少的节点
  - 如果做不到，也至少保证稳定映射

### 8.4 修改 `kvpilot/sdk/errors.py`

新增：

- `RemoteBlockMissError`
- `RemotePartialHitError`
- `RemoteValidationError`
- `RemoteLoadTimeoutError`
- `RemoteSaveTimeoutError`

---

## 9. 新增 vLLM 集成层

新增目录：

```text
kvpilot/integrations/vllm/
```

这是本次开发的核心。

### 9.1 新增 `kvpilot/integrations/vllm/__init__.py`

导出：

- `RybkKVConnector`
- `RybkKVConnectorFactory`
- `RybkModelProfileResolver`

### 9.2 新增 `kvpilot/integrations/vllm/profile.py`

职责：

1. 从 vLLM 配置解析 `ModelProfile`
2. 生成 `model_fingerprint`
3. 生成 namespace 名称

必须提供：

- `resolve_model_profile(vllm_config) -> ModelProfile`
- `build_namespace(profile, tenant, stage) -> str`

要求：

- stage 至少支持：`dev`, `exp`, `prod`, `prefill`, `decode`
- namespace 默认格式：
  - `{tenant}:{model_name}:{model_revision}:{kv_dtype}:bs{block_size}:tp{tp}:pp{pp}`

### 9.3 新增 `kvpilot/integrations/vllm/keys.py`

职责：把 vLLM request / prompt / block 分配映射为远端 `BlockKey`。

必须实现：

1. `compute_request_key(prompt_token_ids, mm_hashes=None, extra_salt=None)`
2. `build_block_keys_for_layer(...)`
3. `build_request_prefix_key(...)`

要求：

- `request_key` 必须基于 token ids 计算稳定哈希。
- 必须只考虑“可复用前缀”；不要把 decode 生成的新 token 混进 prefill 前缀 key。
- 对多模态字段预留 `mm_hashes`。

### 9.4 新增 `kvpilot/integrations/vllm/block_codec.py`

职责：处理 vLLM paged KV buffer 与远端字节格式的互转。

必须实现：

1. `extract_blocks_from_layer(...)`
2. `inject_blocks_into_layer(...)`
3. `serialize_block_tensor(...)`
4. `deserialize_block_tensor(...)`
5. `compute_block_checksum(...)`

要求：

- 支持非 MLA 路径作为主路径。
- 若遇到 MLA 或未知布局，先返回 `NotImplementedError` 并在 connector 层 fail-open。
- 必须兼容 vLLM paged KV buffer 的 block/page 组织方式。
- 默认格式：
  - payload = raw bytes
  - metadata 记录 dtype、shape、layout version

### 9.5 新增 `kvpilot/integrations/vllm/state.py`

职责：维护 connector 的 request 生命周期与异步 save/load 状态。

至少包含：

- `InflightLoadState`
- `InflightSaveState`
- `RequestLoadPlan`
- `RequestSavePlan`

要求：

- 用 request_id 做主键。
- 跟踪每层 save/load 是否完成。
- 支持 `request_finished` 后延迟释放块的逻辑。

### 9.6 新增 `kvpilot/integrations/vllm/transport.py`

职责：封装基于现有 SDK 的 block 批量读写客户端。

提供：

- `fetch_blocks_for_request(...)`
- `store_blocks_for_request(...)`
- `probe_request_prefix(...)`
- `cleanup_request_prefix(...)`

要求：

- 内部调用 `kvpilot.sdk.client` 的 block API
- 支持异步并发
- 支持分层、分批
- 支持 timeout + retry + fail-open

### 9.7 新增 `kvpilot/integrations/vllm/fallback.py`

职责：统一处理回退逻辑。

必须实现：

1. `should_fallback_on_error(exc)`
2. `should_use_partial_hit(hit_report, policy)`
3. `record_fallback(reason, request_id, layer_name=None)`

支持的策略：

- `fail_open_all`: 任意错误直接回退正常计算
- `fail_open_partial`: 部分层 / 部分块命中也允许回退未命中部分
- `fail_closed`: 调试模式，报错退出

默认：`fail_open_all`

### 9.8 新增 `kvpilot/integrations/vllm/metadata.py`

职责：生成和解析 vLLM connector metadata。

必须实现：

- `build_scheduler_metadata(...)`
- `build_worker_metadata(...)`
- `parse_forward_context(...)`
- `build_transfer_report(...)`

要求：

- metadata 必须只携带轻量信息，不直接内嵌大块 tensor 数据。
- metadata 中要包含：
  - request_id
  - request_key
  - namespace
  - model_fingerprint
  - num_external_tokens
  - per-layer block ids
  - role

### 9.9 新增 `kvpilot/integrations/vllm/connector.py`

这是核心文件。实现一个自定义 connector，名称：

- 类名：`RybkKVConnector`

要求：

1. 目标接口为 **vLLM KVConnector V1**。
2. 按照 vLLM V1 的核心方法完整实现：
   - `build_connector_meta`
   - `update_state_after_alloc`
   - `start_load_kv`
   - `wait_for_layer_load`
   - `save_kv_layer`
   - `wait_for_save`
   - `request_finished`
   - `get_finished`（如有需要）
   - `take_events`（如有需要）
3. 不允许实现成空壳；必须有真实远端 load/save 行为。

#### 关键行为定义

##### A. `build_connector_meta`
- 在 scheduler 侧生成本 step 的 connector metadata
- 对每个 request：
  - 计算 `request_key`
  - 判断是否需要 probe 远端
  - 记录潜在可加载 token 数
- metadata 只记录需要的轻量信息

##### B. `update_state_after_alloc`
- 在 vLLM 已分配 block 后，建立 `request_id -> allocated block ids` 映射
- 记录哪些 token/block 准备从远端加载
- 允许同一 request 被调用两次，按增量更新 state

##### C. `start_load_kv`
- 在 worker 侧读取 metadata
- 对当前 request 发起远端 `get_blocks`
- 先按 request 分组，再按 layer 分组
- block 到齐后写入本地 staging buffer 或直接注入 paged KV buffer
- 必须支持异步加载

##### D. `wait_for_layer_load(layer_name)`
- 阻塞直到该层所需远端 block 已经可安全注入
- 若该层远端数据缺失、校验失败或超时，则按 fallback 策略处理

##### E. `save_kv_layer(layer_name, kv_layer, attn_metadata, **kwargs)`
- 从当前 layer 的 paged KV buffer 中抽取当前 request 的 block 数据
- 序列化并异步发送到 DataNode
- 要求支持分层流水

##### F. `wait_for_save`
- 等待所有 layer save 完成
- 若有失败，记录指标；默认不要中断请求返回

##### G. `request_finished`
- 在请求结束时，决定是否还有异步发送未完成
- 若未完成，返回“暂不释放 block”的信号；否则立即允许释放
- 生成简短 transfer report

#### 其他要求

- connector 必须区分 `kv_producer` / `kv_consumer` / `kv_both`
- 默认支持两种模式：
  - `prefix_reuse`
  - `pd_disagg`
- 出错时必须打日志，但默认 fail-open

### 9.10 新增 `kvpilot/integrations/vllm/factory.py`

职责：提供 connector 工厂与注册逻辑。

至少实现：

- `create_connector(vllm_config, role, kv_cache_config=None)`
- `register_connector_aliases()`

目标：让 vLLM 配置里能通过 connector 名称引用本 connector。

### 9.11 新增 `kvpilot/integrations/vllm/bench.py`

职责：真实 vLLM 实验驱动。

要实现：

1. prefix reuse benchmark
2. PD 1P1D benchmark
3. baseline（不接远端） benchmark

输入参数：

- model
- host/port
- dataset / prompts 文件
- repeats
- concurrency
- request timeout
- output path

输出：

- json summary
- csv samples
- markdown summary

### 9.12 新增 `kvpilot/integrations/vllm/validate.py`

职责：一键验证 vLLM 接入是否可用。

检查项：

1. 能导入 connector
2. 能解析 model profile
3. 能用 mock block 做一次远端 put/get roundtrip
4. 能模拟 partial miss 并正确回退
5. 能生成有效配置样例

---

## 10. 对原有 compute 模块的处理

### 10.1 修改 `kvpilot/compute/mock_backend.py`

保留，不删除。仅用于原型模式。

### 10.2 新增 `kvpilot/compute/backends.py`

抽象统一后端接口：

- `MockBackend`
- `VLLMBackendProbe`

这里只需要很薄的一层：
- 用于工具脚本探测 vLLM 服务可用性
- 不在核心请求路径里做复杂封装

---

## 11. Benchmark 与实验改造

### 11.1 修改 `kvpilot/benchmark/metrics_sink.py`

新增 vLLM 指标聚合：

- TTFT
- TPOT
- output tokens/s
- remote block hit ratio
- remote token hit ratio
- load bytes / save bytes
- fallback count

### 11.2 新增 `kvpilot/benchmark/vllm_scenarios.py`

定义实验场景：

1. `baseline_no_remote`
2. `prefix_reuse_remote`
3. `prefix_reuse_remote_with_local_l1`
4. `pd_disagg_remote`
5. `remote_partial_hit`
6. `remote_timeout_fallback`

### 11.3 新增 `kvpilot/benchmark/vllm_runner.py`

统一执行真实 vLLM benchmark。

要求：

- 支持读取 prompt jsonl
- 支持固定随机种子
- 支持 warmup
- 支持导出多轮结果

### 11.4 修改 `kvpilot/benchmark/plots.py`

新增图表：

1. TTFT 对比
2. Throughput 对比
3. block hit ratio 对比
4. token hit ratio 对比
5. load/save 延迟分布
6. fallback 原因占比

---

## 12. 工具与脚本

### 12.1 新增 `kvpilot/tools/vllm_namespace.py`

功能：

- 根据 model profile 创建 namespace
- 校验 namespace 与模型是否匹配

### 12.2 新增 `kvpilot/tools/prewarm_blocks.py`

功能：

- 从 prompts 文件读入前缀
- 触发一次预热请求
- 让 KV 写入远端

### 12.3 新增 `kvpilot/tools/inspect_blocks.py`

功能：

- 查看某个 namespace 下：
  - request 数
  - block 数
  - layer 分布
  - 总字节数

### 12.4 新增 `scripts/run_local_cluster_vllm.sh`

功能：

- 启动 controller
- 启动多个 datanode
- 输出环境变量样例

### 12.5 新增 `scripts/run_vllm_single_remote.sh`

功能：

- 启动单实例 vLLM
- 加载 `RybkKVConnector`
- mode = `prefix_reuse`

### 12.6 新增 `scripts/run_vllm_prefill.sh`

功能：

- 启动 prefill 实例
- role = `kv_producer`

### 12.7 新增 `scripts/run_vllm_decode.sh`

功能：

- 启动 decode 实例
- role = `kv_consumer`

### 12.8 新增 `scripts/bench_vllm_prefix_reuse.sh`

运行真实 prefix reuse 实验。

### 12.9 新增 `scripts/bench_vllm_pd.sh`

运行真实 1P1D 实验。

### 12.10 新增 `scripts/smoke_vllm_integration.sh`

一键烟测：

1. 启动 cluster
2. 启动 vLLM
3. 发 2 次相同 prompt
4. 校验第二次命中率 > 0
5. 校验 summary 文件存在

---

## 13. 配置文件

新增目录：

```text
configs/vllm/
configs/vllm/models/
```

### 13.1 新增 `configs/vllm/connector.yaml`

包含：

- controller 地址
- datanode timeout
- batch 大小
- fail-open 策略
- save/load 并发度
- transport 压缩开关
- 部分命中策略

### 13.2 新增 `configs/vllm/prefix_reuse.yaml`

包含：

- mode = `prefix_reuse`
- role = `kv_both`
- namespace stage = `exp`

### 13.3 新增 `configs/vllm/prefill.yaml`

包含：

- mode = `pd_disagg`
- role = `kv_producer`

### 13.4 新增 `configs/vllm/decode.yaml`

包含：

- mode = `pd_disagg`
- role = `kv_consumer`

### 13.5 新增 `configs/vllm/models/qwen2_5_7b_instruct.yaml`

作为示例模型配置。

### 13.6 新增 `configs/vllm/models/llama3_8b_instruct.yaml`

作为第二个示例模型配置。

---

## 14. 测试

新增以下测试文件：

### 14.1 单元测试

1. `tests/test_block_key_mapping.py`
   - 校验相同 prompt 生成稳定 request_key

2. `tests/test_model_profile.py`
   - 校验 model_fingerprint 稳定

3. `tests/test_block_codec_roundtrip.py`
   - tensor -> bytes -> tensor roundtrip

4. `tests/test_block_partial_hit.py`
   - 部分 block 命中时行为正确

5. `tests/test_block_validation.py`
   - model fingerprint 不匹配时拒绝加载

6. `tests/test_connector_fallback.py`
   - 超时、校验失败、部分 miss 时回退正确

7. `tests/test_batch_api.py`
   - datanode 批量接口正确

### 14.2 集成测试

8. `tests/test_vllm_connector_mocked.py`
   - 用 monkeypatch/mocks 模拟 vLLM context 调通 connector 主流程

9. `tests/test_vllm_prefix_reuse_e2e.py`
   - 小模型、两次相同请求、第二次出现远端 hit

10. `tests/test_vllm_pd_e2e.py`
   - producer / consumer 双实例最小闭环

### 14.3 烟测标准

必须提供 `make test-vllm-smoke`，通过以下断言：

1. 第二次相同 prefix 请求触发 load
2. DataNode 里能看到 block 数 > 0
3. summary.json 中 block hit ratio > 0
4. 远端失败时仍有正常返回

---

## 15. 文档

### 15.1 修改 `README.md`

新增章节：

- vLLM 集成能力
- 单实例 prefix reuse 模式
- 1P1D 模式
- 环境准备
- 实验命令

### 15.2 新增 `docs/VLLM_INTEGRATION.md`

写清：

1. 架构图
2. connector 生命周期
3. request_key / block_key 规则
4. fail-open 机制
5. 已知限制

### 15.3 新增 `docs/EXPERIMENTS_VLLM.md`

写清真实实验怎么跑。

---

## 16. 运行方式约定

### 16.1 单实例模式样例

必须支持以下工作流：

1. 启动 cluster
2. 启动单实例 vLLM + `RybkKVConnector`
3. 第一次请求：正常 prefill + 保存远端 block
4. 第二次相同前缀请求：探测远端 -> 加载 block -> 减少 prefill 代价
5. 输出 benchmark 报告

### 16.2 PD 模式样例

必须支持以下工作流：

1. 启动 cluster
2. 启动 prefill vLLM（producer）
3. 启动 decode vLLM（consumer）
4. prefill 结束后远端有 block
5. decode 侧可加载 block
6. 输出 benchmark 报告

---

## 17. 关键实现细则

### 17.1 Request key 规则

- 基于 **prompt token ids** 计算哈希
- 不使用原始文本直接做 key
- 必须稳定、可重现
- 建议：
  - `xxhash64(token_ids bytes + model_fingerprint + optional mm_hashes)`

### 17.2 Block key 规则

block key 至少包含：

- namespace
- request_key
- layer_name
- block_id
- model_fingerprint

### 17.3 部分命中策略

默认策略：

- 若某 request 的远端可用前缀连续且合法，则允许只加载那一段
- 剩余未命中部分走正常计算
- 但如果 layout / fingerprint / dtype 不一致，则整 request 回退

### 17.4 校验策略

每个 block 写入时记录：

- checksum
- shape
- dtype
- layout version
- model_fingerprint

加载时必须校验；校验失败记指标并回退。

### 17.5 失败处理

默认 fail-open：

- 远端超时：回退
- block miss：回退或部分加载
- checksum 错误：回退
- 反序列化失败：回退
- DataNode 500：回退

禁止任何一种远端错误直接导致整个服务进程退出。

---

## 18. 代码风格要求

1. 所有新模块必须有类型注解。
2. 关键类和函数必须有 docstring。
3. 关键路径打印结构化日志，至少包含：
   - request_id
   - request_key
   - namespace
   - model
   - role
   - num_blocks
   - hit/miss
   - fallback reason
4. 不允许把所有逻辑堆进 `connector.py`；要按文件职责拆开。
5. 原型模式和 vLLM 模式必须能共存。

---

## 19. 分阶段实现顺序（必须按这个顺序）

### Phase 1：Block API 与公共模型
先完成：
- common models/config/metrics
- datanode batch block API
- sdk batch block client
- 基础测试

### Phase 2：vLLM connector 最小闭环
先只支持：
- 单实例 prefix reuse
- 非 MLA
- fail-open
- 同步 save/load 也可以

### Phase 3：异步 + 指标 + benchmark
补：
- async save/load
- metrics
- vllm benchmark runner
- 脚本

### Phase 4：PD 1P1D
补：
- producer / consumer 角色
- request_finished / get_finished 生命周期
- PD benchmark

### Phase 5：文档与收尾
补：
- README
- docs
- smoke scripts
- deployment instructions

---

## 20. 最终验收标准

### 20.1 功能验收
必须全部满足：

1. `pip install -e .[vllm]` 成功。
2. `python -m kvpilot.integrations.vllm.validate` 通过。
3. `scripts/run_local_cluster_vllm.sh` 能启动集群。
4. `scripts/run_vllm_single_remote.sh` 能启动单实例 vLLM + connector。
5. 两次相同 prompt 请求，第二次出现远端 block hit。
6. `scripts/bench_vllm_prefix_reuse.sh` 能输出结果文件。
7. `scripts/run_vllm_prefill.sh` + `scripts/run_vllm_decode.sh` 能构成 1P1D 路径。
8. `scripts/bench_vllm_pd.sh` 能输出结果文件。
9. DataNode 宕掉一个节点或人为制造 timeout 时，请求仍可返回（允许性能下降）。
10. 所有新增测试通过。

### 20.2 结果文件验收
每次 benchmark 输出目录至少包含：

- `summary.json`
- `samples.csv`
- `config.snapshot.yaml`
- `report.md`
- `plots/*.png`

### 20.3 最小效果验收
在小模型小数据集上，只要满足以下条件即可视为成功：

1. 第二次相同 prefix 的 `block_hit_ratio > 0`
2. 第二次请求的 `TTFT` 比第一次更低，或者至少 `remote_load` 指标非零
3. 远端超时场景下，服务没有报 fatal error

---

## 21. 明确禁止事项

1. 不要把 connector 简化成仅写磁盘示例；必须真实调用现有 controller + datanode。
2. 不要只做“保存”不做“加载”。
3. 不要跳过 `request_finished` / 生命周期处理。
4. 不要把所有 block 存成一个大文件；必须支持 block 粒度。
5. 不要直接删掉当前原型 benchmark。
6. 不要把失败处理写成 `raise` 结束整个请求；默认必须 fail-open。

---

## 22. 交付物

vibecoding 完成后，仓库里必须出现：

1. 新的 `kvpilot/integrations/vllm/` 目录及完整实现
2. DataNode block batch API
3. SDK block client
4. vLLM benchmark 与脚本
5. vLLM 配置样例
6. 测试
7. 文档

并给出一个最终总结文件：

- `VLLM_INTEGRATION_COMPLETION_REPORT.md`

内容包括：

- 改了哪些文件
- 哪些功能已完成
- 哪些限制仍存在
- 怎么跑 smoke test
- 怎么跑 prefix reuse 实验
- 怎么跑 1P1D 实验

---

## 23. 给 vibecoding 的最后指令

请直接在当前 `rybkkv` 仓库上实施，不要新建独立仓库。  
优先保证：

1. **接口完整**
2. **结构清晰**
3. **能跑通**
4. **有测试**
5. **有脚本**

不要追求完美性能。先做一个**能接 vLLM、能在真机上做实验、能稳定回退**的版本。
