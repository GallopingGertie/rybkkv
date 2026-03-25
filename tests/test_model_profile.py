import pytest
from kvpilot.integrations.vllm.profile import RybkModelProfileResolver
from kvpilot.common.models import ModelProfile


def test_resolve_model_profile():
    vllm_config = {
        "model": "test-model",
        "revision": "main",
        "dtype": "float16",
        "block_size": 16,
        "num_hidden_layers": 32,
        "num_key_value_heads": 32,
        "head_dim": 128,
    }
    
    profile = RybkModelProfileResolver.resolve_model_profile(vllm_config)
    
    assert profile.model_name == "test-model"
    assert profile.model_revision == "main"
    assert profile.kv_dtype == "float16"
    assert profile.block_size_tokens == 16


def test_compute_model_fingerprint_stable():
    profile = ModelProfile(
        model_name="test",
        model_revision="main",
        kv_dtype="float16",
        block_size_tokens=16,
        num_layers=32,
        num_kv_heads=32,
        head_size=128,
    )
    
    fp1 = RybkModelProfileResolver.compute_model_fingerprint(profile)
    fp2 = RybkModelProfileResolver.compute_model_fingerprint(profile)
    
    assert fp1 == fp2
    assert len(fp1) == 16


def test_build_namespace():
    profile = ModelProfile(
        model_name="test/model",
        model_revision="main",
        kv_dtype="float16",
        block_size_tokens=16,
        num_layers=32,
        num_kv_heads=32,
        head_size=128,
        tensor_parallel_size=2,
        pipeline_parallel_size=1,
    )
    
    namespace = RybkModelProfileResolver.build_namespace(profile, "mytenant", "prod")
    
    assert "mytenant" in namespace
    assert "test_model" in namespace
    assert "bs16" in namespace
    assert "tp2" in namespace
