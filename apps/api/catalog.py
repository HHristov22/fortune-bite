"""Run 'uv run python -m catalog' from apps/api after migrations."""

import hashlib
import json
from pathlib import Path
from unicodedata import normalize
from uuid import UUID, uuid5

from sqlalchemy import text

from core import engine

NAMESPACE = UUID("ed230fce-ee2d-44c2-953d-b5cb22b82f08")


def canonical(value: str) -> str:
    normalized = " ".join(normalize("NFC", value).split()).casefold()
    return hashlib.sha256(normalized.encode()).hexdigest()


def import_catalog(conn):
    records = json.loads(
        Path(__file__).with_name("builtin.bg.json").read_text(encoding="utf-8")
    )
    data = []
    for record in records:
        display = record["display_text"].strip()
        spoken = record.get("spoken_text", display).strip()
        if not (1 <= len(display) <= 400 and 1 <= len(spoken) <= 400):
            raise ValueError(f"Invalid length for {record['code']}")
        data.append(
            {
                "id": uuid5(NAMESPACE, record["code"]),
                "display": display,
                "spoken": spoken,
                "key": canonical(display),
            }
        )
    if len({r["key"] for r in data}) != len(data) or len(
        {r["id"] for r in data}
    ) != len(data):
        raise ValueError("Duplicate code or text")
    conn.execute(
        text("""INSERT INTO builtin_fortunes(id,display_text,spoken_text,normalized_key)
        VALUES(:id,:display,:spoken,:key) ON CONFLICT(id) DO UPDATE SET
        display_text=excluded.display_text, spoken_text=excluded.spoken_text,
        normalized_key=excluded.normalized_key,active=true"""),
        data,
    )
    return len(data)


if __name__ == "__main__":
    with engine.begin() as conn:
        count = import_catalog(conn)
    print(f"Imported {count} fortunes.")
