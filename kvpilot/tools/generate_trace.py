import typer
from kvpilot.workloads.generators import WorkloadGenerator
from kvpilot.common.config import load_yaml

app = typer.Typer()


@app.command()
def generate(
    config: str = typer.Option("configs/workload.default.yaml", help="Workload config"),
    output: str = typer.Option("trace.csv", help="Output file"),
):
    workload_config = load_yaml(config).get("workload", {})
    generator = WorkloadGenerator(workload_config)

    trace = generator.generate_zipf()

    with open(output, "w") as f:
        f.write("tenant,model_id,version,prefix_hash,chunk_id,tokens,value_size,model_size_tag\n")
        for entry in trace.entries:
            f.write(
                f"{entry.tenant},{entry.model_id},{entry.version},{entry.prefix_hash},"
                f"{entry.chunk_id},{entry.tokens},{entry.value_size},{entry.model_size_tag}\n"
            )

    typer.echo(f"Generated {len(trace)} trace entries to {output}")


if __name__ == "__main__":
    app()
