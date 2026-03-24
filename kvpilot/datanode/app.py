import uvicorn
from fastapi import FastAPI
from prometheus_client import make_asgi_app
from kvpilot.common.config import load_config
from kvpilot.datanode.store import Store
from kvpilot.datanode.background import BackgroundTasks
from kvpilot.datanode import api


def create_app(config_path: str, node_id: str) -> tuple[FastAPI, BackgroundTasks]:
    config = load_config(config_path)

    node_config = None
    for node_cfg in config.datanodes:
        if node_cfg["id"] == node_id:
            node_config = node_cfg
            break

    if not node_config:
        raise ValueError(f"Node {node_id} not found in config")

    app = FastAPI(title=f"KVPilot DataNode {node_id}")

    store = Store(
        node_id=node_config["id"],
        data_dir=node_config["data_dir"],
        max_bytes=node_config["max_bytes"],
        segment_size_bytes=config.store.get("segment_size_bytes", 268435456),
        high_watermark_ratio=config.store.get("high_watermark_ratio", 0.95),
        low_watermark_ratio=config.store.get("low_watermark_ratio", 0.90),
        default_ttl_ms=config.store.get("default_ttl_ms", 3600000),
        policy_config=config.policy,
    )

    api.init_api(store)
    app.include_router(api.router)

    metrics_app = make_asgi_app()
    app.mount("/metrics", metrics_app)

    bg_tasks = BackgroundTasks(store)

    @app.on_event("startup")
    async def startup():
        await bg_tasks.start()

    @app.on_event("shutdown")
    async def shutdown():
        await bg_tasks.stop()
        store.close()

    return app, bg_tasks


def run_datanode(config_path: str, node_id: str, host: str = "127.0.0.1", port: int = 18081):
    app, _ = create_app(config_path, node_id)
    uvicorn.run(app, host=host, port=port)
