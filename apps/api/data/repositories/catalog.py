"""Seed an empty catalog. Existing PostgreSQL content is owned by the operator."""

import json
from pathlib import Path
from uuid import UUID, uuid5

from sqlalchemy import Connection, text

from data.projections import scalar

NAMESPACE = UUID("ed230fce-ee2d-44c2-953d-b5cb22b82f08")


def import_catalog(conn: Connection) -> int:
    conn.execute(text("LOCK TABLE builtin_fortunes IN SHARE ROW EXCLUSIVE MODE"))
    count = conn.execute(
        text(
            "SELECT count(*) AS total,count(*) FILTER (WHERE active) AS active FROM builtin_fortunes"
        )
    ).one()
    if count.total:
        return scalar(int, count.active)

    records = json.loads(
        (Path(__file__).parents[2] / "builtin.bg.json").read_text(encoding="utf-8")
    )
    if not records:
        raise ValueError("Empty seed catalog")
    conn.execute(
        text("""INSERT INTO builtin_fortunes(id,display_text,spoken_text)
                VALUES(:id,:display,:spoken)"""),
        [
            {
                "id": uuid5(NAMESPACE, record["code"]),
                "display": record["display_text"],
                "spoken": record.get("spoken_text"),
            }
            for record in records
        ],
    )
    # A new development database must never cause a paid batch on worker startup.
    conn.execute(text("UPDATE builtin_recordings SET check_only=true"))
    return len(records)
