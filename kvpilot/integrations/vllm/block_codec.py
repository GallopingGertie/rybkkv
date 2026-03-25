import hashlib
from typing import Any, Dict, List, Optional, Tuple
import numpy as np


def extract_blocks_from_layer(
    kv_layer: Any,
    block_ids: List[int],
    attn_metadata: Optional[Any] = None,
    **kwargs
) -> List[Tuple[int, bytes, Dict[str, Any]]]:
    
    extracted_blocks = []
    
    try:
        if hasattr(kv_layer, 'key_cache') and hasattr(kv_layer, 'value_cache'):
            key_cache = kv_layer.key_cache
            value_cache = kv_layer.value_cache
            
            for block_id in block_ids:
                if block_id < len(key_cache):
                    k_block = key_cache[block_id]
                    v_block = value_cache[block_id]
                    
                    if hasattr(k_block, 'cpu'):
                        k_block = k_block.cpu().numpy()
                    if hasattr(v_block, 'cpu'):
                        v_block = v_block.cpu().numpy()
                    
                    k_bytes = k_block.tobytes()
                    v_bytes = v_block.tobytes()
                    combined_bytes = k_bytes + v_bytes
                    
                    meta = {
                        "k_shape": list(k_block.shape),
                        "v_shape": list(v_block.shape),
                        "dtype": str(k_block.dtype),
                    }
                    
                    extracted_blocks.append((block_id, combined_bytes, meta))
        else:
            raise NotImplementedError("Unsupported KV layer layout")
            
    except Exception as e:
        raise NotImplementedError(f"Block extraction failed: {str(e)}")
    
    return extracted_blocks


def inject_blocks_into_layer(
    kv_layer: Any,
    blocks: List[Tuple[int, bytes, Dict[str, Any]]],
    attn_metadata: Optional[Any] = None,
    **kwargs
) -> bool:
    
    try:
        if hasattr(kv_layer, 'key_cache') and hasattr(kv_layer, 'value_cache'):
            key_cache = kv_layer.key_cache
            value_cache = kv_layer.value_cache
            
            for block_id, block_bytes, meta in blocks:
                k_shape = tuple(meta["k_shape"])
                v_shape = tuple(meta["v_shape"])
                dtype = np.dtype(meta["dtype"])
                
                k_size = int(np.prod(k_shape)) * dtype.itemsize
                k_bytes = block_bytes[:k_size]
                v_bytes = block_bytes[k_size:]
                
                k_block = np.frombuffer(k_bytes, dtype=dtype).reshape(k_shape)
                v_block = np.frombuffer(v_bytes, dtype=dtype).reshape(v_shape)
                
                if hasattr(key_cache, '__setitem__'):
                    key_cache[block_id] = k_block
                    value_cache[block_id] = v_block
                else:
                    raise NotImplementedError("KV layer does not support block injection")
                    
            return True
        else:
            raise NotImplementedError("Unsupported KV layer layout")
            
    except Exception as e:
        raise NotImplementedError(f"Block injection failed: {str(e)}")


def serialize_block_tensor(tensor: Any) -> bytes:
    
    if hasattr(tensor, 'cpu'):
        tensor = tensor.cpu().numpy()
    elif not isinstance(tensor, np.ndarray):
        tensor = np.array(tensor)
    
    return tensor.tobytes()


def deserialize_block_tensor(block_bytes: bytes, shape: Tuple[int, ...], dtype: str) -> Any:
    
    np_dtype = np.dtype(dtype)
    tensor = np.frombuffer(block_bytes, dtype=np_dtype).reshape(shape)
    return tensor


def compute_block_checksum(block_bytes: bytes) -> str:
    
    return hashlib.md5(block_bytes).hexdigest()
