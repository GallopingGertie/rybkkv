#!/bin/bash

set -e

echo "=== Starting vLLM with RybkKV Remote KVCache (Single Instance Prefix Reuse) ==="

MODEL=${MODEL:-"Qwen/Qwen2.5-7B-Instruct"}
CONTROLLER_URL=${RYBKKV_CONTROLLER_URL:-"http://localhost:7000"}
TENANT=${TENANT:-"default"}
STAGE=${STAGE:-"exp"}
PORT=${PORT:-8000}

echo "Model: $MODEL"
echo "Controller: $CONTROLLER_URL"
echo "Tenant: $TENANT"
echo "Stage: $STAGE"
echo "Port: $PORT"

python3 << EOF
from vllm import LLM
from vllm.config import KVTransferConfig

ktc = KVTransferConfig(
    kv_connector="RybkKVConnector",
    kv_role="kv_both",
    kv_connector_module_path="kvpilot.integrations.vllm.connector",
    kv_connector_extra_config={
        "controller_url": "$CONTROLLER_URL",
        "mode": "prefix_reuse",
        "tenant": "$TENANT",
        "stage": "$STAGE",
        "enable_async_load": True,
        "enable_async_save": True,
        "compression": "none",
        "fallback_policy": "fail_open_partial",
        "timeout_ms": 5000,
    },
    kv_load_failure_policy="recompute",
)

llm = LLM(
    model="$MODEL",
    kv_transfer_config=ktc,
    trust_remote_code=True,
    max_model_len=2048,
)

print("\\n=== vLLM started with RybkKV connector ===")
print("You can now send requests to http://localhost:$PORT")
print("Press Ctrl+C to stop")

from vllm import SamplingParams

prompts = [
    "Hello, my name is",
    "The capital of France is",
]

sampling_params = SamplingParams(temperature=0.8, top_p=0.95, max_tokens=50)

print("\\n=== Testing with sample prompts ===")

outputs = llm.generate(prompts, sampling_params)

for output in outputs:
    prompt = output.prompt
    generated_text = output.outputs[0].text
    print(f"Prompt: {prompt!r}")
    print(f"Generated: {generated_text!r}")
    print()

print("\\n=== Testing prefix reuse (same prompts again) ===")

outputs = llm.generate(prompts, sampling_params)

for output in outputs:
    prompt = output.prompt
    generated_text = output.outputs[0].text
    print(f"Prompt: {prompt!r}")
    print(f"Generated: {generated_text!r}")
    print()

print("\\nDone! Check logs for remote KVCache hit info.")
EOF
