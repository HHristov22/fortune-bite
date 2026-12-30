"""Simultaneous HTTP writes via a real loopback Uvicorn server and PostgreSQL."""

import asyncio
import secrets
import socket
import threading
import time
from contextlib import contextmanager
from uuid import uuid4

import httpx
import pytest
import uvicorn
from event_clock import set_historical_event
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from config.settings import local, origin
from data.database import runtime
from data.database.runtime import engine
from domain.security import digest
from main import app


@contextmanager
def server():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        api = uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False))
        thread = threading.Thread(
            target=api.run, kwargs={"sockets": [sock]}, daemon=True
        )
        thread.start()
        try:
            for _ in range(500):
                if api.started:
                    break
                time.sleep(0.01)
            assert api.started
            yield f"http://127.0.0.1:{port}/api/v1"
        finally:
            api.should_exit = True
            thread.join(10)


@contextmanager
def fixture():
    assert local
    groups = [uuid4(), uuid4()]
    ids = [uuid4() for _ in range(101)]
    tokens = [secrets.token_urlsafe(32) for _ in ids]
    csrf = secrets.token_urlsafe(32)
    events = [uuid4(), uuid4()]
    with engine.begin() as c:
        c.execute(
            text("""INSERT INTO users(id,email,username,first_name,middle_name,last_name,avatar_id,gender)
        VALUES(:id,:email,:name,'А','Б','В',1,'male')"""),
            [
                dict(
                    id=u,
                    email=f"{u}@example.test",
                    name="".join(
                        secrets.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(3)
                    )
                    + f"{i:04d}",
                )
                for i, u in enumerate(ids)
            ],
        )
        c.execute(
            text("""INSERT INTO sessions(user_id,token_digest,csrf_digest,expires_at)
        VALUES(:u,:t,:csrf,now()+interval '1 hour')"""),
            [
                dict(u=u, t=digest(t), csrf=digest(csrf))
                for u, t in zip(ids, tokens, strict=True)
            ],
        )
        for g, e in zip(groups, events, strict=True):
            c.execute(
                text("""INSERT INTO groups(id,name,default_voice_id)
            VALUES(:g,'Проверка','lora')"""),
                {"g": g},
            )
            c.execute(
                text(
                    "INSERT INTO memberships(group_id,user_id,role) VALUES(:g,:u,:role)"
                ),
                [
                    dict(g=g, u=u, role="member" if i else "owner")
                    for i, u in enumerate(ids[:-1])
                ],
            )
            p = dict(g=g, u=ids[0], e=e)
            c.execute(
                text("""INSERT INTO events(id,group_id,created_by,title,target_count,status,starts_at,ends_at,voice_id,model_revision,audio_mode)
            VALUES(:e,:g,:u,'Проверка',100,'scheduled',now()-interval '1 minute',now()+interval '1 hour','lora','test','text_only')"""),
                p,
            )
            c.execute(
                text("""INSERT INTO fortunes(event_id,group_id,author_id,display_text,spoken_text,normalized_key)
            SELECT :e,:g,:u,'Текст '||i,'Текст '||i,encode(sha256(convert_to('текст '||i,'UTF8')),'hex') FROM generate_series(1,100) i"""),
                p,
            )
    try:
        yield (
            events,
            [
                {
                    "Origin": origin,
                    "Cookie": f"session={t}; csrf={csrf}",
                    "X-CSRF-Token": csrf,
                }
                for t in tokens
            ],
            ids,
        )
    finally:
        with engine.begin() as c:
            for table, field in [
                ("events", "group_id"),
                ("memberships", "group_id"),
                ("groups", "id"),
            ]:
                c.execute(
                    text(f"DELETE FROM {table} WHERE {field}=ANY(:groups)"),
                    {"groups": groups},
                )
            c.execute(text("DELETE FROM users WHERE id=ANY(:ids)"), {"ids": ids})


async def burst(url, headers):
    async with httpx.AsyncClient(timeout=45, trust_env=False) as client:
        barrier = asyncio.Barrier(100)
        in_flight = peak = 0

        async def send(h):
            nonlocal in_flight, peak
            await barrier.wait()
            in_flight += 1
            peak = max(peak, in_flight)
            start = time.perf_counter()
            r = await client.post(url, headers=h, json={})
            in_flight -= 1
            return r, (time.perf_counter() - start) * 1000

        results = await asyncio.gather(*(send(h) for h in headers))
        assert peak == 100
        return results


@pytest.fixture(params=["local", "function"])
def draw_pool(request, monkeypatch):
    # Exercise both pool limits against the exact same loopback-only database.
    assert local
    if request.param == "local":
        yield
        return
    bounded = runtime.build_engine(bounded=True)
    monkeypatch.setattr(runtime, "engine", bounded)
    try:
        yield
    finally:
        bounded.dispose()


@pytest.mark.usefixtures("draw_pool")
def test_concurrent_draws():
    with (
        fixture() as (events, headers, ids),
        server() as base,
        httpx.Client(trust_env=False) as c,
    ):
        for e, n in zip(events, [1, 100], strict=True):
            url = f"{base}/events/{e}"
            # A signed-in outsider is excluded without any per-event access list.
            assert c.get(url + "/me", headers=headers[-1]).status_code == 404
            assert (
                c.post(url + "/draw", headers=headers[-1], json={}).status_code == 404
            )
            assert (
                c.post(
                    url + "/draw", headers=headers[0], json={"user_id": str(ids[1])}
                ).status_code
                == 422
            )
            results = asyncio.run(
                burst(url + "/draw", [headers[i % n] for i in range(100)])
            )
            codes = [r.status_code for r, _ in results]
            assert codes.count(201) == n and codes.count(200) == 100 - n, codes
            assert len({r.json()["display_text"] for r, _ in results}) == n
            with engine.begin() as conn:
                counts = conn.execute(
                    text(
                        "SELECT count(*),count(distinct user_id),count(distinct fortune_id) FROM draws WHERE event_id=:e"
                    ),
                    {"e": e},
                ).one()
                assert tuple(counts) == (n, n, n)
                set_historical_event(
                    conn,
                    text(
                        "UPDATE events SET ends_at=now()-interval '1 second' WHERE id=:e"
                    ),
                    {"e": e},
                )
            print(
                f"100 requests, DB rows/users/fortunes={counts}, 201={n}, 200={100 - n}, p95={sorted(ms for _, ms in results)[94]:.1f}ms"
            )
            original = results[0][0].json()
            assert original["author_name"] and original["audio_url"] is None
            assert c.get(url + "/me", headers=headers[0]).json()["result"] == original
            assert c.get(url + "/archive", headers=headers[-1]).status_code == 404
            archive = c.get(url + "/archive", headers=headers[1]).json()
            assert len(archive) == 100
            assert all(
                set(item)
                == {
                    "display_text",
                    "author_name",
                    "source",
                    "audio_url",
                    "recipient_name",
                }
                for item in archive
            )
            assert c.post(url + "/draw", headers=headers[0], json={}).json() == original
            if n == 1:
                assert (
                    c.post(url + "/draw", headers=headers[1], json={}).status_code
                    == 409
                )
        assert len(c.get(base + "/history", headers=headers[0]).json()) == 2
        with engine.begin() as conn:
            conn.execute(
                text(
                    "UPDATE events SET closed_at=now()-interval '91 days',purge_after=now()-interval '1 day' WHERE id=:e"
                ),
                {"e": e},
            )
        assert c.get(url + "/me", headers=headers[0]).status_code == 404
        assert len(c.get(base + "/history", headers=headers[0]).json()) == 2
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE memberships SET status='removed' WHERE user_id=:u"),
                {"u": ids[1]},
            )
        assert (
            c.get(f"{base}/events/{events[0]}/me", headers=headers[1]).status_code
            == 404
        )


def test_intentional_repeat_and_private_results():
    with (
        fixture() as (events, headers, _),
        server() as base,
        httpx.Client(trust_env=False) as c,
    ):
        url = f"{base}/events/{events[0]}"
        keys = [{"request_id": str(uuid4())} for _ in range(2)]
        one, two = [
            c.post(url + "/draw", headers=headers[0], json=k).json() for k in keys
        ]
        assert one["draw_id"] != two["draw_id"]
        assert one["display_text"] != two["display_text"]
        assert c.post(url + "/draw", headers=headers[0], json=keys[0]).json() == one
        mine = c.get(url + "/me", headers=headers[0]).json()
        assert mine["results"] == [two, one] and mine["result"] == two
        theirs = c.get(url + "/me", headers=headers[1]).json()
        assert theirs["results"] == [] and theirs["result"] is None
        for state in [mine, theirs]:
            assert (state["total"], state["remaining"], state["can_draw"]) == (
                100,
                98,
                True,
            )
        with engine.begin() as conn:
            conn.execute(
                text(
                    "DELETE FROM fortunes f WHERE event_id=:e AND NOT EXISTS (SELECT FROM draws d WHERE d.event_id=f.event_id AND d.fortune_id=f.id)"
                ),
                {"e": events[0]},
            )
        assert not c.get(url + "/me", headers=headers[0]).json()["can_draw"]
        assert c.post(url + "/draw", headers=headers[0], json={}).status_code == 409
        assert c.post(url + "/draw", headers=headers[0], json=keys[1]).json() == two


def test_private_history_after_removal_and_purge():
    with (
        fixture() as (events, headers, ids),
        server() as base,
        httpx.Client(trust_env=False) as c,
    ):
        e = events[0]
        url = f"{base}/events/{e}"
        key = {"request_id": str(uuid4())}
        result = c.post(url + "/draw", headers=headers[1], json=key).json()
        reference = base + "/history?draw=" + result["draw_id"]
        assert c.get(reference, headers=headers[0]).json() == []
        assert (
            c.get(reference, headers=headers[1]).json()[0]["display_text"]
            == result["display_text"]
        )
        with engine.connect() as conn:
            assert conn.scalar(
                text("""select fortune_id is not null and archived_text is null
                from personal_fortunes where draw_id=:id"""),
                dict(id=result["draw_id"]),
            )
        item = base + "/history/" + result["draw_id"]
        assert c.delete(item, headers=headers[0]).status_code == 404
        assert c.delete(item, headers=headers[1]).status_code == 404
        assert c.post(url + "/draw", headers=headers[1], json=key).json() == result
        assert c.get(url + "/me", headers=headers[1]).json()["remaining"] == 99
        assert c.get(url + "/me", headers=headers[1]).json()["results"] == [result]
        another = c.post(
            url + "/draw", headers=headers[1], json={"request_id": str(uuid4())}
        ).json()
        with engine.begin() as conn:
            conn.execute(
                text("update memberships set status='removed' where user_id=:u"),
                dict(u=ids[1]),
            )
        assert not c.get(base + "/history", headers=headers[1]).json()[0]["accessible"]
        with engine.begin() as conn:
            conn.execute(text("delete from events where id=:e"), dict(e=e))
        saved = c.get(base + "/history", headers=headers[1]).json()
        assert [item["display_text"] for item in saved] == [
            another["display_text"],
            result["display_text"],
        ]
        assert all(not item["audio_url"] for item in saved)


def test_database_assignment_requires_live_membership():
    with fixture() as (events, _, users), engine.connect() as conn:
        event = events[0]
        group = conn.scalar(
            text("select group_id from events where id=:e"), dict(e=event)
        )
        query = text("""insert into draws (event_id,user_id,fortune_id)
            select event_id,:u,id from fortunes where event_id=:e order by id limit 1
            returning group_id""")

        def rejected(user):
            with pytest.raises(IntegrityError) as caught, conn.begin_nested():
                conn.execute(query, dict(e=event, u=user))
            assert caught.value.orig.sqlstate == "23514"

        rejected(users[-1])
        with pytest.raises(IntegrityError) as caught, conn.begin_nested():
            conn.execute(
                text("""insert into draws (event_id,user_id,fortune_id,group_id)
            select event_id,:u,id,:wrong from fortunes where event_id=:e order by id limit 1"""),
                dict(e=event, u=users[3], wrong=uuid4()),
            )
        assert caught.value.orig.sqlstate == "23514"
        conn.execute(
            text("update memberships set status='removed' where user_id=:u"),
            dict(u=users[1]),
        )
        rejected(users[1])
        conn.execute(
            text("update users set disabled_at=now() where id=:u"), dict(u=users[2])
        )
        rejected(users[2])
        conn.execute(
            text("update groups set archived_at=now() where id=:g"), dict(g=group)
        )
        rejected(users[3])
        conn.execute(
            text("update groups set archived_at=null where id=:g"), dict(g=group)
        )
        assert conn.scalar(query, dict(e=event, u=users[3])) == group
        assert (
            conn.scalar(
                text("select count(*) from personal_fortunes where event_id=:e"),
                dict(e=event),
            )
            == 1
        )
