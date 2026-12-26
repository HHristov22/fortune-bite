"""Rehearse the live membership migration with existing operational records."""

from pathlib import Path
from uuid import uuid4

from alembic.migration import MigrationContext
from alembic.operations import Operations

import core
from migrations.versions import membership, table_access


def test_existing_draws_and_memories_survive_replacing_lists():
    assert core.local
    with core.engine.connect() as conn:
        schema = "members_" + uuid4().hex
        conn.exec_driver_sql(f"CREATE SCHEMA {schema}")
        conn.exec_driver_sql(f"SET LOCAL search_path TO {schema}")
        directory = Path(membership.__file__).parent
        for migration in (
            "initial",
            "multiple",
            "glaslab",
            "occasion",
            "history",
            "retention",
            "automation",
        ):
            conn.exec_driver_sql((directory / f"{migration}.sql").read_text())
        conn.exec_driver_sql("""
            INSERT INTO users(email,first_name,middle_name,last_name,username) VALUES
                ('owner@example.test','A','B','C','abc0001'),('member@example.test','D','E','F','def0002');
            INSERT INTO groups(name,default_voice_id,default_target_count,default_source_mode)
                VALUES ('Тест','lora',2,'manual');
            INSERT INTO memberships(group_id,user_id,role)
                SELECT g.id,u.id,CASE WHEN u.username='abc0001' THEN 'owner' ELSE 'member' END
                FROM groups g CROSS JOIN users u;
            INSERT INTO events(group_id,created_by,title,target_count,source_mode,voice_id,model_revision,status,audio_mode)
                SELECT group_id,user_id,'Коледа',2,'manual','lora','unprepared','open','text_only'
                FROM memberships WHERE role='owner';
            INSERT INTO fortunes(event_id,group_id,author_id,display_text,normalized_key)
                SELECT e.id,e.group_id,e.created_by,t,t FROM events e CROSS JOIN (VALUES('a'),('b')) f(t);
            INSERT INTO event_participants(event_id,user_id,group_id)
                SELECT e.id,m.user_id,m.group_id FROM events e JOIN memberships m USING(group_id) WHERE role='member';
            INSERT INTO draws(event_id,user_id,fortune_id)
                SELECT event_id,user_id,f.id FROM event_participants JOIN fortunes f USING(event_id) WHERE display_text='a';
            UPDATE memberships SET status='removed' WHERE role='member';
        """)
        before = conn.exec_driver_sql("select * from personal_fortunes").all()
        conn.exec_driver_sql((directory / "membership.sql").read_text())
        assert (
            len(before) == 1
            and conn.exec_driver_sql("select * from personal_fortunes").all() == before
        )
        assert (
            conn.exec_driver_sql(
                "select count(*) from draws join memberships using(group_id,user_id) where status='removed'"
            ).scalar()
            == 1
        )
        conn.exec_driver_sql("""
            UPDATE memberships SET status='active',role='admin' WHERE role='member';
            UPDATE events SET ends_at='2099-12-24 13:15+02',
                writing_host_id=(SELECT user_id FROM memberships WHERE role='admin'),
                writer_mode='self';
            INSERT INTO events(group_id,created_by,title,target_count,source_mode,voice_id,model_revision,ends_at)
                SELECT group_id,user_id,'Преди полунощ',1,'manual','lora','unprepared','2099-12-25 00:00+02'
                FROM memberships WHERE role='owner';
        """)
        with Operations.context(MigrationContext.configure(conn)):
            table_access.upgrade()
        assert conn.exec_driver_sql("select count(email) from users").scalar() == 2
        assert (
            conn.exec_driver_sql(
                "select count(*) from memberships where role='member'"
            ).scalar()
            == 1
        )
        assert (
            conn.exec_driver_sql(
                "select count(*) from events where ends_at='2099-12-25 00:00+02'"
            ).scalar()
            == 2
        )
        assert conn.exec_driver_sql(
            "select writing_host_id=created_by from events where title='Коледа'"
        ).scalar()
        assert conn.exec_driver_sql("select * from personal_fortunes").all() == before
        conn.exec_driver_sql("""
            INSERT INTO draws(event_id,user_id,fortune_id)
                SELECT event_id,author_id,id FROM fortunes WHERE display_text='b';
            DELETE FROM events;
        """)
        assert conn.exec_driver_sql("select count(*) from draws").scalar() == 0
        assert (
            conn.exec_driver_sql("select count(*) from personal_fortunes").scalar() == 2
        )
