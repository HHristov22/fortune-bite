"""Only the isolated QA database and local Mailpit may receive test recaps."""

import smtplib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from unittest.mock import patch
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from config.settings import env, local
from data.database.runtime import engine
from data.jobs import maintenance, recaps
from data.mail import delivery
from data.mail.recap import recap_letter
from data.repositories.invitations import PostgresInvitationRepository
from main import app


@pytest.fixture
def table():
    assert local and env["MAIL_BACKEND"] == "mailpit"
    group, event = uuid4(), uuid4()
    members = [uuid4() for _ in range(5)]
    midnight = datetime.now(ZoneInfo("Europe/Sofia")).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    args = dict(g=group, e=event, owner=members[0], end=midnight)
    with engine.begin() as conn:
        for i, member in enumerate(members):
            row = dict(
                **args,
                u=member,
                email=f"{member}@example.test",
                name=f"rct{i:04d}",
                first=["Яна", "Иво", "Сия", "Вера", "Ники"][i],
                verified=i != 3,
                avatar=i + 1,
            )
            conn.execute(
                text("""
                INSERT INTO users(id,email,email_verified,username,first_name,middle_name,last_name,avatar_id,gender)
                VALUES(:u,:email,:verified,:name,:first,'Лично','Попов',:avatar,'male')
            """),
                row,
            )
            if i == 0:
                conn.execute(
                    text("""
                    INSERT INTO groups(id,name,default_voice_id) VALUES(:g,'Празник','lora')
                """),
                    args,
                )
            conn.execute(
                text("""
                INSERT INTO memberships(group_id,user_id,role,created_at,status)
                VALUES(:g,:u,:role,:end-interval '2 days',:status)
            """),
                dict(
                    **row,
                    role="member" if i else "owner",
                    status="removed" if i == 4 else "active",
                ),
            )
        conn.execute(
            text("""
            INSERT INTO events(id,group_id,created_by,title,target_count,status,starts_at,ends_at,voice_id,model_revision,audio_mode)
            VALUES(:e,:g,:owner,'Празник',4,'open',:end-interval '1 day',:end,'lora','test','text_only')
        """),
            args,
        )
        # Deliberately insert out of order. The first member draws twice.
        for n, i in [(3, 0), (2, 1), (1, 0), (4, 1)]:
            row = dict(
                **args,
                f=uuid4(),
                u=members[i],
                fortune=f"Късмет {n}",
                n=n,
                hidden=n == 4,
            )
            conn.execute(
                text("""
                INSERT INTO fortunes(id,event_id,group_id,author_id,display_text,spoken_text,normalized_key)
                VALUES(:f,:e,:g,:owner,:fortune,:fortune,repeat(cast(:n AS text),64))
            """),
                row,
            )
            conn.execute(
                text("""
                INSERT INTO draws(event_id,user_id,fortune_id,request_id,drawn_at,hidden_at)
                VALUES(:e,:u,:f,gen_random_uuid(),:end-interval '1 hour'+:n*interval '1 second',
                       CASE WHEN :hidden THEN now() END)
            """),
                row,
            )
    try:
        yield group, event, members
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM events WHERE group_id=:g"), args)
            conn.execute(text("DELETE FROM memberships WHERE group_id=:g"), args)
            conn.execute(text("DELETE FROM groups WHERE id=:g"), args)
            conn.execute(
                text("DELETE FROM users WHERE id=ANY(:ids)"), dict(ids=members)
            )


def states(event):
    with engine.connect() as conn:
        return {
            u: (s, a)
            for u, s, a in conn.execute(
                text("""
            SELECT user_id,state,attempts FROM recap_outbox WHERE event_id=:e
        """),
                dict(e=event),
            )
        }


def test_midnight_and_catchup_send_private_copies_once(table, monkeypatch):
    _, event, members = table
    token = uuid4().hex
    monkeypatch.setenv("CRON_SECRET", token)
    monkeypatch.setenv("AUDIO_TICK_SECRET", token)
    headers = {"authorization": "Bearer " + token}
    with TestClient(app) as client:
        path = "/api/v1/maintenance/audio-"
        assert client.get(path + "winter").status_code == 403
        assert not states(event)
        for job in ("winter", "summer", "tick"):
            response = client.get(path + job, headers=headers)
            assert response.status_code == 200
    assert states(event) == {u: ("sent", 1) for u in members[:3]}
    addresses = {f"{u}@example.test" for u in members}
    with httpx.Client(
        base_url="http://127.0.0.1:8025/api/v1/", trust_env=False
    ) as mail:
        messages = [
            mail.get("message/" + m["ID"]).json()
            for m in mail.get("messages?limit=100").json()["messages"]
            if any(to["Address"] in addresses for to in m["To"])
        ]
    assert len(messages) == 3
    assert {m["To"][0]["Address"] for m in messages} == {
        f"{u}@example.test" for u in members[:3]
    }
    assert len({m["MessageID"] for m in messages}) == 3
    for m in messages:
        assert len(m["To"]) == 1 and not m["Cc"] and not m["Bcc"]
        assert m["Subject"] == "Късметите от „Празник“ 🥧"
        assert len(m["Inline"]) == 4
        assert all("cid:" + img["ContentID"] in m["HTML"] for img in m["Inline"])
        for key in ("HTML", "Text"):
            body = m[key]
            assert body == messages[0][key]
            assert (
                body.index("Късмет 1") < body.index("Късмет 2") < body.index("Късмет 3")
            )
            assert body.count("От Яна Попов") == 3
            assert body.count("Яна Попов") == 5 and body.count("Иво Попов") == 1
            assert (
                body.index("Късмет 1")
                < body.index("От Яна Попов")
                < body.index("Късмет 2")
            )
            assert not any(
                term in body
                for term in ("Лично", "rct0", "@example.test", "Късмет 4", "Сия")
            )


def close_event(event):
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE events SET status='closed',closed_at=ends_at WHERE id=:e"),
            dict(e=event),
        )


def due_now(event):
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE recap_outbox SET due_at=now() WHERE event_id=:e AND due_at IS NOT NULL"
            ),
            dict(e=event),
        )


def test_parallel_claims_separate_retry_and_ambiguous_smtp(table):
    _, event, members = table
    close_event(event)

    def send(email, letter, **kwargs):
        if email.startswith(str(members[0])):
            raise smtplib.SMTPResponseException(450, b"later")
        if email.startswith(str(members[1])):
            raise delivery.DeliveryUnknown

    with patch.object(delivery, "deliver", side_effect=send) as transport:
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda _: recaps.drain(), range(4)))
        assert transport.call_count == 3
        assert states(event) == {
            members[0]: ("pending", 1),
            members[1]: ("unknown", 1),
            members[2]: ("sent", 1),
        }
        first = next(
            c for c in transport.call_args_list if c.args[0].startswith(str(members[0]))
        )
        due_now(event)
        transport.side_effect = None
        recaps.drain()
        assert transport.call_count == 4 and first.kwargs == transport.call_args.kwargs
        assert states(event)[members[0]] == ("sent", 2)
        with engine.begin() as conn:
            conn.execute(
                text(
                    "UPDATE recap_outbox SET created_at=now()-interval '49 hours' WHERE event_id=:e"
                ),
                dict(e=event),
            )
        maintenance.prune()
        recaps.drain()
        assert not states(event) and transport.call_count == 4


def test_recheck_memberships_and_interrupted_delivery(table):
    group, event, members = table
    close_event(event)
    with Session(engine) as session, session.begin():
        assert PostgresInvitationRepository(session).activate(group, members[4])
    recaps.enqueue()
    assert len(states(event)) == 3
    with Session(engine) as session, session.begin():
        session.execute(
            text(
                "UPDATE memberships SET status='removed' WHERE group_id=:g AND user_id=ANY(:ids)"
            ),
            dict(g=group, ids=members[1:3]),
        )
        assert PostgresInvitationRepository(session).activate(group, members[2])
        session.execute(
            text("""UPDATE recap_outbox SET attempts=1,state='sending',backend='mailpit'
                           WHERE event_id=:e AND user_id=:u"""),
            dict(e=event, u=members[0]),
        )
    with patch.object(delivery, "deliver") as transport:
        recaps.drain()
        transport.assert_not_called()
    assert states(event) == {
        members[0]: ("unknown", 1),
        members[1]: ("cancelled", 0),
        members[2]: ("cancelled", 0),
    }


def test_manual_close_and_open_event_do_not_send(table):
    _, event, _ = table
    recaps.enqueue()
    assert not states(event)
    with engine.begin() as conn:
        conn.execute(
            text("""UPDATE events SET status='closed',closed_at=ends_at-interval '10 minutes'
                           WHERE id=:e"""),
            dict(e=event),
        )
    recaps.enqueue()
    assert not states(event)


def test_local_gmail_never_sends_recaps_and_deleted_event_cancels(table, monkeypatch):
    _, event, _ = table
    close_event(event)
    monkeypatch.setenv("MAIL_BACKEND", "gmail")
    monkeypatch.setattr(recaps, "configured", lambda: True)
    with patch.object(delivery, "deliver") as transport:
        recaps.drain()
        assert len(states(event)) == 3 and set(states(event).values()) == {
            ("pending", 0)
        }
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM events WHERE id=:e"), dict(e=event))
        assert not states(event)
        transport.assert_not_called()


@pytest.mark.parametrize(
    "instant,day",
    [
        ("2026-03-29T21:00:00+00:00", "29 март 2026 г."),
        ("2026-10-25T22:00:00+00:00", "25 октомври 2026 г."),
        ("2026-12-31T22:00:00+00:00", "31 декември 2026 г."),
    ],
)
def test_local_day_escaped_content_and_long_tables(instant, day):
    end = datetime.fromisoformat(instant)
    for count in (0, 1, 200):
        letter = recap_letter(
            "Име <&>\nНова година",
            end,
            [
                dict(
                    name="Иво <b>",
                    author_name="Яна <b>",
                    avatar_id=5,
                    display_text="<a> & пожелание",
                )
            ]
            * count,
        )
        assert "\n" not in letter.subject and day in letter.html and day in letter.text
        assert "Име &lt;&amp;&gt;" in letter.html
        assert letter.html.count("&lt;a&gt; &amp; пожелание") == count
        assert letter.text.count("<a> & пожелание") == count
        assert letter.html.count("От Яна &lt;b&gt;") == count
        assert letter.text.count("От Яна <b>") == count
        assert len(letter.html.encode()) < 90000


def test_catchup_uses_one_letter_per_occasion_and_protects_departed_guests(table):
    group, event, members = table
    with engine.begin() as conn:
        conn.execute(
            text("""UPDATE memberships SET status='removed'
            WHERE group_id=:g AND user_id=:guest"""),
            dict(g=group, guest=members[1]),
        )
        conn.execute(
            text("""
            INSERT INTO events(group_id,created_by,title,target_count,status,starts_at,ends_at,voice_id,model_revision,audio_mode,legacy_extra)
            SELECT group_id,created_by,'Друг празник',1,'scheduled',starts_at,ends_at,voice_id,model_revision,audio_mode,true
            FROM events WHERE id=:e
        """),
            dict(e=event),
        )
    with (
        patch.object(recaps, "recap_letter", wraps=recap_letter) as render,
        patch.object(delivery, "deliver") as transport,
    ):
        assert not maintenance.tick()["failed"]
        assert render.call_count == 2 and transport.call_count == 4
        letters = [c.args[1] for c in transport.call_args_list]
        for letter in letters:
            if "Друг празник" in letter.subject:
                assert (
                    "никой не изтегли" in letter.text and "Късмет 1" not in letter.text
                )
            else:
                assert "Късмет 2" in letter.text and "Бивш гост" in letter.text
                assert "Иво" not in letter.html and "avatar-02@" not in letter.html
        assert states(event) == {u: ("sent", 1) for u in (members[0], members[2])}


def test_cleanup_failure_does_not_skip_midnight_letters(table):
    _, event, members = table
    with (
        patch("data.audio.lifecycle.flush_retired", side_effect=OSError),
        patch.object(delivery, "deliver") as transport,
    ):
        with pytest.raises(OSError):
            maintenance.expire_audio()
        assert transport.call_count == 3
        assert states(event) == {u: ("sent", 1) for u in members[:3]}
