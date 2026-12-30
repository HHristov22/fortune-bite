"""Rehearse the live membership migration with existing operational records."""

from pathlib import Path
from uuid import uuid4

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy.exc import IntegrityError

from data.database import runtime as core
from migrations.versions import (
    account_recovery,
    audio_maintenance,
    avatars,
    catalog_proposals,
    feedback,
    fortune_recaps,
    immutable_deadline,
    inbox_notifications,
    membership,
    moderation,
    one_table,
    passwords,
    prepare_simplification,
    references,
    registration,
    release_email,
    signup_codes,
    simplify_data,
    table_access,
    table_notifications,
)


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
            passwords.upgrade()
            account_recovery.upgrade()
            conn.exec_driver_sql("""
                INSERT INTO otp_challenges(email,purpose,code_digest,expires_at)
                VALUES ('member@example.test','login','old',now()+interval '1 minute');
                INSERT INTO otp_challenges(email,purpose,code_digest,expires_at,reset_user_id)
                SELECT email,'reset','current',now()+interval '10 minutes',id
                FROM users WHERE username='abc0001';
                INSERT INTO sessions(user_id,token_digest,csrf_digest,expires_at)
                SELECT id,'session','csrf',now()+interval '168 hours'
                FROM users WHERE username='abc0001';
            """)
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
        with Operations.context(MigrationContext.configure(conn)):
            # An old code must block the transition, never be treated as a reset.
            with pytest.raises(IntegrityError), conn.begin_nested():
                prepare_simplification.upgrade()
            conn.exec_driver_sql(
                "DELETE FROM otp_challenges WHERE purpose='login' AND revoked_at IS NOT NULL"
            )
            prepare_simplification.upgrade()
            simplify_data.upgrade()
        assert (
            conn.exec_driver_sql(
                "select count(*) from sessions where revoked_at is null"
            ).scalar()
            == 1
        )
        assert (
            conn.exec_driver_sql(
                "select count(*) from otp_challenges where reset_user_id is not null and code_digest='current' and revoked_at is null"
            ).scalar()
            == 1
        )
        with pytest.raises(IntegrityError), conn.begin_nested():
            conn.exec_driver_sql("""INSERT INTO otp_challenges(email,code_digest,expires_at,reset_user_id)
                SELECT email,'second',expires_at,reset_user_id FROM otp_challenges""")
        assert conn.exec_driver_sql("select * from personal_fortunes").all() == before
        assert (
            conn.exec_driver_sql("""SELECT count(*) FROM information_schema.columns
            WHERE table_schema=current_schema() AND column_name IN
            ('source_mode','writing_host_id','last_active_at','default_target_count','default_source_mode','purpose')
            AND table_name IN ('groups','users','events','otp_challenges')""").scalar()
            == 0
        )
        # A legacy, already purged memory must stay readable without guessing
        # a table ID by name. New draws remain joined to the original piece.
        conn.exec_driver_sql("""
            INSERT INTO personal_fortunes(draw_id,recipient_id,event_id,event_title,group_name,display_text,drawn_at,source)
            SELECT gen_random_uuid(),id,gen_random_uuid(),'Стар повод','Тест','преди',now(),'manual'
            FROM users WHERE username='abc0001';
            UPDATE users SET email=NULL WHERE username='def0002';
        """)
        with Operations.context(MigrationContext.configure(conn)):
            for step in (
                avatars,
                registration,
                inbox_notifications,
                moderation,
                references,
                release_email,
                audio_maintenance,
            ):
                step.upgrade()
            before = dict(conn.exec_driver_sql("SELECT id,title FROM events").all())
            conn.exec_driver_sql("""
                INSERT INTO groups(name,default_voice_id,archived_at)
                VALUES ('Empty','lora',NULL),('Archived','lora',now()),
                       ('History','lora',NULL),('Single','lora',NULL);
                INSERT INTO memberships(group_id,user_id,role)
                SELECT g.id,u.id,'owner' FROM groups g CROSS JOIN users u
                WHERE g.name<>'Тест' AND u.username='abc0001';
                INSERT INTO archived_occasions(id,group_id,title)
                SELECT gen_random_uuid(),id,'Previous' FROM groups WHERE name='History';
                INSERT INTO events(group_id,created_by,title,target_count,voice_id,model_revision,status,ends_at)
                SELECT g.id,m.user_id,'Old title',1,'lora','unprepared','collecting',now()+interval '1 day'
                FROM groups g JOIN memberships m ON m.group_id=g.id WHERE g.name='Single';
            """)
            one_table.upgrade()
            conn.exec_driver_sql("""
                INSERT INTO fortune_proposals(event_id,group_id,user_id,display_text,normalized_key)
                SELECT id,group_id,created_by,'Ръчно предложение',repeat('b',64) FROM events WHERE title='Empty'
            """)
            catalog_proposals.upgrade()
            feedback.upgrade()
            signup_codes.upgrade()
            deadlines = dict(
                conn.exec_driver_sql("SELECT id,ends_at FROM events").all()
            )
            immutable_deadline.upgrade()
            assert deadlines == dict(
                conn.exec_driver_sql("SELECT id,ends_at FROM events").all()
            )
            with (
                pytest.raises(IntegrityError, match="recorded deadline"),
                conn.begin_nested(),
            ):
                conn.exec_driver_sql(
                    "UPDATE events SET ends_at=ends_at+interval '1 day' WHERE ends_at IS NOT NULL"
                )
            immutable_deadline.downgrade()
            immutable_deadline.upgrade()
            table_notifications.upgrade()
            table_notifications.downgrade()
            table_notifications.upgrade()
            fortune_recaps.upgrade()
            fortune_recaps.downgrade()
            fortune_recaps.upgrade()
            assert not conn.exec_driver_sql("""
                SELECT 1 FROM events WHERE recap_pending IS DISTINCT FROM
                (status <> 'closed' AND (ends_at IS NULL OR ends_at > now()))
            """).first()
            assert deadlines == dict(
                conn.exec_driver_sql("SELECT id,ends_at FROM events").all()
            )
            assert conn.exec_driver_sql(
                "SELECT display_text,builtin_id FROM fortune_proposals"
            ).one() == ("Ръчно предложение", None)
            with pytest.raises(IntegrityError), conn.begin_nested():
                conn.exec_driver_sql(
                    "UPDATE fortune_proposals SET builtin_id=gen_random_uuid()"
                )
            assert (
                dict(
                    conn.exec_driver_sql("""
                SELECT e.id,e.title FROM events e JOIN groups g ON e.group_id=g.id WHERE g.name='Тест'
            """).all()
                )
                == before
            )
            assert set(
                conn.exec_driver_sql("""
                SELECT g.name,e.title,e.legacy_extra FROM events e JOIN groups g ON e.group_id=g.id
            """)
            ) == {
                ("Тест", "Коледа", False),
                ("Тест", "Преди полунощ", True),
                ("Empty", "Empty", False),
                ("Single", "Single", False),
            }
            assert (
                conn.exec_driver_sql("""
                SELECT count(*) FROM events WHERE title='Empty' AND status='collecting'
                  AND writer_mode='review' AND ends_at > now()
            """).scalar()
                == 1
            )
            conn.exec_driver_sql(
                "DELETE FROM archived_occasions WHERE title='Previous'"
            )
        assert (
            conn.exec_driver_sql(
                "select count(*) from users where email_verified"
            ).scalar()
            == 1
        )
        assert (
            conn.exec_driver_sql(
                "select count(*) from otp_challenges where code_digest='current' and revoked_at is null"
            ).scalar()
            == 1
        )
        assert (
            conn.exec_driver_sql(
                "select count(*) from archived_occasions where group_id is null and legacy_group_name='Тест'"
            ).scalar()
            == 1
        )
        assert (
            conn.exec_driver_sql(
                "select count(*) from personal_fortunes where fortune_id is not null and archived_text is null"
            ).scalar()
            == 1
        )
        assert (
            conn.exec_driver_sql(
                "select count(*) from fortunes where length(normalized_key)=64"
            ).scalar()
            == 2
        )
        conn.exec_driver_sql("""
            INSERT INTO draws(event_id,user_id,fortune_id)
                SELECT event_id,author_id,id FROM fortunes WHERE display_text='b';
        """)
        with pytest.raises(IntegrityError), conn.begin_nested():
            conn.exec_driver_sql("UPDATE fortunes SET display_text='modified'")
        conn.exec_driver_sql("DELETE FROM events")
        assert conn.exec_driver_sql("select count(*) from draws").scalar() == 0
        assert {
            r[0]
            for r in conn.exec_driver_sql("select archived_text from personal_fortunes")
        } == {"a", "b", "преди"}
        assert (
            conn.exec_driver_sql("select count(*) from archived_occasions").scalar()
            == 2
        )
        conn.exec_driver_sql("DELETE FROM personal_fortunes")
        assert (
            conn.exec_driver_sql("select count(*) from archived_occasions").scalar()
            == 0
        )
