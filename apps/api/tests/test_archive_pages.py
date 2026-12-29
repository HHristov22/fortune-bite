"""Keyset archive pages preserve the old list and stay scoped to the table."""

from sqlalchemy import text
from test_groups import household

from data.database import runtime as core
from presentation.routers import events


def test_archive_pages():
    with household(events.router) as (clients, users):
        host = clients["maria"]
        created = host.post("/groups", json={"name": "Архив"}).json()
        group, current = created["id"], created["event_id"]
        path = f"/groups/{group}/events"
        # Equal deadlines exercise the UUID tie-break. An expired draft is
        # readable; a published event past its retention deadline is not.
        with core.engine.begin() as conn:
            conn.execute(
                text("""INSERT INTO events
                    (group_id,created_by,title,target_count,voice_id,model_revision,
                     legacy_extra,status,ends_at,closed_at)
                    SELECT g.id,:u,'Повод',1,default_voice_id,'unprepared',true,
                       CASE WHEN i=1 THEN 'draft' ELSE 'closed' END,
                       CASE WHEN i=21 THEN now()-interval '100 days' ELSE now()-interval '1 day' END,
                       CASE WHEN i=21 THEN now()-interval '100 days' WHEN i<>1 THEN now()-interval '1 day' END
                    FROM groups g CROSS JOIN generate_series(1,21) i WHERE g.id=:g"""),
                {"g": group, "u": users["maria"]["id"]},
            )
        assert host.get(f"/groups/{group}").json()["has_legacy"]
        assert host.get(f"/events/{current}/contributions/me").json()["has_legacy"]
        legacy = host.get(path).json()
        assert len(legacy) == 21
        assert [row["id"] for row in host.get(path + "?view=current").json()] == [
            current
        ]
        first = host.get(path + "?view=past").json()
        assert len(first["items"]) == 10
        assert first["next_before"] == first["items"][-1]["id"]
        cursor = first["next_before"]
        second = host.get(path + f"?view=past&before={cursor}").json()
        assert len(second["items"]) == 10
        assert second["next_before"] is None
        past = first["items"] + second["items"]
        assert all(row["read_only"] for row in past)
        assert [row["id"] for row in past] == sorted(
            (row["id"] for row in legacy if row["read_only"]), reverse=True
        )
        assert host.get(path + f"?view=current&before={cursor}").status_code == 422
        assert clients["outsider"].get(path + "?view=past").status_code == 404
        other = host.post("/groups", json={"name": "Друг архив"}).json()["id"]
        assert host.get(f"/groups/{other}/events?view=past&before={cursor}").json() == {
            "items": [],
            "next_before": None,
        }
