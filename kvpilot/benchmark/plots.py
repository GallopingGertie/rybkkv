import matplotlib.pyplot as plt
import pandas as pd
from pathlib import Path
from typing import List, Dict


def plot_hit_rates(results_dirs: List[str], output_path: str):
    scenarios = []
    local_rates = []
    remote_rates = []
    overall_rates = []

    for result_dir in results_dirs:
        scenario_name = Path(result_dir).name
        summary_path = Path(result_dir) / "summary.json"

        if not summary_path.exists():
            continue

        import orjson

        with open(summary_path, "rb") as f:
            summary = orjson.loads(f.read())

        scenarios.append(scenario_name)
        local_rates.append(summary.get("local_hit_rate", 0) * 100)
        remote_rates.append(summary.get("remote_hit_rate", 0) * 100)
        overall_rates.append(summary.get("overall_hit_rate", 0) * 100)

    fig, ax = plt.subplots(figsize=(10, 6))
    x = range(len(scenarios))
    width = 0.25

    ax.bar([i - width for i in x], local_rates, width, label="Local Hit Rate")
    ax.bar(x, remote_rates, width, label="Remote Hit Rate")
    ax.bar([i + width for i in x], overall_rates, width, label="Overall Hit Rate")

    ax.set_xlabel("Scenario")
    ax.set_ylabel("Hit Rate (%)")
    ax.set_title("Hit Rates by Scenario")
    ax.set_xticks(x)
    ax.set_xticklabels(scenarios, rotation=45, ha="right")
    ax.legend()
    ax.grid(axis="y", alpha=0.3)

    plt.tight_layout()
    plt.savefig(output_path)
    print(f"Plot saved to {output_path}")


def plot_latency(results_dirs: List[str], output_path: str):
    scenarios = []
    p50_latencies = []
    p95_latencies = []
    p99_latencies = []

    for result_dir in results_dirs:
        scenario_name = Path(result_dir).name
        summary_path = Path(result_dir) / "summary.json"

        if not summary_path.exists():
            continue

        import orjson

        with open(summary_path, "rb") as f:
            summary = orjson.loads(f.read())

        scenarios.append(scenario_name)
        p50_latencies.append(summary.get("p50_latency_ms", 0))
        p95_latencies.append(summary.get("p95_latency_ms", 0))
        p99_latencies.append(summary.get("p99_latency_ms", 0))

    fig, ax = plt.subplots(figsize=(10, 6))
    x = range(len(scenarios))
    width = 0.25

    ax.bar([i - width for i in x], p50_latencies, width, label="P50")
    ax.bar(x, p95_latencies, width, label="P95")
    ax.bar([i + width for i in x], p99_latencies, width, label="P99")

    ax.set_xlabel("Scenario")
    ax.set_ylabel("Latency (ms)")
    ax.set_title("Latency by Scenario")
    ax.set_xticks(x)
    ax.set_xticklabels(scenarios, rotation=45, ha="right")
    ax.legend()
    ax.grid(axis="y", alpha=0.3)

    plt.tight_layout()
    plt.savefig(output_path)
    print(f"Plot saved to {output_path}")
