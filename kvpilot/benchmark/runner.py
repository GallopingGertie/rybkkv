import asyncio
import orjson
from pathlib import Path
from datetime import datetime
from typing import Dict, Any
from kvpilot.common.config import load_yaml, save_yaml
from kvpilot.benchmark.scenarios import (
    run_scenario_no_cache,
    run_scenario_remote_only,
    run_scenario_local_and_remote,
)


async def run_benchmark(config_path: str, scenario_name: str, output_dir: str = None):
    config = load_yaml(config_path)

    if output_dir is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_dir = f"./results/{timestamp}/{scenario_name}"

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    save_yaml(config, str(output_path / "config.snapshot.yaml"))

    print(f"Running scenario: {scenario_name}")

    if scenario_name == "no_cache":
        sink = await run_scenario_no_cache(config)
    elif scenario_name == "remote_only":
        sink = await run_scenario_remote_only(config)
    elif scenario_name == "local_and_remote":
        sink = await run_scenario_local_and_remote(config)
    else:
        print(f"Unknown scenario: {scenario_name}")
        return

    summary = sink.summary()
    print(f"Summary: {summary}")

    with open(output_path / "summary.json", "wb") as f:
        f.write(orjson.dumps(summary, option=orjson.OPT_INDENT_2))

    with open(output_path / "request_samples.csv", "w") as f:
        f.write("timestamp_ms,latency_ms,source,found\n")
        for row in sink.to_csv_rows():
            f.write(f"{row['timestamp_ms']},{row['latency_ms']},{row['source']},{row['found']}\n")

    print(f"Results saved to {output_path}")
    return summary


def run_benchmark_sync(config_path: str, scenario_name: str, output_dir: str = None):
    return asyncio.run(run_benchmark(config_path, scenario_name, output_dir))
