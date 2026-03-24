import uvicorn
from fastapi import FastAPI
from prometheus_client import make_asgi_app
from kvpilot.common.config import load_config
from kvpilot.common.models import DataNodeInfo
from kvpilot.controller.state import ControllerState
from kvpilot.controller import api


def create_app(config_path: str) -> FastAPI:
    config = load_config(config_path)

    app = FastAPI(title="KVPilot Controller")

    controller_state = ControllerState()

    nodes = [DataNodeInfo(**node_cfg) for node_cfg in config.datanodes]
    virtual_nodes = config.ring.get("virtual_nodes", 128)
    controller_state.init_ring(nodes, virtual_nodes)

    api.init_api(controller_state)
    app.include_router(api.router)

    metrics_app = make_asgi_app()
    app.mount("/metrics", metrics_app)

    return app


def run_controller(config_path: str, host: str = "127.0.0.1", port: int = 18080):
    app = create_app(config_path)
    uvicorn.run(app, host=host, port=port)
