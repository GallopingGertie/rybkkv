# KVPilot - Remote KVCache Prototype 快速开始

## 系统概述

KVPilot 是一个用于 LLM 推理的远程分层 KVCache 原型系统，实现了以下核心功能：

- **两级缓存架构**: L1 本地内存缓存 + L2 远程磁盘缓存
- **多种策略**: FIFO、LRU、CLOCK-FIFO 驱逐策略，FIFO+Ghost 准入策略
- **一致性哈希路由**: 直接客户端到数据节点路由
- **离线预填充**: 支持热键预填充
- **完整的基准测试**: 可复现的实验场景

## 安装步骤

### 1. 安装依赖

```bash
# 方法 1: 使用 pip (推荐)
pip3 install --user fastapi uvicorn httpx pydantic orjson msgpack xxhash \
  sortedcontainers prometheus-client typer pyyaml numpy pandas matplotlib \
  pytest pytest-asyncio

# 方法 2: 使用项目安装 (如果有权限)
pip3 install -e ".[dev]"
```

### 2. 验证安装

```bash
python3 verify_system.py
```

应该看到所有核心组件通过验证的消息。

## 快速开始

### 启动集群

打开终端，运行：

```bash
./scripts/run_local_cluster.sh
```

这将启动：
- 1 个 Controller (端口 18080)
- 3 个 Datanode (端口 18081-18083)

保持此终端运行。

### 运行 Demo

打开新终端，运行：

```bash
# Demo 1: 预填充和查询
./scripts/demo_prefill_and_query.sh

# Demo 2: 运行所有基准测试场景
./scripts/bench_all.sh
```

### 查看结果

基准测试结果保存在 `./results/` 目录，包括：
- `summary.json`: 汇总指标
- `request_samples.csv`: 请求详情
- `config.snapshot.yaml`: 配置快照

## 核心组件

### Controller (kvpilot/controller/)
- 维护集群拓扑和一致性哈希环
- 提供 Ring API 供客户端查询路由信息

### DataNode (kvpilot/datanode/)
- 存储 KV 数据的主要节点
- 使用 Segment Log + Index + Manifest 架构
- 支持 TTL、容量管理、准入/驱逐策略

### SDK (kvpilot/sdk/)
- 客户端 SDK，包含 L1 本地缓存
- 自动路由到正确的 DataNode
- 支持 get_or_compute 模式

### Benchmark (kvpilot/benchmark/)
- 工作负载生成器 (Zipf, Uniform)
- 场景运行器 (no_cache, remote_only, local_and_remote)
- 指标收集和可视化

## 命令行工具

### 集群管理

```bash
# 启动 Controller
python3 -m kvpilot.tools.cluster start-controller --config configs/cluster.dev.yaml

# 启动 DataNode
python3 -m kvpilot.tools.cluster start-datanode --config configs/cluster.dev.yaml --node-id node1
```

### 预填充

```bash
python3 -m kvpilot.tools.prefill run \
  --cluster configs/cluster.dev.yaml \
  --namespace default:model1:v1:default \
  --num-keys 10000 \
  --prefill-fraction 0.30 \
  --value-size 262144 \
  --model-size-tag 32b
```

### 命名空间管理

```bash
# 创建命名空间
python3 -m kvpilot.tools.namespace create \
  --tenant t1 --model modelA --version v1

# 列出命名空间
python3 -m kvpilot.tools.namespace list

# 删除命名空间
python3 -m kvpilot.tools.namespace delete \
  --tenant t1 --model modelA --version v1
```

### 存储检查

```bash
# 查看 DataNode 统计
python3 -m kvpilot.tools.inspect_store stats --node-id node1
```

## 实验场景

系统支持以下基准测试场景：

### Scenario A: no_cache
- 无缓存基线，所有请求都重新计算

### Scenario B: remote_only
- 仅使用远程缓存

### Scenario C: local_and_remote
- 使用 L1 + L2 两级缓存

### Scenario D: FIFO vs FIFO+Ghost
- 比较不同准入策略的写入量和命中率

### Scenario E: FIFO vs LRU vs CLOCK-FIFO
- 比较不同驱逐策略的性能

## 配置文件

### configs/cluster.dev.yaml
集群配置，包括：
- Controller 和 DataNode 地址
- 容量限制
- SDK 参数

### configs/policy.*.yaml
策略配置：
- `policy.fifo.yaml`: FIFO 准入和驱逐
- `policy.fifo_ghost.yaml`: FIFO+Ghost 准入
- `policy.clock_fifo.yaml`: CLOCK-FIFO 驱逐

### configs/workload.default.yaml
工作负载配置：
- 请求数量
- 并发度
- Zipf 参数
- 值大小

## 关键指标

系统跟踪以下指标：

- **Hit Rate**: 本地/远程/总命中率
- **Latency**: P50/P95/P99 延迟
- **Throughput**: 每秒请求数
- **Write Amplification**: 写放大比率
- **Compute Savings**: 计算节省比率

## 故障排查

### 端口占用
```bash
# 检查端口
lsof -i :18080
lsof -i :18081

# 清理进程
pkill -f "kvpilot.controller.app"
pkill -f "kvpilot.datanode.app"
```

### 查看日志
Controller 和 DataNode 的日志会输出到控制台。

### 清理数据
```bash
rm -rf ./data/
rm -rf ./results/
```

## API 文档

### Controller APIs

- `GET /health` - 健康检查
- `GET /ring` - 获取哈希环信息
- `GET /namespaces` - 列出命名空间
- `POST /namespaces` - 创建命名空间
- `DELETE /namespaces/{ns}` - 删除命名空间

### DataNode APIs

- `GET /health` - 健康检查
- `GET /stats` - 获取存储统计
- `POST /kv/get` - 获取键值
- `POST /kv/put` - 写入键值
- `POST /kv/delete` - 删除键值
- `POST /kv/heat` - 上报热度
- `POST /namespace/delete` - 删除命名空间

## 项目结构

```
kvpilot/
├── common/          # 通用模块 (配置、哈希、模型、指标)
├── controller/      # Controller 服务
├── datanode/        # DataNode 服务 (存储引擎、策略)
├── sdk/             # 客户端 SDK
├── compute/         # Mock 计算后端
├── workloads/       # 工作负载生成器
├── benchmark/       # 基准测试框架
└── tools/           # 命令行工具
```

## 下一步

1. 修改 `configs/cluster.dev.yaml` 调整容量和策略
2. 创建自定义工作负载配置
3. 运行不同的实验场景
4. 分析 `./results/` 中的结果
5. 可视化性能指标

## 参考文档

详细系统设计请参阅 `remote_kvcache_prototype_README.md`
