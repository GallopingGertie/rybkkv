import hashlib
from typing import List, Optional
from kvpilot.common.models import BlockKey


def compute_request_key(
    token_ids: List[int],
    *,
    prefix_only: bool = False,
    mm_hashes: Optional[List[str]] = None
) -> str:
    if prefix_only:
        token_bytes = bytes(token_ids)
    else:
        token_bytes = bytes(token_ids)
    
    hasher = hashlib.sha256()
    hasher.update(token_bytes)
    
    if mm_hashes:
        for mm_hash in mm_hashes:
            hasher.update(mm_hash.encode())
    
    return hasher.hexdigest()[:32]


def build_request_prefix_key(token_ids: List[int], block_size: int) -> str:
    prefix_length = (len(token_ids) // block_size) * block_size
    if prefix_length == 0:
        return ""
    
    prefix_token_ids = token_ids[:prefix_length]
    return compute_request_key(prefix_token_ids, prefix_only=True)


def build_block_keys_for_layer(
    *,
    tenant: str,
    namespace: str,
    model_fingerprint: str,
    request_key: str,
    layer_name: str,
    block_ids: List[int],
    block_size_tokens: int,
    token_start_offset: int = 0,
    kv_group_id: int = 0,
    is_prefill: bool = True,
) -> List[BlockKey]:
    block_keys = []
    
    for block_id in block_ids:
        token_start = token_start_offset + block_id * block_size_tokens
        token_end = token_start + block_size_tokens
        
        block_key = BlockKey(
            tenant=tenant,
            namespace=namespace,
            model_fingerprint=model_fingerprint,
            request_key=request_key,
            layer_name=layer_name,
            block_id=block_id,
            chunk_id=0,
            is_prefill=is_prefill,
            token_start=token_start,
            token_end=token_end,
            kv_group_id=kv_group_id,
        )
        block_keys.append(block_key)
    
    return block_keys


def build_request_prefix(
    namespace: str,
    request_key: str,
) -> str:
    return f"{namespace}:{request_key}"
