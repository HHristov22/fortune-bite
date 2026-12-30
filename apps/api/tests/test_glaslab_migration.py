"""Rehearse the provider switch inside a disposable PostgreSQL schema."""

from pathlib import Path
from uuid import uuid4

from data.audio import queue as audio_queue
from data.database import runtime as core
from migrations.versions import glaslab


def test_replace_voices_preserves_draws_and_requeues_current_audio():
    assert core.local
    with core.engine.connect() as conn:
        schema = "switch_" + uuid4().hex
        conn.exec_driver_sql(f"CREATE SCHEMA {schema}")
        conn.exec_driver_sql(f"SET LOCAL search_path TO {schema}")
        for script in ("initial.sql", "multiple.sql", "voice_catalog.sql"):
            conn.exec_driver_sql(Path(glaslab.__file__).with_name(script).read_text())
        conn.exec_driver_sql("""
            INSERT INTO users(email, first_name, middle_name, last_name, username)
            VALUES ('owner@example.test','A','B','C','abc0001');
            INSERT INTO groups(name, default_voice_id, default_target_count, default_source_mode)
            VALUES ('Тест','woman2',1,'manual');
            INSERT INTO memberships(group_id, user_id, role)
            SELECT g.id, u.id, 'owner' FROM groups g CROSS JOIN users u;
            INSERT INTO events(group_id,created_by,title,target_count,source_mode,voice_id,model_revision,status,audio_mode)
            SELECT group_id,user_id,v.title,1,'manual','man3','legacy',v.status,v.mode
            FROM memberships CROSS JOIN (VALUES
                ('published','open','required'), ('waiting','ready','required'),
                ('draft','draft','required'), ('silent','ready','text_only')
            ) AS v(title,status,mode);
            INSERT INTO fortunes(event_id,group_id,author_id,display_text,spoken_text,normalized_key)
            SELECT id,group_id,created_by,'Радост!','Радост!','радост!' FROM events;
            INSERT INTO event_participants(event_id,user_id,group_id)
            SELECT id,created_by,group_id FROM events WHERE title='published';
            INSERT INTO draws(event_id,user_id,fortune_id)
            SELECT event_id,user_id,f.id FROM event_participants JOIN fortunes f USING(event_id);
            INSERT INTO audio_assets(event_id,fortune_id,fingerprint,status,object_key,duration_ms)
            SELECT event_id,fortune_id,'old','ready','old.mp3',400 FROM draws;
            INSERT INTO audio_assets(event_id,fortune_id,fingerprint)
            SELECT e.id,f.id,'pending' FROM events e JOIN fortunes f ON f.event_id=e.id WHERE title='waiting';
            INSERT INTO jobs(asset_id,status,lease_token,lease_until)
            SELECT id,'running',gen_random_uuid(),now()+interval '1 minute' FROM audio_assets WHERE status='pending';
        """)
        before = conn.exec_driver_sql("SELECT * FROM draws").one()
        glaslab.migrate(conn)
        assert before == conn.exec_driver_sql("SELECT * FROM draws").one()
        assert (
            conn.exec_driver_sql("SELECT default_voice_id FROM groups").scalar_one()
            == "vera"
        )
        assert (
            conn.exec_driver_sql("SELECT DISTINCT voice_id FROM events").scalar_one()
            == "yavor"
        )
        assert (
            conn.exec_driver_sql(
                "SELECT status FROM events WHERE title='waiting'"
            ).scalar_one()
            == "preparing"
        )
        assert (
            conn.exec_driver_sql(
                "SELECT status FROM events WHERE title='silent'"
            ).scalar_one()
            == "ready"
        )
        assert (
            conn.exec_driver_sql(
                "SELECT count(*) FROM jobs WHERE status='cancelled'"
            ).scalar_one()
            == 1
        )
        assert (
            conn.exec_driver_sql(
                "SELECT count(*) FROM jobs WHERE status='queued'"
            ).scalar_one()
            == 2
        )
        (row,) = audio_queue.versions(conn, before.event_id)
        assert row["status"] == "pending" and row["model_revision"] == "glaslab-v1"
        assert row["fingerprint"] == glaslab.fingerprint(row)
        assert audio_queue.fingerprint(row) == row["fingerprint"]
        conn.rollback()
