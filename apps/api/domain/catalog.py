import hashlib
from unicodedata import normalize


def canonical(value: str) -> str:
    normalized = " ".join(normalize("NFC", value).split()).casefold()
    return hashlib.sha256(normalized.encode()).hexdigest()
