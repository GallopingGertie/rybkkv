import hashlib
import logging
from typing import Any, Dict, List, Optional, Tuple
from dataclasses import dataclass
from kvpilot.common.models import KVLayoutInfo, EncodedBlock, InjectionReport, BlockKey, BlockMeta
from kvpilot.common.time import now_ms

logger = logging.getLogger(__name__)


class UnsupportedKVLayoutError(Exception):
    pass


def detect_kv_layout(
    kv_layer: Any,
    attn_metadata: Optional[Any] = None,
    block_size_tokens: int = 16,
) -> KVLayoutInfo:
    try:
        import torch
        
        if not isinstance(kv_layer, torch.Tensor):
            raise UnsupportedKVLayoutError(f"kv_layer must be torch.Tensor, got {type(kv_layer)}")
        
        shape = kv_layer.shape
        
        if len(shape) == 4 and shape[0] == 2:
            return KVLayoutInfo(
                backend_type="paged_attention",
                is_mla=False,
                kv_rank=len(shape),
                page_size=shape[2] if len(shape) > 2 else block_size_tokens,
                block_size_tokens=block_size_tokens,
                layout_version="paged_kv_v1",
            )
        
        elif len(shape) == 3:
            return KVLayoutInfo(
                backend_type="mla_or_cross_layer",
                is_mla=True,
                kv_rank=len(shape),
                page_size=shape[1] if len(shape) > 1 else block_size_tokens,
                block_size_tokens=block_size_tokens,
                layout_version="mla_v1",
            )
        
        elif len(shape) == 5:
            return KVLayoutInfo(
                backend_type="expanded_paged",
                is_mla=False,
                kv_rank=len(shape),
                page_size=shape[2] if len(shape) > 2 else block_size_tokens,
                block_size_tokens=block_size_tokens,
                layout_version="expanded_v1",
            )
        
        else:
            logger.warning(f"Unknown KV layout shape: {shape}")
            raise UnsupportedKVLayoutError(f"Unsupported KV layer shape: {shape}")
            
    except ImportError:
        raise UnsupportedKVLayoutError("torch is not available")


def extract_blocks_from_layer(
    kv_layer: Any,
    slot_mapping: Any,
    block_ids: List[int],
    layer_name: str,
    block_size_tokens: int = 16,
    attn_metadata: Optional[Any] = None,
    **kwargs
) -> List[Tuple[int, bytes, Dict[str, Any]]]:
    try:
        import torch
        
        layout_info = detect_kv_layout(kv_layer, attn_metadata, block_size_tokens)
        
        extracted_blocks = []
        
        if layout_info.backend_type == "paged_attention" and not layout_info.is_mla:
            if kv_layer.shape[0] == 2:
                for block_id in block_ids:
                    if block_id >= kv_layer.shape[1]:
                        logger.warning(f"block_id {block_id} out of range for layer {layer_name}")
                        continue
                    
                    k_block = kv_layer[0, block_id, :, :]
                    v_block = kv_layer[1, block_id, :, :]
                    
                    k_block_cpu = k_block.cpu() if k_block.is_cuda else k_block
                    v_block_cpu = v_block.cpu() if v_block.is_cuda else v_block
                    
                    k_bytes = k_block_cpu.numpy().tobytes()
                    v_bytes = v_block_cpu.numpy().tobytes()
                    combined_bytes = k_bytes + v_bytes
                    
                    meta = {
                        "k_shape": list(k_block.shape),
                        "v_shape": list(v_block.shape),
                        "dtype": str(k_block.dtype),
                        "layout_version": layout_info.layout_version,
                        "backend_type": layout_info.backend_type,
                        "num_tokens": min(block_size_tokens, kv_layer.shape[2]),
                    }
                    
                    extracted_blocks.append((block_id, combined_bytes, meta))
            
            else:
                raise UnsupportedKVLayoutError(
                    f"Unsupported paged attention shape: {kv_layer.shape}"
                )
        
        elif layout_info.is_mla:
            raise UnsupportedKVLayoutError(
                f"MLA layout not yet supported in MVP. Layer: {layer_name}, shape: {kv_layer.shape}"
            )
        
        else:
            raise UnsupportedKVLayoutError(
                f"Unknown layout type: {layout_info.backend_type} for layer {layer_name}"
            )
        
        return extracted_blocks
        
    except ImportError as e:
        raise UnsupportedKVLayoutError(f"torch import failed: {str(e)}")
    except Exception as e:
        logger.error(f"Failed to extract blocks from layer {layer_name}: {str(e)}")
        raise


def inject_blocks_into_layer(
    kv_layer: Any,
    slot_mapping: Any,
    blocks: List[Tuple[int, bytes, Dict[str, Any]]],
    layer_name: str,
    block_size_tokens: int = 16,
    attn_metadata: Optional[Any] = None,
    **kwargs
) -> InjectionReport:
    try:
        import torch
        import numpy as np
        
        layout_info = detect_kv_layout(kv_layer, attn_metadata, block_size_tokens)
        
        loaded_blocks = 0
        loaded_tokens = 0
        missing_blocks = []
        checksum_failed_blocks = []
        
        if layout_info.backend_type == "paged_attention" and not layout_info.is_mla:
            if kv_layer.shape[0] == 2:
                for block_id, block_bytes, meta in blocks:
                    if block_id >= kv_layer.shape[1]:
                        logger.warning(f"block_id {block_id} out of range for injection")
                        continue
                    
                    k_shape = tuple(meta["k_shape"])
                    v_shape = tuple(meta["v_shape"])
                    dtype_str = meta["dtype"]
                    
                    if "torch." in dtype_str:
                        dtype_str = dtype_str.split(".")[-1]
                    
                    try:
                        if dtype_str == "float16":
                            np_dtype = np.float16
                            torch_dtype = torch.float16
                        elif dtype_str == "bfloat16":
                            np_dtype = np.float16
                            torch_dtype = torch.bfloat16
                        elif dtype_str == "float32":
                            np_dtype = np.float32
                            torch_dtype = torch.float32
                        else:
                            np_dtype = np.float16
                            torch_dtype = torch.float16
                    except:
                        np_dtype = np.float16
                        torch_dtype = torch.float16
                    
                    k_size = int(np.prod(k_shape)) * np.dtype(np_dtype).itemsize
                    k_bytes = block_bytes[:k_size]
                    v_bytes = block_bytes[k_size:]
                    
                    k_block_np = np.frombuffer(k_bytes, dtype=np_dtype).reshape(k_shape)
                    v_block_np = np.frombuffer(v_bytes, dtype=np_dtype).reshape(v_shape)
                    
                    k_block_torch = torch.from_numpy(k_block_np).to(
                        dtype=torch_dtype,
                        device=kv_layer.device
                    )
                    v_block_torch = torch.from_numpy(v_block_np).to(
                        dtype=torch_dtype,
                        device=kv_layer.device
                    )
                    
                    kv_layer[0, block_id, :, :] = k_block_torch
                    kv_layer[1, block_id, :, :] = v_block_torch
                    
                    loaded_blocks += 1
                    loaded_tokens += meta.get("num_tokens", block_size_tokens)
            
            else:
                raise UnsupportedKVLayoutError(
                    f"Unsupported paged attention shape for injection: {kv_layer.shape}"
                )
        
        elif layout_info.is_mla:
            raise UnsupportedKVLayoutError(
                f"MLA layout injection not yet supported in MVP"
            )
        
        else:
            raise UnsupportedKVLayoutError(
                f"Unknown layout type for injection: {layout_info.backend_type}"
            )
        
        return InjectionReport(
            loaded_blocks=loaded_blocks,
            loaded_tokens=loaded_tokens,
            missing_blocks=missing_blocks,
            checksum_failed_blocks=checksum_failed_blocks,
        )
        
    except ImportError as e:
        raise UnsupportedKVLayoutError(f"torch/numpy import failed: {str(e)}")
    except Exception as e:
        logger.error(f"Failed to inject blocks into layer {layer_name}: {str(e)}")
        raise


def serialize_block_tensor(tensor: Any, compression: str = "none") -> bytes:
    import torch
    import numpy as np
    
    if isinstance(tensor, torch.Tensor):
        tensor = tensor.cpu().numpy()
    elif not isinstance(tensor, np.ndarray):
        tensor = np.array(tensor)
    
    raw_bytes = tensor.tobytes()
    
    if compression == "zstd":
        try:
            import zstandard as zstd
            compressor = zstd.ZstdCompressor(level=3)
            return compressor.compress(raw_bytes)
        except ImportError:
            logger.warning("zstandard not available, falling back to no compression")
            return raw_bytes
    elif compression == "none":
        return raw_bytes
    else:
        logger.warning(f"Unknown compression: {compression}, using none")
        return raw_bytes


def deserialize_block_tensor(
    block_bytes: bytes,
    dtype: str,
    shape: List[int],
    compression: str = "none"
) -> Any:
    import torch
    import numpy as np
    
    if compression == "zstd":
        try:
            import zstandard as zstd
            decompressor = zstd.ZstdDecompressor()
            block_bytes = decompressor.decompress(block_bytes)
        except ImportError:
            logger.warning("zstandard not available, assuming uncompressed")
    
    if "torch." in dtype:
        dtype = dtype.split(".")[-1]
    
    if dtype == "float16":
        np_dtype = np.float16
        torch_dtype = torch.float16
    elif dtype == "bfloat16":
        np_dtype = np.float16
        torch_dtype = torch.bfloat16
    elif dtype == "float32":
        np_dtype = np.float32
        torch_dtype = torch.float32
    else:
        np_dtype = np.float16
        torch_dtype = torch.float16
    
    tensor_np = np.frombuffer(block_bytes, dtype=np_dtype).reshape(shape)
    tensor_torch = torch.from_numpy(tensor_np).to(dtype=torch_dtype)
    
    return tensor_torch


def compute_block_checksum(block_bytes: bytes) -> str:
    return hashlib.md5(block_bytes).hexdigest()


def validate_block_checksum(block_bytes: bytes, expected_checksum: str) -> bool:
    actual_checksum = compute_block_checksum(block_bytes)
    return actual_checksum == expected_checksum
