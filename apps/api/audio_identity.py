"""Immutable GlasLab v1 cache identity shared by the runtime and migration 0006."""

import hashlib
import json
import unicodedata

MODEL_REVISION = "glaslab-v1"
PROFILE = "glaslab-mp3-v1"


def fingerprint(row):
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
