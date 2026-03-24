# KVPilot 部署检查清单

## 系统已完成 ✅

### 项目统计
- **Python 模块**: 61 个文件
- **配置文件**: 5 个 YAML
- **Shell 脚本**: 4 个
- **测试文件**: 8 个
- **文档文件**: 4 个 Markdown

### 完整的模块列表

#### 核心模块 (kvpilot/)
```
kvpilot/
├── __init__.py
├── common/
│   ├── __init__.py
│   ├── config.py        ✅ 配置加载
│   ├── hashing.py       ✅ 一致性哈希
│   ├── metrics.py       ✅ Prometheus 指标
│   ├── models.py        ✅ 数据模型
│   ├── time.py          ✅ 时间工具
│   └── utils.py         ✅ 工具函数
├── controller/
│   ├── __init__.py
│   ├── api.py           ✅ FastAPI 端点
│   ├── app.py           ✅ 应用入口
│   ├── ring.py          ✅ 一致性哈希环
│   └── state.py         ✅ 状态管理
├── datanode/
│   ├── __init__.py
│   ├── admission.py     ✅ 准入策略 (FIFO, FIFO+Ghost)
│   ├── api.py           ✅ FastAPI 端点
│   ├── app.py           ✅ 应用入口
│   ├── background.py    ✅ 后台任务
│   ├── capacity.py      ✅ 容量管理
│   ├── eviction.py      ✅ 驱逐策略 (FIFO, LRU, CLOCK-FIFO)
│   ├── heat.py          ✅ 热度跟踪
│   ├── index.py         ✅ 内存索引
│   ├── manifest.py      ✅ 元数据持久化
│   ├── namespace.py     ✅ 命名空间管理
│   ├── segment_log.py   ✅ 追加日志存储
│   ├── store.py         ✅ 存储引擎
│   └── ttl.py           ✅ TTL 管理
├── sdk/
│   ├── __init__.py
│   ├── client.py        ✅ 主客户端接口
│   ├── errors.py        ✅ 异常定义
│   ├── local_cache.py   ✅ L1 本地缓存
│   ├── protocol.py      ✅ 协议定义
│   └── router.py        ✅ 路由器
├── compute/
│   ├── __init__.py
│   └── mock_backend.py  ✅ Mock 推理后端
├── workloads/
│   ├── __init__.py
│   ├── distributions.py ✅ 分布函数
│   ├── generators.py    ✅ 工作负载生成
│   └── traces.py        ✅ 跟踪数据结构
├── benchmark/
│   ├── __init__.py
│   ├── metrics_sink.py  ✅ 指标收集
│   ├── plots.py         ✅ 可视化
│   ├── runner.py        ✅ 基准运行器
│   └── scenarios.py     ✅ 实验场景
└── tools/
    ├── __init__.py
    ├── cluster.py       ✅ 集群管理
    ├── generate_trace.py✅ 跟踪生成
    ├── inspect_store.py ✅ 存储检查
    ├── namespace.py     ✅ 命名空间工具
    └── prefill.py       ✅ 预填充工具
```

#### 配置文件 (configs/)
```
configs/
├── cluster.dev.yaml         ✅ 集群配置
├── policy.clock_fifo.yaml   ✅ CLOCK-FIFO 策略
├── policy.fifo.yaml         ✅ FIFO 策略
├── policy.fifo_ghost.yaml   ✅ FIFO+Ghost 策略
└── workload.default.yaml    ✅ 默认工作负载
```

#### 脚本 (scripts/)
```
scripts/
├── bench_all.sh             ✅ 运行所有基准测试
├── demo_prefill_and_query.sh✅ Demo 流程
├── run_local_cluster.sh     ✅ 启动本地集群
└── test_smoke.sh            ✅ 冒烟测试
```

#### 测试 (tests/)
```
tests/
├── conftest.py              ✅ 测试配置
├── test_clock_fifo.py       ✅ CLOCK-FIFO 测试
├── test_end_to_end.py       ✅ 端到端测试
├── test_fifo_ghost.py       ✅ FIFO+Ghost 测试
├── test_hash_ring.py        ✅ 哈希环测试
├── test_local_cache.py      ✅ 本地缓存测试
├── test_segment_log.py      ✅ Segment log 测试
└── test_ttl.py              ✅ TTL 测试
```

#### 文档
```
├── README.md                ✅ 主文档
├── QUICKSTART.md            ✅ 快速开始
├── IMPLEMENTATION_SUMMARY.md✅ 实现总结
└── remote_kvcache_prototype_README.md ✅ 原始规范
```

#### 辅助文件
```
├── check_deps.py            ✅ 依赖检查
├── verify_system.py         ✅ 系统验证
├── Makefile                 ✅ 构建命令
├── pyproject.toml           ✅ Python 项目配置
└── setup.py                 ✅ 安装脚本
```

## 使用前检查清单

### 第一次使用

- [ ] 1. 克隆或下载项目到本地
- [ ] 2. 运行 `python3 check_deps.py` 检查依赖
- [ ] 3. 安装缺失的依赖包
- [ ] 4. 运行 `python3 verify_system.py` 验证核心组件
- [ ] 5. 确认所有测试通过 ✅

### 启动系统

- [ ] 1. 打开终端，运行 `./scripts/run_local_cluster.sh`
- [ ] 2. 等待 Controller 和 3 个 DataNode 启动
- [ ] 3. 检查日志确认服务正常
- [ ] 4. 访问 http://127.0.0.1:18080/health 确认 Controller 响应
- [ ] 5. 访问 http://127.0.0.1:18081/health 确认 DataNode1 响应

### 运行 Demo

- [ ] 1. 打开新终端
- [ ] 2. 运行 `./scripts/demo_prefill_and_query.sh`
- [ ] 3. 观察预填充进度
- [ ] 4. 等待基准测试完成
- [ ] 5. 检查 `./results/` 目录下的结果

### 实验场景

- [ ] 1. 运行 `./scripts/bench_all.sh` 执行所有场景
- [ ] 2. 对比不同场景的结果
- [ ] 3. 查看 summary.json 中的指标
- [ ] 4. (可选) 修改配置文件进行自定义实验

## 关键端点验证

### Controller (端口 18080)
```bash
curl http://127.0.0.1:18080/health
curl http://127.0.0.1:18080/ring
curl http://127.0.0.1:18080/namespaces
```

### DataNode1 (端口 18081)
```bash
curl http://127.0.0.1:18081/health
curl http://127.0.0.1:18081/stats
```

### DataNode2 (端口 18082)
```bash
curl http://127.0.0.1:18082/health
```

### DataNode3 (端口 18083)
```bash
curl http://127.0.0.1:18083/health
```

## 成功指标

系统正常运行时应该看到：

### Controller 健康检查
```json
{"status": "ok"}
```

### DataNode 统计示例
```json
{
  "node_id": "node1",
  "live_items": 3000,
  "live_bytes": 786432000,
  "capacity_bytes": 21474836480,
  "used_bytes": 786432000,
  "usage_ratio": 0.0366,
  "write_amplification": 1.05
}
```

### 基准测试结果示例
```json
{
  "total_requests": 200000,
  "local_hits": 120000,
  "remote_hits": 60000,
  "recomputes": 20000,
  "overall_hit_rate": 0.90,
  "avg_latency_ms": 5.2,
  "p95_latency_ms": 12.5,
  "p99_latency_ms": 25.0,
  "throughput_rps": 8500
}
```

## 常见问题排查

### 问题: 端口被占用
```bash
# 检查占用
lsof -i :18080

# 清理进程
pkill -f kvpilot
```

### 问题: 依赖缺失
```bash
# 重新检查
python3 check_deps.py

# 批量安装
pip3 install --user fastapi uvicorn httpx pydantic orjson msgpack \
  xxhash sortedcontainers prometheus-client typer pyyaml numpy pandas matplotlib
```

### 问题: 磁盘空间不足
```bash
# 清理旧数据
rm -rf ./data/
rm -rf ./results/
```

### 问题: Python 版本过低
```bash
# 检查版本
python3 --version

# 需要 Python 3.11+
```

## 性能基线

在标准工作负载下（200k 请求，20k 唯一键，Zipf α=1.2），预期性能：

- **无缓存**: 100% recompute，延迟 ~30ms
- **远程缓存**: ~80% 命中率，延迟 ~8ms
- **两级缓存**: ~90% 命中率，延迟 ~2ms（L1 命中）

## 完成确认

✅ 所有必需的文件和模块已创建  
✅ 所有核心功能已实现  
✅ 配置文件齐全  
✅ 脚本可执行  
✅ 文档完整  
✅ 测试覆盖核心逻辑  

**系统状态**: 已完成，可立即使用！

## 下一步建议

1. **熟悉系统**: 运行 demo 和基准测试
2. **理解策略**: 比较不同策略的性能差异
3. **自定义实验**: 修改配置进行实验
4. **扩展功能**: 参考规范文档添加 v2 特性
5. **性能调优**: 调整容量、策略参数
