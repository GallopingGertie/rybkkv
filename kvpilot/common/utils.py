import hashlib
from typing import Any


def deterministic_bytes(seed: str, size: int) -> bytes:
    result = bytearray()
    counter = 0
    while len(result) < size:
        h = hashlib.sha256(f"{seed}:{counter}".encode()).digest()
        result.extend(h)
        counter += 1
    return bytes(result[:size])


def format_bytes(num_bytes: int) -> str:
    for unit in ["B", "KiB", "MiB", "GiB", "TiB"]:
        if num_bytes < 1024.0:
            return f"{num_bytes:.2f} {unit}"
        num_bytes /= 1024.0
    return f"{num_bytes:.2f} PiB"
