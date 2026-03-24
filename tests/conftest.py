import pytest


@pytest.fixture
def sample_config():
    return {
        "num_unique_keys": 100,
        "virtual_nodes": 128,
    }
