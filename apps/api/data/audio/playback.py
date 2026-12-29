"""Read-only adapter for bounded playback of authorized recordings."""

from data.audio import formats, storage
from data.audio.queue import STORAGE_ERRORS
from data.audio.queue import sample_key as sample_key


def samples() -> set[str]:
    try:
        return storage.samples()
    except STORAGE_ERRORS:
        return set()


def media_type(key: str) -> str:
    return formats.registry.media_type(key)


def size(key: str) -> int:
    try:
        total = storage.size(key)
    except FileNotFoundError:
        raise
    except STORAGE_ERRORS as exc:
        raise OSError from exc
    if not 0 < total <= storage.MAX_BYTES:
        raise FileNotFoundError
    return total


def read(key: str, start: int, end: int) -> bytes:
    try:
        data = storage.read(key, start, end)
    except FileNotFoundError:
        raise
    except STORAGE_ERRORS as exc:
        raise OSError from exc
    if len(data) != end - start + 1:
        raise OSError
    return data
