
# rybkkv -> vLLM 真机分级 KV 存储系统实施 README

本文档是给 **vibecoding / AI coding agent** 的实现规格说明。目标是在现有 `rybkkv` 仓库基础上，**不要推倒重来**，而是把当前“研究级远端 KV 原型 + 半成品 vLLM 桥接层”升级为：

1. **能接入真实 vLLM**
2. **能跑真实大模型推理**
3. **能对真实 KV block 做 save/load**
4. **能做分级缓存与远端复用**
5. **能跑单实例 prefix reuse 和 1P1D prefill/decode 分离实验**
6. **能稳定回退，不把服务跑挂**
7. **能输出论文需要的真实指标**

---

## 0. 一句话定义当前系统与目标系统的差别

### 当前系统（你现在的仓库）
当前仓库已经具备：

- 远端 KV 存储骨架：controller / datanode / sdk / log/index / TTL / admission / eviction
- block 级 HTTP API
- block 级 SDK client
- vLLM integration 目录与 `RybkKVConnector` 骨架
- 基础配置、基础测试、本地 cluster 启动脚本
- fail-open / fallback 机制雏形

但当前系统**仍不是可直接跑真实 vLLM 真机实验的完成版**，因为还缺：

- 真实 vLLM KV layout 的稳定编解码
- 真实 vLLM 环境下的端到端联调
- 完整的 connector 生命周期闭环验证
- 完整 benchmark / smoke test / e2e test
- 针对真实模型和真实 forward path 的稳定脚本与验收

### 目标系统（本文档要求实现的版本）
目标版本必须做到：

- 在 **真实 vLLM** 中通过 `KVConnectorBase_V1` 接口工作
- 用真实模型（MVP 先支持 1~2 个标准 decoder-only 模型）运行
- 从真实 paged KV buffer 中提取 block
- 把 block 写入 rybkkv DataNode
- 在后续请求或 decode 侧把 block 拉回并注入 paged KV buffer
- 在远端 miss / timeout / partial hit / checksum mismatch 时自动 fallback
- 给出 TTFT / TPOT / 吞吐 / 远端命中率 / save-load 延迟 / 字节量等指标

---

## 1. 版本钉扎与兼容性要求（必须严格执行）

### 1.1 目标 vLLM 版本
**必须先按单一版本实现，不做宽泛兼容。**

- 目标版本：`vLLM == 0.18.0`
- 目标 tag：`v0.18.0`
- 目标 release commit：`bcf2be9`

### 1.2 为什么必须钉版本
`KVConnectorBase_V1` 在 vLLM 官方文档中仍被明确标注为 **experimental / subject to change**。  
因此本项目必须：

- 在 `pyproject.toml` 中显式 pin vLLM 版本
- 在 `kvpilot/integrations/vllm/versioning.py` 中增加运行时版本检查
- 若运行时 vLLM 版本不是 `0.18.0`，默认直接报错并提示“不支持该版本”
- 不允许“看起来能导入就继续运行”的松散兼容策略

### 1.3 Python / Torch 环境
MVP 先按以下环境实现：

- Python 3.11
- CUDA 环境
- Linux x86_64
- 单机单卡优先，随后扩展到单机双进程 1P1D
- 不做 RDMA / GPUDirect / GDS

---

## 2. 外部规范：必须对齐的 vLLM 接口与数据结构

本节是**硬约束**。实现时必须以这些接口为准。

### 2.1 目标接入方式
不要改 vLLM core 逻辑来“硬插”你的系统。  
优先使用 vLLM 官方支持的两种方式：

1. `KVTransferConfig.kv_connector_module_path` 动态加载自定义 connector
2. 必要时通过 `KVConnectorFactory.register_connector(...)` 注册 connector

MVP 默认走 **module path 动态加载**，这样无需维护 vLLM 私有 patch。

### 2.2 必须实现/覆盖的 KVConnector V1 接口

实现类：
```python
class RybkKVConnector(KVConnectorBase_V1):
    @classmethod
    def get_required_kvcache_layout(cls, vllm_config: "VllmConfig") -> str | None: ...

    @classmethod
    def requires_piecewise_for_cudagraph(cls, extra_config: dict[str, Any]) -> bool: ...

    @classmethod
    def build_kv_connector_stats(cls, data: dict[str, Any] | None = None) -> "KVConnectorStats | None": ...

    @classmethod
    def build_prom_metrics(
        cls,
        vllm_config: "VllmConfig",
        metric_types: dict[type["PromMetric"], type["PromMetricT"]],
        labelnames: list[str],
        per_engine_labelvalues: dict[int, list[object]],
    ) -> "KVConnectorPromMetrics | None": ...

    @property
    def prefer_cross_layer_blocks(self) -> bool: ...

    def register_kv_caches(self, kv_caches: dict[str, torch.Tensor]) -> None: ...

    def register_cross_layers_kv_cache(
        self,
        kv_cache: torch.Tensor,
        attn_backend: type["AttentionBackend"],
    ) -> None: ...

    def set_host_xfer_buffer_ops(self, copy_operation: "CopyBlocksOp") -> None: ...

    def get_handshake_metadata(self) -> "KVConnectorHandshakeMetadata | None": ...
    def set_xfer_handshake_metadata(
        self,
        metadata: dict[int, "KVConnectorHandshakeMetadata"],
    ) -> None: ...

    def get_num_new_matched_tokens(
        self,
        request: "Request",
        num_computed_tokens: int,
    ) -> tuple[int | None, bool]: ...

    def update_state_after_alloc(
        self,
        request: "Request",
        blocks: "KVCacheBlocks",
        num_external_tokens: int,
    ) -> None: ...

    def build_connector_meta(
        self,
        scheduler_output: "SchedulerOutput",
    ) -> "KVConnectorMetadata": ...

    def build_connector_worker_meta(self) -> "KVConnectorWorkerMetadata | None": ...

    def update_connector_output(self, connector_output: "KVConnectorOutput") -> None: ...

    def handle_preemptions(self, preempted_req_ids: set[str]) -> None: ...

    def start_load_kv(
        self,
        forward_context: "ForwardContext",
        **kwargs: Any,
    ) -> None: ...

    def wait_for_layer_load(self, layer_name: str) -> None: ...

    def save_kv_layer(
        self,
        layer_name: str,
        kv_layer: torch.Tensor,
        attn_metadata: "AttentionMetadata",
        **kwargs: Any,
    ) -> None: ...

    def wait_for_save(self) -> None: ...

    def request_finished(
        self,
        request: "Request",
        block_ids: list[int],
    ) -> tuple[bool, dict[str, Any] | None]: ...

    def get_finished(
        self,
        finished_req_ids: set[str],
    ) -> tuple[set[str] | None, set[str] | None]: ...

    def get_block_ids_with_load_errors(self) -> set[int]: ...

    def take_events(self) -> Iterable["KVCacheEvent"]: ...

    def get_kv_connector_stats(self) -> "KVConnectorStats | None": ...

    def shutdown(self) -> None: ...
```

### 2.3 MVP 中哪些方法必须有真实逻辑，哪些可先 No-op

#### 必须有真实逻辑
- `get_num_new_matched_tokens`
- `update_state_after_alloc`
- `build_connector_meta`
- `start_load_kv`
- `wait_for_layer_load`
- `save_kv_layer`
- `wait_for_save`
- `request_finished`
- `get_finished`
- `get_block_ids_with_load_errors`
- `shutdown`
- `requires_piecewise_for_cudagraph`
- `get_required_kvcache_layout`

#### 可以先做最小实现 / no-op，但接口必须存在
- `build_connector_worker_meta`
- `update_connector_output`
- `take_events`
- `get_kv_connector_stats`
- `build_kv_connector_stats`
- `build_prom_metrics`
- `handle_preemptions`
- `register_cross_layers_kv_cache`
- `set_host_xfer_buffer_ops`
- `get_handshake_metadata`
- `set_xfer_handshake_metadata`

### 2.4 `requires_piecewise_for_cudagraph` 的强制规则
如果 connector 开启了 **异步 layer-wise load/save**，必须让：
```python
@classmethod
def requires_piecewise_for_cudagraph(cls, extra_config: dict[str, Any]) -> bool:
    return bool(extra_config.get("enable_async_load") or extra_config.get("enable_async_save"))
```

否则在 CUDA graph replay 下可能出现同步缺失与数据竞争。  
如果 async 功能关闭，则可以返回 `False`。

### 2.5 `KVTransferConfig` 中本项目必须支持的字段
项目必须支持并正确解析：

```python
KVTransferConfig(
    kv_connector: str | None,
    engine_id: str | None,
    kv_buffer_device: str,
    kv_buffer_size: float,
    kv_role: Literal["kv_producer", "kv_consumer", "kv_both"] | None,
    kv_rank: int | None,
    kv_parallel_size: int,
    kv_ip: str,
    kv_port: int,
    kv_connector_extra_config: dict[str, Any],
    kv_connector_module_path: str | None,
    enable_permute_local_kv: bool,
    kv_load_failure_policy: Literal["recompute", "fail"],
)
```

本项目必须实际用到：

- `kv_connector`
- `kv_role`
- `kv_rank`
- `kv_parallel_size`
- `kv_connector_module_path`
- `kv_connector_extra_config`
- `kv_load_failure_policy`

---

## 3. vLLM KV cache 数据结构：必须按真实结构实现，不允许继续“占位模拟”

### 3.1 `KVCacheBlocks`
vLLM V1 中 `KVCacheBlocks` 是调度器与 KVCacheManager 间的接口。实现时必须理解：

```python
@dataclass
class KVCacheBlocks:
    blocks: tuple[Sequence[KVCacheBlock], ...]
```

含义：

- 外层 tuple：KV cache groups
- 内层 sequence：该 group 下的 block 列表
- `blocks[i][j]` 表示第 i 个 kv_cache_group 中第 j 个 block
- `get_block_ids()` 会返回 `tuple[list[int], ...]`

**实现要求：**
1. `update_state_after_alloc()` 必须把 `KVCacheBlocks` 转换成你自己的 block 保存/加载计划。
2. 不能把 `block_ids` 当成“单层单数组”；必须保留 group 概念。
3. MVP 若先只支持单一 group，也必须在代码层保留 group-aware 结构，不得写死为单 list。

### 3.2 `ForwardContext`
vLLM 中 `ForwardContext` 关键字段如下：

```python
@dataclass
class ForwardContext:
    no_compile_layers: dict[str, Any]
    attn_metadata: dict[str, AttentionMetadata] | list[dict[str, AttentionMetadata]]
    slot_mapping: dict[str, torch.Tensor] | list[dict[str, torch.Tensor]]
    virtual_engine: int
    dp_metadata: DPMetadata | None = None
    cudagraph_runtime_mode: CUDAGraphMode = CUDAGraphMode.NONE
    batch_descriptor: BatchDescriptor | None = None
    ubatch_slices: UBatchSlices | None = None
    skip_compiled: bool = False
```

**实现要求：**
1. `start_load_kv()` 必须从 `forward_context.attn_metadata` 和 `forward_context.slot_mapping` 读取当前 step 对每层的注入位置。
2. `slot_mapping` 的 key 是 layer_name，不是 request_id。
3. 必须支持按 layer 读取 `slot_mapping[layer_name]`。
4. 若 `ForwardContext` 为 DBO/microbatch list 形式，MVP 可暂不支持，但必须明确报错，而不是 silent wrong result。

### 3.3 paged KV buffer / `kv_layer` 的真实布局要求
不能再把 KV 当成“任意 tensor blob”处理。MVP 必须按 vLLM 真实布局做后端检测与提取/注入。

已知官方示例中至少有以下几种情况：

#### 非 MLA 通用路径
目标层 tensor 近似形状：
```python
[2, num_pages, page_size, ...]
```
其中：
- 第 0 维通常区分 K / V
- `page_size == block_size_tokens`

源 tensor提取后近似形状：
```python
[2, num_tokens, ...]
```

#### MLA 路径
目标层 tensor 近似形状：
```python
[num_pages, page_size, ...]
```
源 tensor近似形状：
```python
[num_tokens, ...]
```

#### TritonAttentionMetadata 路径
官方示例用：
```python
block_idxs = slot_mapping // block_size
offsets = slot_mapping % block_size
dst_kv_cache_layer[block_idxs, :, offsets] = src_kv_cache
```

### 3.4 `block_codec.py` 的硬要求
`kvpilot/integrations/vllm/block_codec.py` 必须重写为真实实现，不再允许“遇到未知布局就大面积 fail-open”。

#### MVP 必须支持
- 单实例 prefix reuse
- 1P1D
- decoder-only 模型
- 非 MLA 主流路径
- 至少一个常见 attention backend
- layer_name -> slot_mapping 的精确注入
- block 提取 / 注入正确性验证

#### MVP 可暂不支持（但必须显式 feature flag）
- MLA
- 多 microbatch DBO
- cross-layer unified kv block
- multi-node high-parallel transport
- exotic backend

#### 编解码必须输出的 metadata
每个 block 必须记录：
- `layout_version`
- `backend_type`
- `dtype`
- `shape`
- `layer_name`
- `block_id`
- `num_tokens`
- `token_start`
- `token_end`
- `checksum`
- `model_fingerprint`

#### 必须提供的函数
```python
def detect_kv_layout(kv_layer: torch.Tensor, attn_metadata: Any) -> "KVLayoutInfo": ...
def extract_blocks_from_layer(...) -> list["EncodedBlock"]: ...
def inject_blocks_into_layer(...) -> "InjectionReport": ...
def serialize_block_tensor(t: torch.Tensor, compression: str = "none") -> bytes: ...
def deserialize_block_tensor(buf: bytes, dtype: str, shape: list[int], compression: str = "none") -> torch.Tensor: ...
def compute_block_checksum(buf: bytes) -> str: ...
```

### 3.5 `get_required_kvcache_layout`
MVP 先返回 `None`，除非你确认目标后端必须要求固定布局（如 `HND` 或 `NHD`）。  
要求：

- 先实现真实 layout 检测
- 如果某模型/后端必须强约束布局，再覆盖 `get_required_kvcache_layout`
- 不要在不了解实际 layout 时瞎填字符串

---

## 4. 模式定义：必须支持的两种运行模式

## 4.1 模式 A：单实例 Prefix Reuse
### 目标
- 同一个 vLLM 实例兼任 producer + consumer
- 第一次请求：miss，正常 prefill，结束后把 prefix 对应 block 远端保存
- 第二次相同前缀请求：在 scheduler 侧探测命中，worker 侧加载 block，减少 prefill 计算

### 必须完成的闭环
1. 请求进入 scheduler
2. `get_num_new_matched_tokens()` 根据 request_key / prefix_key / namespace 探测远端前缀命中
3. vLLM 分配外部 token 对应 blocks
4. `update_state_after_alloc()` 记录 load plan
5. `build_connector_meta()` 把本 step 需要 load/save 的 request 元信息绑定到 engine step
6. `start_load_kv()` 在 forward 前启动加载
7. `wait_for_layer_load(layer_name)` 在 attention 层真正使用前确认该层可用
8. 本次 forward 结束后，新生成的 prefix blocks 在 `save_kv_layer()` / `wait_for_save()` 中写远端
9. `request_finished()` / `get_finished()` 处理异步完成与回收

## 4.2 模式 B：1P1D Prefill / Decode Disaggregation
### 目标
- prefill vLLM 负责计算并远端保存 blocks
- decode vLLM 负责从远端拉取 blocks 并继续 decode
- 只要求单机双进程 / 单节点 MVP，不要求多机

### 必须完成的闭环
1. Prefill 侧 `kv_role=kv_producer`
2. Decode 侧 `kv_role=kv_consumer`
3. 两侧 namespace / model_fingerprint 完全一致
4. Prefill 结束后远端已有完整 blocks
5. Decode 侧 `get_num_new_matched_tokens()` 能看到远端命中
6. Decode 侧 `start_load_kv()` 拉取 block 并注入 paged KV
7. decode 成功继续生成，输出正确

---

## 5. 当前仓库到目标系统的差距（模块化总结）

### 5.1 已有模块
- `kvpilot/controller/`
- `kvpilot/datanode/`
- `kvpilot/sdk/`
- `kvpilot/common/`
- `kvpilot/benchmark/`
- `kvpilot/integrations/vllm/`（骨架已存在）
- `configs/vllm/`（基础配置已存在）
- `scripts/run_local_cluster_vllm.sh`

### 5.2 关键差距
#### 差距 A：真实 layout 仍未打通
当前 `block_codec.py` 仍是半占位实现。  
这是从“研究原型”迈向“真实系统”的第一关键缺口。

#### 差距 B：scheduler/worker 生命周期虽有骨架，但未按真实 vLLM 行为验收
也就是：
- 什么时候 probe
- 什么时候 alloc
- 什么时候 bind metadata
- 什么时候 load
- 什么时候 layer wait
- 什么时候 save
- 什么时候 finish / free
目前还没有真实闭环验证。

#### 差距 C：缺少真实 smoke / e2e / bench
没有这些，不能证明系统真能跑。

#### 差距 D：缺少版本钉扎与兼容层
vLLM 接口变化快，不钉版本就容易烂掉。

#### 差距 E：缺少可执行脚本与工具
现在还缺单实例、prefill、decode、prefix bench、pd bench、smoke 等脚本。

---

## 6. 实施原则

1. **不从头重写**
   - 必须复用当前 controller / datanode / sdk / metrics / configs
2. **MVP 先支持最小真实路径**
   - 先做非 MLA、decoder-only、单实例和 1P1D
3. **先打通正确性，再做性能**
4. **所有失败都软失败**
   - 远端 miss / 超时 / checksum mismatch / partial hit / connector bug 都不能把 vLLM 服务打挂
5. **代码中显式区分**
   - `MVP supported`
   - `unsupported but planned`
   - `not in scope`

---

## 7. 模块化开发方案（文件级任务清单）

## 7.1 模块 A：vLLM 版本与兼容层

### 新增文件
- `kvpilot/integrations/vllm/versioning.py`

### 职责
- 检查当前导入的 vLLM 版本
- 提供 `assert_supported_vllm_version()`
- 提供 `SUPPORTED_VLLM_VERSION = "0.18.0"`

### 必须实现
```python
def assert_supported_vllm_version(strict: bool = True) -> None: ...
def get_vllm_runtime_info() -> dict[str, str]: ...
```

### 验收
- 非 0.18.0 时启动 connector 直接报明确错误
- 错误信息包含当前版本、目标版本、解决方法

---

## 7.2 模块 B：模型画像与命名空间绑定

### 需修改/新增
- `kvpilot/common/models.py`
- `kvpilot/common/config.py`
- `kvpilot/integrations/vllm/profile.py`

### 必须新增模型
#### `ModelProfile`
字段：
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

#### `BlockKey`
字段：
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
- `kv_group_id`

#### `BlockMeta`
字段：
- `block_key`
- `num_tokens`
- `dtype`
- `shape`
- `layout_version`
- `backend_type`
- `checksum`
- `created_at_ms`
- `expire_at_ms`
- `source_role`

### 规则
- `model_fingerprint` 必须稳定
- namespace 必须强绑定 `model_fingerprint`
- block_size / dtype / num_layers / kv heads 一旦变，namespace 必须变化

### 验收
- 同模型同配置 fingerprint 不变
- block size 或 dtype 变化时 fingerprint 一定变化

---

## 7.3 模块 C：请求键与 block 键映射

### 需修改/新增
- `kvpilot/integrations/vllm/keys.py`

### 必须实现
```python
def compute_request_key(token_ids: list[int], *, prefix_only: bool = False) -> str: ...
def build_request_prefix_key(token_ids: list[int], block_size: int) -> str: ...
def build_block_keys_for_layer(
    *,
    tenant: str,
    namespace: str,
    model_fingerprint: str,
    request_key: str,
    layer_name: str,
    block_ids: list[int],
    block_size_tokens: int,
    token_start_offset: int,
    kv_group_id: int,
    is_prefill: bool,
) -> list[BlockKey]: ...
```

### 规则
- `request_key` 必须基于真实 token ids，不允许用原始字符串
- 相同 token 序列得到相同 key
- 前缀长度与 block 边界必须一致
- 单实例模式与 1P1D 模式必须使用同一套 key 规则

### 验收
- 相同 prompt 多次请求 key 完全一致
- 同 prompt 但 block size 不同，block key 必须不同

---

## 7.4 模块 D：真实 block 编解码（本项目最关键模块）

### 需重写
- `kvpilot/integrations/vllm/block_codec.py`

### 必须支持的输入
- `kv_layer: torch.Tensor`
- `attn_metadata`
- `slot_mapping`
- `layer_name`
- `block_size_tokens`
- `kv_group_id`

### 必须支持的行为
1. 从真实 paged KV layer 中提取被本次请求实际覆盖的 block
2. 将远端取回的 block 准确注入到 paged KV layer
3. 不覆盖不属于当前请求的 slot
4. 支持按 `slot_mapping` 注入
5. 支持 checksum 校验
6. 支持 `compression = none|zstd`

### 设计要求
- 不允许用“整层直接存取”代替 block 级逻辑
- 不允许无视 `slot_mapping`
- 不允许假定所有模型 layout 完全一样
- 必须有 layout detection
- 必须有 unit tests 覆盖不同 shape path

### 输出数据结构建议
```python
@dataclass
class KVLayoutInfo:
    backend_type: str
    is_mla: bool
    kv_rank: int
    page_size: int
    block_size_tokens: int
    layout_version: str
```

```python
@dataclass
class EncodedBlock:
    key: BlockKey
    meta: BlockMeta
    payload: bytes
```

```python
@dataclass
class InjectionReport:
    loaded_blocks: int
    loaded_tokens: int
    missing_blocks: list[BlockKey]
    checksum_failed_blocks: list[BlockKey]
```

### MVP 约束
- 先支持非 MLA decoder-only 模型
- 若模型不在支持列表，必须显式报 `UnsupportedKVLayoutError`
- 不允许静默 fallback 成“什么都不做”

### 验收
- round-trip：extract -> serialize -> deserialize -> inject 后数值一致
- 随机 block 样本做 `torch.allclose`
- 真实 vLLM smoke test 中第二次相同 prompt 产生远端命中

---

## 7.5 模块 E：transport 传输层

### 需增强
- `kvpilot/integrations/vllm/transport.py`
- `kvpilot/sdk/client.py`
- `kvpilot/sdk/errors.py`
- `kvpilot/sdk/router.py`

### 目标
给 connector 提供一个**面向请求 / 面向层 / 面向 block** 的高层传输 API。

### 必须实现
```python
class BlockTransport:
    def probe_request_prefix(...) -> "ProbeResult": ...
    def fetch_blocks_for_request(...) -> "FetchResult": ...
    def store_blocks_for_request(...) -> "StoreResult": ...
    def cleanup_request_prefix(...) -> None: ...
```

### `ProbeResult` 必须包含
- 命中的最大连续 prefix tokens
- 命中的 block 数
- 每层命中情况
- partial hit 报告
- 对应 datanode 分布情况

### 路由规则
默认仍使用一致性哈希，但要增加：
- 同一 request 尽量聚合到少量 datanode
- 最少先保证稳定映射

### 错误类型
必须新增：
- `RemoteBlockMissError`
- `RemotePartialHitError`
- `RemoteValidationError`
- `RemoteLoadTimeoutError`
- `RemoteSaveTimeoutError`
- `UnsupportedKVLayoutError`

### 验收
- 支持批量 `put/get/head`
- 支持 timeout / retry / checksum mismatch
- 支持部分命中返回而不是整批失败

---

## 7.6 模块 F：DataNode block 服务增强

### 需修改
- `kvpilot/datanode/api.py`
- `kvpilot/datanode/store.py`
- `kvpilot/datanode/index.py`
- `kvpilot/datanode/manifest.py`
- `kvpilot/datanode/namespace.py`
- `kvpilot/datanode/capacity.py`

### 必须提供的 API
- `POST /v1/blocks/put-batch`
- `POST /v1/blocks/get-batch`
- `POST /v1/blocks/head-batch`
- `DELETE /v1/blocks/delete-prefix`
- `GET /v1/blocks/stats`

### 行为要求
#### `put-batch`
- 输入多个 block
- 返回成功数 / admission 拒绝数 / validation 失败数 / eviction 触发数

#### `get-batch`
- 输入多个 `BlockKey`
- 返回 hits / misses / payloads / metas
- 返回顺序必须与输入一致
- 支持部分命中

#### `head-batch`
- 只查 metadata
- 用于 scheduler 侧 probe

#### `delete-prefix`
- 按 namespace + request_key 前缀删除
- 用于清理与模型升级

### 存储要求
- 保留现有单 KV API
- 复用 segment log / index / manifest
- block 维度必须可恢复
- 必须校验 `model_fingerprint`

### 验收
- 批量写入后重启 datanode 仍可恢复
- head / get / delete-prefix 行为一致
- stats 可给出 block 数 / 字节数 / 层分布

---

## 7.7 模块 G：Connector 状态机

### 需增强
- `kvpilot/integrations/vllm/state.py`
- `kvpilot/integrations/vllm/metadata.py`
- `kvpilot/integrations/vllm/fallback.py`

### 需要维护的状态
#### `ConnectorRequestState`
至少包含：
- `request_id`
- `request_key`
- `namespace`
- `model_fingerprint`
- `mode` (`prefix_reuse` / `pd_disagg`)
- `role`
- `num_local_tokens`
- `num_external_tokens`
- `kv_group_to_block_ids`
- `per_layer_load_plan`
- `per_layer_save_plan`
- `load_status`
- `save_status`
- `fallback_reason`
- `load_error_block_ids`

### 必须实现的状态机事件
1. `probe_started`
2. `probe_finished`
3. `alloc_done`
4. `load_started`
5. `layer_loaded`
6. `load_failed`
7. `save_started`
8. `layer_saved`
9. `save_failed`
10. `request_finished`
11. `async_finished`
12. `cleaned_up`

### fallback 规则
必须支持三种策略：
- `fail_open_all`
- `fail_open_partial`
- `fail_closed`

MVP 默认：
- 单实例 prefix reuse：`fail_open_partial`
- 1P1D：`fail_open_all`
- benchmark 校验脚本可打开 `fail_closed`

### 验收
- 任何一步失败都能给出明确状态
- 不允许 state 悬挂导致内存泄漏

---

## 7.8 模块 H：RybkKVConnector 主实现

### 需重写/完善
- `kvpilot/integrations/vllm/connector.py`
- `kvpilot/integrations/vllm/factory.py`

### 主实现要求

#### `__init__`
- 做版本检查
- 解析 `KVTransferConfig`
- 初始化 transport / state manager / profile resolver / metrics
- 记录 `role` 和 `mode`

#### `get_num_new_matched_tokens`
- 基于 request token ids 与 block 边界做 prefix probe
- 返回：
  - `num_matched_tokens | None`
  - `is_async`
- 若 probe 尚未完成，可返回 `(None, True/False)`，但必须有清晰状态机

#### `update_state_after_alloc`
- 把 `KVCacheBlocks` 转成 internal plan
- 保留 kv group / layer / block 映射关系
- 记录哪些 tokens 来自 external cache

#### `build_connector_meta`
- 构建本 step 对应 metadata
- 严禁修改 `scheduler_output`
- 调用后清理上一步临时状态

#### `start_load_kv`
- 从 `forward_context` 读 `attn_metadata` 和 `slot_mapping`
- 启动本 step 的 block fetch
- 需要支持同步与异步两种模式

#### `wait_for_layer_load`
- 如果 async load 开启，则在该层真正使用前等待
- 如果 sync load，则保证幂等

#### `save_kv_layer`
- 从真实 `kv_layer` 提取本请求相关 blocks
- 调 transport 存远端
- 支持按层边算边存

#### `wait_for_save`
- 确保 forward 结束前不会发生 paged KV 覆盖

#### `request_finished`
- 决定块是否立即释放
- 如果有异步 save，返回 `(True, kv_transfer_params)` 并让 `get_finished` 后续通知

#### `get_finished`
- 报告哪些请求的异步 save/load 已完成

#### `get_block_ids_with_load_errors`
- 返回失败 block ids，供 vLLM 恢复逻辑使用

### 额外要求
- connector 必须支持 `kv_producer` / `kv_consumer` / `kv_both`
- connector 必须支持 `prefix_reuse` / `pd_disagg`
- connector 必须有清晰日志
- connector 不允许吞掉异常后 silent success

### 验收
- 单实例模式真实命中
- 1P1D 模式 decode 成功接续
- load 失败能正确 fallback 或 recompute

---

## 7.9 模块 I：metrics 与观测

### 需修改
- `kvpilot/common/metrics.py`

### 必须新增指标
- `kvpilot_vllm_connector_load_requests_total`
- `kvpilot_vllm_connector_save_requests_total`
- `kvpilot_vllm_connector_load_blocks_total`
- `kvpilot_vllm_connector_save_blocks_total`
- `kvpilot_vllm_connector_partial_hit_total`
- `kvpilot_vllm_connector_fallback_total`
- `kvpilot_vllm_connector_load_latency_seconds`
- `kvpilot_vllm_connector_save_latency_seconds`
- `kvpilot_vllm_connector_inflight_loads`
- `kvpilot_vllm_connector_inflight_saves`
- `kvpilot_vllm_ttft_seconds`
- `kvpilot_vllm_tpot_seconds`
- `kvpilot_vllm_block_hit_ratio`
- `kvpilot_vllm_token_hit_ratio`
- `kvpilot_vllm_remote_bytes_read_total`
- `kvpilot_vllm_remote_bytes_written_total`

### 标签至少包含
- `model`
- `namespace`
- `role`
- `mode`

### 验收
- prefix reuse 和 1P1D 两条路径都有指标
- benchmark 输出包含这些指标

---

## 7.10 模块 J：脚本与配置

### 必须新增脚本
- `scripts/run_vllm_single_remote.sh`
- `scripts/run_vllm_prefill.sh`
- `scripts/run_vllm_decode.sh`
- `scripts/bench_vllm_prefix_reuse.sh`
- `scripts/bench_vllm_pd.sh`
- `scripts/smoke_vllm_integration.sh`

### 必须新增/完善配置
- `configs/vllm/connector.yaml`
- `configs/vllm/prefix_reuse.yaml`
- `configs/vllm/prefill.yaml`
- `configs/vllm/decode.yaml`
- `configs/vllm/models/qwen2_5_7b_instruct.yaml`
- `configs/vllm/models/llama3_8b_instruct.yaml`

### 配置内容必须包含
- `mode`
- `tenant`
- `namespace_template`
- `fail_open_policy`
- `enable_async_load`
- `enable_async_save`
- `compression`
- `timeout_ms`
- `retry_count`
- `batch_get_max_blocks`
- `batch_put_max_blocks`
- `target_vllm_version`

### 运行方式要求
必须支持像下面这样通过 `kv_connector_module_path` 启动：

```python
from vllm import LLM
from vllm.config import KVTransferConfig

ktc = KVTransferConfig(
    kv_connector="RybkKVConnector",
    kv_role="kv_both",
    kv_connector_module_path="kvpilot.integrations.vllm.connector",
    kv_connector_extra_config={
        "mode": "prefix_reuse",
        "tenant": "default",
        "namespace_template": "{model_name}:{model_fingerprint}",
        "enable_async_load": True,
        "enable_async_save": True,
        "compression": "none",
        "fail_open_policy": "fail_open_partial",
    },
)
```

### 验收
- 脚本可直接拉起服务
- 脚本输出中能看到 connector 初始化日志
- 单实例脚本与 1P1D 脚本都能跑通

---

## 7.11 模块 K：测试体系（必须完整）

### 必须新增测试
#### 单元测试
- `tests/test_vllm_versioning.py`
- `tests/test_block_codec_roundtrip.py`
- `tests/test_block_codec_layout_detection.py`
- `tests/test_transport_probe.py`
- `tests/test_connector_state_machine.py`

#### 集成测试
- `tests/test_vllm_connector_mocked.py`
- `tests/test_vllm_prefix_reuse_smoke.py`
- `tests/test_vllm_pd_smoke.py`
- `tests/test_vllm_load_failure_recovery.py`

#### 端到端测试
- 启真实 vLLM + rybkkv cluster
- 首次请求 miss
- 第二次请求 hit
- decode 侧能接续输出
- load 失败时结果与 baseline 一致或按策略回退

### 必须覆盖的 failure cases
- 远端 block miss
- 部分命中
- checksum mismatch
- datanode timeout
- namespace mismatch
- model fingerprint mismatch
- unsupported layout
- async save 尚未完成时请求结束
- preemption

### 验收
- `pytest -q` 可跑
- smoke script 成功退出
- failure recovery test 可重复

---

## 7.12 模块 L：benchmark 与实验输出

### 需完善
- `kvpilot/integrations/vllm/bench.py`
- `scripts/bench_vllm_prefix_reuse.sh`
- `scripts/bench_vllm_pd.sh`

### benchmark 必须输出
- TTFT
- TPOT / per-token latency
- throughput
- remote block hit ratio
- remote token hit ratio
- save latency p50/p95
- load latency p50/p95
- remote bytes read/written
- fallback 次数
- checksum failure 次数
- GPU 显存节省估算（可粗估）

### 至少跑以下 workload
1. 相同 system prompt + 不同 user suffix
2. 完全重复 prompt
3. 部分共享前缀 prompt
4. 1P1D：prefill 输出后 decode 接续
5. 故障注入：模拟 load failure

### 输出格式
- JSON
- CSV
- 控制台摘要

### 验收
- benchmark 脚本一键可跑
- 输出结果可直接用于论文作图

---

## 8. 开发顺序（必须按此顺序推进）

### 第 1 阶段：把真实接口钉死
完成：
- 模块 A：版本与兼容层
- 模块 B：profile / namespace
- 模块 C：keys
- 模块 J：基础配置

**目标：** 先让所有“外部契约”稳定，不要边做边变。

### 第 2 阶段：打穿真实 block_codec
完成：
- 模块 D：真实 layout 检测
- 模块 D：extract / inject / serialize / checksum
- 单元测试

**目标：** 这是全项目最关键的一步。没打通这一步，其他工作都没有意义。

### 第 3 阶段：打穿 connector 主链路
完成：
- 模块 E：transport
- 模块 F：datanode block service 完善
- 模块 G：state machine
- 模块 H：connector 主实现

**目标：** 单实例 prefix reuse 闭环

### 第 4 阶段：打穿 1P1D
完成：
- `kv_role=kv_producer/kv_consumer`
- prefill / decode 脚本
- handshake / metadata / load-save 完整链路

**目标：** decode 侧真实接续

### 第 5 阶段：测试与 benchmark
完成：
- 模块 K
- 模块 L

**目标：** 出真实实验结果

---

## 9. 最小可行版本（MVP）定义

MVP 必须满足以下全部条件，才算完成：

1. **版本钉扎**
   - 只支持 vLLM 0.18.0，运行时强校验

2. **真实模型**
   - 至少支持 1 个真实 decoder-only 模型
   - 推荐优先：Qwen2.5-7B-Instruct 或 Llama3-8B-Instruct

3. **真实 save/load**
   - 能从真实 `kv_layer` 提取 block
   - 能把远端 block 注入真实 paged KV buffer

4. **Prefix reuse**
   - 第二次相同前缀请求能命中并降低 prefill 成本

5. **1P1D**
   - prefill 和 decode 两个 vLLM 实例可通过 rybkkv 远端 block 成功接续

6. **回退**
   - load failure 不导致服务崩溃
   - 至少支持 fail-open + recompute

7. **指标**
   - 能输出 TTFT / TPOT / block hit / token hit / load save latency / bytes

---

## 10. 明确禁止的实现方式

以下实现方式禁止采用：

1. **禁止继续把真实 `block_codec.py` 写成大面积 placeholder**
2. **禁止忽略 `slot_mapping` 做整层粗暴覆盖**
3. **禁止只做 mock test 就宣称“真实接入完成”**
4. **禁止为了省事直接 patch 大量 vLLM core 代码**
5. **禁止把 namespace / model fingerprint 做弱校验**
6. **禁止 silent fallback**
   - 必须记录 fallback 原因和指标
7. **禁止只支持字符串 prompt key，不支持 token 级 key**
8. **禁止只支持单层 block，不考虑 kv group / layer 维度**
9. **禁止不钉版本直接追 vLLM main**

---

## 11. Definition of Done（DoD）

当且仅当以下全部成立时，本项目视为“达到目标”：

### DoD-1：接口正确
- `RybkKVConnector` 可通过 `kv_connector_module_path` 被 vLLM 动态加载
- connector 初始化无版本/签名错误

### DoD-2：真实 KV 正确
- extract -> store -> load -> inject 后数值正确
- round-trip 单元测试通过
- 真实请求第二次命中成功

### DoD-3：prefix reuse 成功
- 单实例模式下重复 prompt 出现远端命中
- TTFT 或 prefill cost 可观测下降

### DoD-4：1P1D 成功
- prefill 实例保存
- decode 实例加载
- decode 正常继续输出

### DoD-5：failure recovery 成功
- block miss / timeout / checksum failure 不导致整体崩溃
- fallback 路径可用

### DoD-6：benchmark 成功
- 一键脚本可跑
- 输出 JSON/CSV
- 指标完整

---

## 12. 交付物清单

实现完成后必须提交以下内容：

### 代码
- 完整实现的 `kvpilot/integrations/vllm/`
- 完整的 block codec
- 完整的 DataNode / SDK block 支持
- 完整的 scripts / configs / tests

### 文档
- 更新后的仓库 `README.md`
- `docs/VLLM_INTEGRATION.md`
- `docs/EXPERIMENTS_VLLM.md`
- `docs/FAILURE_RECOVERY.md`

### 脚本
- `smoke_vllm_integration.sh`
- `bench_vllm_prefix_reuse.sh`
- `bench_vllm_pd.sh`

### 结果
- smoke test 输出样例
- benchmark 输出样例
- 一个最小实验结果 JSON

---

## 13. 给 vibecoding 的最后指令

你不是在做一个新项目。  
你是在 **现有 rybkkv 项目上，补齐真实 vLLM 集成最后一段链路**。

工作优先级必须是：

1. **真实 block 编解码**
2. **真实 connector 生命周期**
3. **真实 smoke test**
4. **真实 benchmark**
5. **性能优化**

只要上面 1~4 没完成，就不要把时间花在高级优化、K8s、RDMA、多副本一致性等非关键事项上。

---

## 14. 参考规范（实现时必须查阅）

### rybkkv 当前仓库
- `VLLM_INTEGRATION_COMPLETION_REPORT.md`
- `rybkkv_vllm_integration_README.md`
- `scripts/run_local_cluster_vllm.sh`
- `configs/vllm/*`

### vLLM 官方
- `KVConnectorBase_V1`
- `KVTransferConfig`
- `KVConnectorFactory`
- `KVCacheBlocks`
- `ForwardContext`
- `ExampleConnector`
- `LMCacheConnectorV1`
- `FlexKVConnectorV1`
- `kv load failure recovery` example

### 实现建议
先对照 `ExampleConnector` 做真实 layout 级联调，再参考 `LMCacheConnectorV1` 和 `FlexKVConnectorV1` 的集成思路，不要直接照搬其内部实现。

---
