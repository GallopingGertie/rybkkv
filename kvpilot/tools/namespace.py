import typer
import httpx
from kvpilot.common.config import load_config
from kvpilot.common.models import NamespaceInfo

app = typer.Typer()


@app.command()
def create(
    tenant: str = typer.Option(..., help="Tenant"),
    model: str = typer.Option(..., help="Model ID"),
    version: str = typer.Option(..., help="Version"),
    table: str = typer.Option("default", help="Table"),
    ttl_ms: int = typer.Option(3600000, help="TTL in ms"),
    quota_bytes: int = typer.Option(10737418240, help="Quota in bytes"),
    config: str = typer.Option("configs/cluster.dev.yaml", help="Cluster config"),
):
    cfg = load_config(config)
    controller_url = f"http://{cfg.controller['host']}:{cfg.controller['port']}"

    ns = NamespaceInfo(
        tenant=tenant,
        model_id=model,
        version=version,
        table=table,
        ttl_ms=ttl_ms,
        quota_bytes=quota_bytes,
        active=True,
    )

    try:
        resp = httpx.post(f"{controller_url}/namespaces", json=ns.model_dump(), timeout=5.0)
        resp.raise_for_status()
        typer.echo(f"Created namespace: {tenant}:{model}:{version}:{table}")
    except Exception as e:
        typer.echo(f"Error: {e}")


@app.command()
def delete(
    tenant: str = typer.Option(..., help="Tenant"),
    model: str = typer.Option(..., help="Model ID"),
    version: str = typer.Option(..., help="Version"),
    table: str = typer.Option("default", help="Table"),
    config: str = typer.Option("configs/cluster.dev.yaml", help="Cluster config"),
):
    cfg = load_config(config)
    controller_url = f"http://{cfg.controller['host']}:{cfg.controller['port']}"

    namespace = f"{tenant}:{model}:{version}:{table}"

    try:
        resp = httpx.delete(f"{controller_url}/namespaces/{namespace}", timeout=5.0)
        resp.raise_for_status()
        typer.echo(f"Deleted namespace: {namespace}")
    except Exception as e:
        typer.echo(f"Error: {e}")


@app.command()
def list(
    config: str = typer.Option("configs/cluster.dev.yaml", help="Cluster config"),
):
    cfg = load_config(config)
    controller_url = f"http://{cfg.controller['host']}:{cfg.controller['port']}"

    try:
        resp = httpx.get(f"{controller_url}/namespaces", timeout=5.0)
        resp.raise_for_status()
        data = resp.json()
        namespaces = data.get("namespaces", [])

        typer.echo(f"Found {len(namespaces)} namespaces:")
        for ns in namespaces:
            typer.echo(
                f"  {ns['tenant']}:{ns['model_id']}:{ns['version']}:{ns['table']} (active={ns.get('active', True)})"
            )
    except Exception as e:
        typer.echo(f"Error: {e}")


if __name__ == "__main__":
    app()
