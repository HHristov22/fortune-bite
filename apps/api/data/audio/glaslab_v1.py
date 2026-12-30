"""Immutable GlasLab v1 cache identity shared by the runtime and migration 0006."""

import hashlib
import json
import unicodedata

from domain.speech_text import prepare_speech_v1

MODEL_REVISION = "glaslab-v1"
PROFILE = "glaslab-mp3-v1"


def raw_fingerprint(row):
    """The original migration 0006 key, before automatic speech preparation."""
    values = [
        str(row["event_id"]),
        str(row["fortune_id"]),
        row["content_version"],
        unicodedata.normalize("NFC", row["spoken_text"]),
        row["voice_id"],
        row["model_revision"],
        format(row["speed"], ".2f"),
        format(row["melody"], ".2f"),
        PROFILE,
    ]
    return hashlib.sha256(
        json.dumps(values, separators=(",", ":")).encode()
    ).hexdigest()


def fingerprint(row):
    """Key new jobs by the exact reading submitted to the speech service."""
    return raw_fingerprint(
        {**row, "spoken_text": prepare_speech_v1(row["spoken_text"])}
    )


def matches_fingerprint(row):
    # Existing v1 audio and pending jobs predate automatic reading preparation.
    recorded = row["fingerprint"]
    return recorded == fingerprint(row) or recorded == raw_fingerprint(row)


def reading(row):
    if row.get("fingerprint") and row["fingerprint"] == raw_fingerprint(row):
        # A retry of an older asset must render the original reading.
        return unicodedata.normalize("NFC", row["spoken_text"])
    return prepare_speech_v1(row["spoken_text"])


def catalog_key(row):
    identity = [
        "catalog-v1",
        str(row["builtin_id"]),
        row["spoken_text"],
        reading(row),
        row["voice_id"],
        row["model_revision"],
        PROFILE,
        format(row["speed"], ".2f"),
        format(row["melody"], ".2f"),
    ]
    digest = hashlib.sha256(json.dumps(identity, separators=(",", ":")).encode())
    return f"catalog-{digest.hexdigest()}.mp3"


def sample_key(voice: str) -> str:
    return f"sample-{MODEL_REVISION}-{PROFILE}-{voice}.mp3"
