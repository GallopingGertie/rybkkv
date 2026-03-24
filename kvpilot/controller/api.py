from fastapi import APIRouter, HTTPException
from kvpilot.common.models import NamespaceInfo
from kvpilot.controller.state import ControllerState

router = APIRouter()
state: ControllerState = None


def init_api(controller_state: ControllerState):
    global state
    state = controller_state


@router.get("/health")
async def health():
    return {"status": "ok"}


@router.get("/ring")
async def get_ring():
    return state.get_ring_info()


@router.get("/nodes")
async def get_nodes():
    return {"nodes": state.ring.get_all_nodes()}


@router.post("/nodes/reload")
async def reload_nodes():
    state.ring_version += 1
    return {"ring_version": state.ring_version}


@router.get("/namespaces")
async def list_namespaces():
    return {"namespaces": state.list_namespaces()}


@router.post("/namespaces")
async def create_namespace(ns: NamespaceInfo):
    from kvpilot.common.time import now_ms

    if ns.created_at_ms == 0:
        ns.created_at_ms = now_ms()
    state.add_namespace(ns)
    return ns


@router.delete("/namespaces/{namespace}")
async def delete_namespace(namespace: str):
    state.delete_namespace(namespace)
    return {"deleted": True}
