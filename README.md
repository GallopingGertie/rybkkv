# KVPilot - Remote KVCache Prototype for LLM Inference

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)

研究级原型系统，实现 LLM 推理中的远程分层 KVCache，支持多种缓存策略和完整的性能基准测试。

## 核心特性

- ✅ **两级缓存架构**: L1 本地内存缓存 + L2 远程 SSD 缓存
- ✅ **一致性哈希路由**: 客户端直接路由到数据节点
- ✅ **多种策略**: FIFO、LRU、CLOCK-FIFO 驱逐策略 + FIFO+Ghost 准入策略
- ✅ **离线预填充**: 支持热键预填充优化冷启动
- ✅ **完整基准测试**: 可复现的实验场景和性能指标
- ✅ **TTL 和容量管理**: 自动过期和驱逐
- ✅ **命名空间隔离**: 多租户/多模型/多版本支持

## 快速开始

### 1. 检查依赖

```bash
python3 check_deps.py
```

如果有缺失的包，按提示安装：

```bash
pip3 install --user fastapi uvicorn httpx pydantic orjson msgpack xxhash \
  sortedcontainers prometheus-client typer pyyaml numpy pandas matplotlib
```

### 2. 验证系统

```bash
python3 verify_system.py
```

应该看到所有核心组件通过验证 ✓

### 3. 启动集群

```bash
./scripts/run_local_cluster.sh
```

这将启动 1 个 Controller + 3 个 DataNode。保持此终端运行。

### 4. 运行 Demo (新终端)

```bash
# Demo 1: 预填充热键并查询
./scripts/demo_prefill_and_query.sh

# Demo 2: 运行基准测试
./scripts/bench_all.sh
```

### 5. 查看结果

结果保存在 `./results/` 目录：
- `summary.json` - 汇总指标 (命中率、延迟、吞吐量等)
- `request_samples.csv` - 每个请求的详细数据
- `config.snapshot.yaml` - 配置快照

## 文档

- **[快速开始指南](QUICKSTART.md)** - 详细的安装和使用说明
- **[系统设计文档](remote_kvcache_prototype_README.md)** - 完整的架构和实现规范

## 项目结构

```
kvpilot/
├── common/          # 通用模块 (配置、哈希、模型、指标)
├── controller/      # Controller 服务 (Ring 管理)
├── datanode/        # DataNode 服务 (存储引擎、策略)
│   ├── segment_log.py   # 追加日志存储
│   ├── admission.py     # 准入策略 (FIFO, FIFO+Ghost)
│   ├── eviction.py      # 驱逐策略 (FIFO, LRU, CLOCK-FIFO)
│   └── store.py         # 存储引擎主逻辑
├── sdk/             # 客户端 SDK (本地缓存 + 路由)
├── compute/         # Mock 计算后端
├── workloads/       # 工作负载生成器 (Zipf, Uniform)
├── benchmark/       # 基准测试框架
└── tools/           # 命令行工具
```

## 命令行工具

### 集群管理

```bash
# 启动 Controller
python3 -m kvpilot.tools.cluster start-controller

# 启动 DataNode
python3 -m kvpilot.tools.cluster start-datanode --node-id node1
```

### 预填充

```bash
python3 -m kvpilot.tools.prefill run \
  --namespace default:model1:v1:default \
  --num-keys 10000 \
  --prefill-fraction 0.30
```

### 命名空间管理

```bash
# 创建
python3 -m kvpilot.tools.namespace create --tenant t1 --model modelA --version v1

# 列出
python3 -m kvpilot.tools.namespace list

# 删除
python3 -m kvpilot.tools.namespace delete --tenant t1 --model modelA --version v1
```

### 检查存储

```bash
python3 -m kvpilot.tools.inspect_store stats --node-id node1
```

## 实验场景

### Scenario A: no_cache
无缓存基线，测量纯计算成本

### Scenario B: remote_only
仅远程缓存，测试网络 + 存储开销

### Scenario C: local_and_remote
两级缓存，测试最佳性能

### Scenario D: FIFO vs FIFO+Ghost
比较准入策略对写入量的影响

### Scenario E: FIFO vs LRU vs CLOCK-FIFO
比较驱逐策略对命中率和写放大的影响

## 配置

主要配置文件在 `configs/` 目录：

- `cluster.dev.yaml` - 集群拓扑和容量
- `policy.*.yaml` - 缓存策略
- `workload.default.yaml` - 工作负载参数

## Makefile 命令

```bash
make install     # 安装依赖
make test        # 运行单元测试
make test-smoke  # 运行冒烟测试
make run-cluster # 启动集群
make demo        # 运行 demo
make bench       # 运行基准测试
make clean       # 清理临时文件
```

## API 端点

### Controller (默认端口 18080)

- `GET /health` - 健康检查
- `GET /ring` - 获取哈希环
- `GET /namespaces` - 列出命名空间
- `POST /namespaces` - 创建命名空间

### DataNode (默认端口 18081-18083)

- `GET /health` - 健康检查
- `GET /stats` - 存储统计
- `POST /kv/get` - 获取 KV
- `POST /kv/put` - 写入 KV
- `POST /kv/delete` - 删除 KV
- `POST /namespace/delete` - 删除命名空间

## 性能指标

系统跟踪以下关键指标：

- **Hit Rate**: 本地/远程/总命中率
- **Latency**: P50/P95/P99 延迟分布
- **Throughput**: 每秒请求数 (QPS)
- **Write Amplification**: 磁盘写入 / 逻辑写入
- **Compute Savings**: 缓存避免的计算成本

## 测试

```bash
# 单元测试 (需要 pytest)
python3 -m pytest tests/ -v

# 冒烟测试
./scripts/test_smoke.sh
```

## 故障排查

### 端口占用

```bash
lsof -i :18080  # Controller
lsof -i :18081  # DataNode 1

# 清理进程
pkill -f kvpilot
```

### 清理数据

```bash
rm -rf ./data/
rm -rf ./results/
```

## 系统要求

- Python 3.11+
- 至少 2GB 可用内存
- 至少 10GB 可用磁盘空间

## 许可证

本项目仅用于研究和学习目的。

## 致谢

基于 ABase KVCache 的研究理念实现的原型系统。
