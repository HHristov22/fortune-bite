import hashlib


def digest(value: str):
    return hashlib.sha256(value.encode()).digest()
