import xxhash


def canonical_key(
    tenant: str,
    model_id: str,
    version: str,
    tokenizer_id: str,
    prefix_hash: str,
    chunk_id: int,
    layer_group: str = "all",
) -> str:
    return f"{tenant}|{model_id}|{version}|{tokenizer_id}|{prefix_hash}|{chunk_id}|{layer_group}"


def hash_key(key: str) -> str:
    return xxhash.xxh3_128_hexdigest(key.encode())


def namespace_id(tenant: str, model_id: str, version: str, table: str = "default") -> str:
    return f"{tenant}:{model_id}:{version}:{table}"


def consistent_hash_key(namespace: str, key_hash: str) -> int:
    combined = f"{namespace}:{key_hash}"
    return xxhash.xxh3_64_intdigest(combined.encode())
