import hashlib


def digest(value: str) -> bytes:
    return hashlib.sha256(value.encode()).digest()
