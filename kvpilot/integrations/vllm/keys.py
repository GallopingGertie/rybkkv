import hashlib
from typing import List, Optional, Any
from kvpilot.common.models import BlockKey


def compute_request_key(
    prompt_token_ids: List[int],
    mm_hashes: Optional[List[str]] = None,
    extra_salt: Optional[str] = None
) -> str:
    token_bytes = bytes(prompt_token_ids)
    
    hasher = hashlib.sha256()
    hasher.update(token_bytes)
    
    if mm_hashes:
        for mm_hash in mm_hashes:
            hasher.update(mm_hash.encode())
    
    if extra_salt:
        hasher.update(extra_salt.encode())
    
    return hasher.hexdigest()[:32]


def build_block_keys_for_layer(
    tenant: str,
    namespace: str,
    model_fingerprint: str,
    request_key: str,
    layer_name: str,
    block_ids: List[int],
    is_prefill: bool = True,
    chunk_id: int = 0,
) -> List[BlockKey]:
    
    block_keys = []
    for block_id in block_ids:
        block_key = BlockKey(
            tenant=tenant,
            namespace=namespace,
            model_fingerprint=model_fingerprint,
            request_key=request_key,
            layer_name=layer_name,
            block_id=block_id,
            chunk_id=chunk_id,
            is_prefill=is_prefill,
            token_start=block_id * 16,
            token_end=(block_id + 1) * 16,
        )
        block_keys.append(block_key)
    
    return block_keys


def build_request_prefix_key(
    namespace: str,
    request_key: str,
) -> str:
    return f"{namespace}:{request_key}"
