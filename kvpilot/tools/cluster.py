import typer
from kvpilot.controller.app import run_controller
from kvpilot.datanode.app import run_datanode
from kvpilot.common.config import load_config

app = typer.Typer()


@app.command()
def start_controller(
    config: str = typer.Option("configs/cluster.dev.yaml", help="Config file path"),
    host: str = typer.Option(None, help="Override host"),
    port: int = typer.Option(None, help="Override port"),
):
    cfg = load_config(config)
    h = host or cfg.controller["host"]
    p = port or cfg.controller["port"]
    run_controller(config, h, p)


@app.command()
def start_datanode(
    config: str = typer.Option("configs/cluster.dev.yaml", help="Config file path"),
    node_id: str = typer.Option(..., help="Node ID"),
    host: str = typer.Option(None, help="Override host"),
    port: int = typer.Option(None, help="Override port"),
):
    cfg = load_config(config)
    node_cfg = None
    for n in cfg.datanodes:
        if n["id"] == node_id:
            node_cfg = n
            break

    if not node_cfg:
        typer.echo(f"Node {node_id} not found")
        raise typer.Exit(1)

    h = host or node_cfg["host"]
    p = port or node_cfg["port"]
    run_datanode(config, node_id, h, p)


if __name__ == "__main__":
    app()
