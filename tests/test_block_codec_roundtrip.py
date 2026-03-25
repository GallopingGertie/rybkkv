import pytest
import numpy as np


def test_detect_kv_layout_paged():
    try:
        import torch
    except ImportError:
        pytest.skip("torch not available")
    
    from kvpilot.integrations.vllm.block_codec import detect_kv_layout
    
    kv_layer = torch.randn(2, 128, 16, 128)
    
    layout_info = detect_kv_layout(kv_layer, block_size_tokens=16)
    
    assert layout_info.backend_type == "paged_attention"
    assert layout_info.is_mla == False
    assert layout_info.kv_rank == 4
    assert layout_info.page_size == 16


def test_extract_and_inject_roundtrip():
    try:
        import torch
    except ImportError:
        pytest.skip("torch not available")
    
    from kvpilot.integrations.vllm.block_codec import (
        extract_blocks_from_layer,
        inject_blocks_into_layer
    )
    
    kv_layer_src = torch.randn(2, 128, 16, 128, dtype=torch.float16)
    kv_layer_dst = torch.zeros_like(kv_layer_src)
    
    block_ids = [0, 1, 5, 10]
    
    extracted_blocks = extract_blocks_from_layer(
        kv_layer=kv_layer_src,
        slot_mapping=None,
        block_ids=block_ids,
        layer_name="layer.0",
        block_size_tokens=16,
    )
    
    assert len(extracted_blocks) == len(block_ids)
    
    injection_report = inject_blocks_into_layer(
        kv_layer=kv_layer_dst,
        slot_mapping=None,
        blocks=extracted_blocks,
        layer_name="layer.0",
        block_size_tokens=16,
    )
    
    assert injection_report.loaded_blocks == len(block_ids)
    
    for block_id in block_ids:
        assert torch.allclose(
            kv_layer_src[:, block_id, :, :],
            kv_layer_dst[:, block_id, :, :],
            rtol=1e-3,
            atol=1e-5
        )


def test_serialize_deserialize_roundtrip():
    try:
        import torch
    except ImportError:
        pytest.skip("torch not available")
    
    from kvpilot.integrations.vllm.block_codec import (
        serialize_block_tensor,
        deserialize_block_tensor
    )
    
    original_tensor = torch.randn(16, 128, dtype=torch.float16)
    
    serialized = serialize_block_tensor(original_tensor, compression="none")
    
    deserialized = deserialize_block_tensor(
        serialized,
        dtype="float16",
        shape=list(original_tensor.shape),
        compression="none"
    )
    
    assert torch.allclose(original_tensor, deserialized, rtol=1e-3, atol=1e-5)


def test_checksum():
    from kvpilot.integrations.vllm.block_codec import (
        compute_block_checksum,
        validate_block_checksum
    )
    
    data = b"test block data"
    checksum = compute_block_checksum(data)
    
    assert len(checksum) == 32
    assert validate_block_checksum(data, checksum) == True
    assert validate_block_checksum(b"different data", checksum) == False


def test_unsupported_layout():
    try:
        import torch
    except ImportError:
        pytest.skip("torch not available")
    
    from kvpilot.integrations.vllm.block_codec import (
        detect_kv_layout,
        UnsupportedKVLayoutError
    )
    
    unsupported_kv_layer = torch.randn(7, 8, 9, 10, 11, 12)
    
    with pytest.raises(UnsupportedKVLayoutError):
        detect_kv_layout(unsupported_kv_layer)
