.PHONY: install fmt lint test test-smoke run-cluster demo bench clean

install:
	pip install -e ".[dev]"

fmt:
	black kvpilot tests
	ruff check --fix kvpilot tests || true

lint:
	ruff check kvpilot tests
	black --check kvpilot tests

test:
	pytest tests/ -v

test-smoke:
	bash scripts/test_smoke.sh

run-cluster:
	bash scripts/run_local_cluster.sh

demo:
	bash scripts/demo_prefill_and_query.sh

bench:
	bash scripts/bench_all.sh

clean:
	rm -rf build dist *.egg-info
	rm -rf .pytest_cache .ruff_cache
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
