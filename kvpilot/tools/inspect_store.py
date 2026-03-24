import typer
import httpx

app = typer.Typer()


@app.command()
def stats(
    node_id: str = typer.Option(..., help="Node ID"),
    config: str = typer.Option("configs/cluster.dev.yaml", help="Cluster config"),
):
    from kvpilot.common.config import load_config

    cfg = load_config(config)
    node_cfg = None
    for n in cfg.datanodes:
        if n["id"] == node_id:
            node_cfg = n
            break

    if not node_cfg:
        typer.echo(f"Node {node_id} not found")
        return

    url = f"http://{node_cfg['host']}:{node_cfg['port']}/stats"

    try:
        resp = httpx.get(url, timeout=5.0)
        resp.raise_for_status()
        data = resp.json()

        typer.echo(f"Node: {data.get('node_id')}")
        typer.echo(f"Live items: {data.get('live_items')}")
        typer.echo(f"Live bytes: {data.get('live_bytes'):,}")
        typer.echo(f"Used bytes: {data.get('used_bytes'):,}")
        typer.echo(f"Capacity: {data.get('capacity_bytes'):,}")
        typer.echo(f"Usage ratio: {data.get('usage_ratio', 0):.2%}")
        typer.echo(f"Write amplification: {data.get('write_amplification', 1.0):.2f}")
    except Exception as e:
        typer.echo(f"Error: {e}")


@app.command()
def keys(
    node_id: str = typer.Option(..., help="Node ID"),
    config: str = typer.Option("configs/cluster.dev.yaml", help="Cluster config"),
    limit: int = typer.Option(20, help="Limit"),
):
    typer.echo("Key listing not implemented in v1")


@app.command()
def namespace(
    node_id: str = typer.Option(..., help="Node ID"),
    namespace: str = typer.Option(..., help="Namespace"),
    config: str = typer.Option("configs/cluster.dev.yaml", help="Cluster config"),
):
    typer.echo("Namespace inspection not implemented in v1")


if __name__ == "__main__":
    app()
