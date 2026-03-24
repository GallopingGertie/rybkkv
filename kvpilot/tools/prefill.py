import asyncio
import typer
from kvpilot.sdk.client import KVCacheClient
from kvpilot.common.models import PutRequest
from kvpilot.common.hashing import canonical_key, hash_key
from kvpilot.common.config import load_config
from kvpilot.workloads.generators import WorkloadGenerator
from kvpilot.common.utils import deterministic_bytes

app = typer.Typer()


async def prefill_async(
    cluster_config: str,
    namespace_args: dict,
    num_keys: int,
    prefill_fraction: float,
    value_size: int,
    model_size_tag: str,
):
    config = load_config(cluster_config)
    controller_url = f"http://{config.controller['host']}:{config.controller['port']}"

    client = KVCacheClient(controller_url=controller_url)

    workload_config = {
        "num_unique_keys": num_keys,
        "num_requests": num_keys * 10,
        "value_size_bytes": value_size,
        "model_size_tag": model_size_tag,
        "tenant": namespace_args.get("tenant", "default"),
        "model_id": namespace_args.get("model_id", "model1"),
        "version": namespace_args.get("version", "v1"),
    }

    generator = WorkloadGenerator(workload_config)
    hot_keys = generator.generate_prefill_keys(prefill_fraction)

    typer.echo(f"Prefilling {len(hot_keys)} keys...")

    for idx, key_idx in enumerate(hot_keys):
        if idx % 100 == 0:
            typer.echo(f"Prefilled {idx}/{len(hot_keys)} keys")

        prefix_hash = f"prefix_{key_idx}"
        blob = deterministic_bytes(f"{prefix_hash}:{value_size}", value_size)

        req = PutRequest(
            tenant=namespace_args.get("tenant", "default"),
            model_id=namespace_args.get("model_id", "model1"),
            version=namespace_args.get("version", "v1"),
            tokenizer_id="default",
            prefix_hash=prefix_hash,
            chunk_id=0,
            value=blob,
            ttl_ms=3600000,
            tokens=1024,
            model_size_tag=model_size_tag,
        )

        try:
            await client.put(req)
        except Exception as e:
            typer.echo(f"Error prefilling key {key_idx}: {e}")

    typer.echo(f"Prefill complete: {len(hot_keys)} keys")


@app.command()
def run(
    cluster: str = typer.Option("configs/cluster.dev.yaml", help="Cluster config"),
    namespace: str = typer.Option("default:model1:v1:default", help="Namespace"),
    num_keys: int = typer.Option(10000, help="Number of unique keys"),
    prefill_fraction: float = typer.Option(0.30, help="Fraction to prefill"),
    value_size: int = typer.Option(262144, help="Value size in bytes"),
    model_size_tag: str = typer.Option("32b", help="Model size tag"),
):
    parts = namespace.split(":")
    namespace_args = {
        "tenant": parts[0] if len(parts) > 0 else "default",
        "model_id": parts[1] if len(parts) > 1 else "model1",
        "version": parts[2] if len(parts) > 2 else "v1",
        "table": parts[3] if len(parts) > 3 else "default",
    }

    asyncio.run(
        prefill_async(cluster, namespace_args, num_keys, prefill_fraction, value_size, model_size_tag)
    )


if __name__ == "__main__":
    app()
