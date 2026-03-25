import pytest
from kvpilot.integrations.vllm.keys import compute_request_key, build_block_keys_for_layer


def test_compute_request_key_stable():
    prompt1 = [1, 2, 3, 4, 5]
    prompt2 = [1, 2, 3, 4, 5]
    
    key1 = compute_request_key(prompt1)
    key2 = compute_request_key(prompt2)
    
    assert key1 == key2
    assert len(key1) == 32


def test_compute_request_key_different():
    prompt1 = [1, 2, 3, 4, 5]
    prompt2 = [1, 2, 3, 4, 6]
    
    key1 = compute_request_key(prompt1)
    key2 = compute_request_key(prompt2)
    
    assert key1 != key2


def test_build_block_keys():
    block_keys = build_block_keys_for_layer(
        tenant="test",
        namespace="test:ns",
        model_fingerprint="abc123",
        request_key="req123",
        layer_name="layer.0",
        block_ids=[0, 1, 2],
        is_prefill=True,
    )
    
    assert len(block_keys) == 3
    assert block_keys[0].block_id == 0
    assert block_keys[1].block_id == 1
    assert block_keys[2].block_id == 2
    assert all(bk.layer_name == "layer.0" for bk in block_keys)
