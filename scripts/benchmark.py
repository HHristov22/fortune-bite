"""Run with scripts/qa.sh benchmark against an isolated, fully migrated database."""

import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from math import ceil
from pathlib import Path
from statistics import median
from threading import Barrier
from time import perf_counter, sleep
from uuid import uuid4

from sqlalchemy import event, text
from sqlalchemy.orm import Session

API = Path(__file__).resolve().parents[1] / "apps/api"
USER = {"id": uuid4()}


def benchmark(name):
    """The QA harness owns setup and cleanup. Refuse all other databases."""
    sys.path.insert(0, str(API))
    from config.settings import local
    from data.database import runtime

    if (
        not re.fullmatch(r"fb_qa_[0-9]+", name)
        or not local
        or runtime.engine.url.host != "127.0.0.1"
        or runtime.engine.url.database != name
    ):
        raise RuntimeError("Requires scripts/qa.sh benchmark")
    with runtime.engine.begin() as conn:
        # The marker is created through Compose only in the new QA database.
        conn.exec_driver_sql("DROP TABLE qa_benchmark_probe")
        print(conn.exec_driver_sql("SHOW server_version").scalar_one())
        print(
            "Alembic",
            conn.exec_driver_sql(
                "SELECT version_num FROM alembic_version"
            ).scalar_one(),
        )
        conn.execute(
            text("""INSERT INTO users(id,email,username,first_name,middle_name,last_name,avatar_id,gender)
               VALUES(:id,'bench@example.test','bbb0001','А','Б','В',1,'male')"""),
            USER,
        )
    table_reads(runtime.engine)
    archive(runtime.engine)
    enqueue(runtime.engine)
    mixed(runtime.engine)


def seed(conn, count, pieces, status):
    from data.audio import formats

    group = conn.scalar(
        text(
            "INSERT INTO groups(name,default_voice_id) VALUES('Тест','lora') RETURNING id"
        )
    )
    params = dict(
        g=group,
        u=USER["id"],
        rev=formats.registry.current.MODEL_REVISION,
        n=count,
        size=pieces,
        state=status,
    )
    conn.execute(
        text("INSERT INTO memberships(group_id,user_id,role) VALUES(:g,:u,'owner')"),
        params,
    )
    ids = conn.scalars(
        text("""
        INSERT INTO events(group_id,created_by,title,target_count,voice_id,model_revision,status,
                           starts_at,ends_at,closed_at,audio_mode,legacy_extra)
        SELECT :g,:u,'Тест '||i,:size,'lora',:rev,:state,
          now()-interval '2 days',
          CASE WHEN :state='closed' THEN now()-i*interval '1 minute' ELSE now()+interval '1 day' END,
          CASE WHEN :state='closed' THEN now()-i*interval '1 minute' END,
          CASE WHEN :state='preparing' THEN 'required' ELSE 'text_only' END,i>1
        FROM generate_series(1,:n) i RETURNING id
    """),
        params,
    ).all()
    conn.execute(
        text("""
        INSERT INTO fortunes(event_id,group_id,author_id,display_text,normalized_key)
        SELECT e.id,:g,:u,'Късмет '||n,encode(sha256(convert_to('късмет '||n,'UTF8')),'hex')
        FROM events e CROSS JOIN generate_series(1,:size) n WHERE e.group_id=:g
    """),
        params,
    )
    return group, ids


def table_reads(engine):
    """Time authenticated HTTP reads. Count the SQL, including session lookups."""
    from fastapi.testclient import TestClient

    from data.repositories.auth_sessions import SessionRepository
    from domain.security import digest
    from main import app

    token = uuid4().hex
    with Session(engine) as db, db.begin():
        group, [eid] = seed(db, 1, 20, "open")
        SessionRepository(db).add(USER["id"], digest(token), digest(uuid4().hex))
    paths = {
        "separate": [
            f"/groups/{group}",
            f"/events/{eid}/manage",
            f"/events/{eid}/me",
            f"/groups/{group}/counts?event_id={eid}",
        ],
    }
    if "/api/v1/groups/{g}/overview" in app.openapi()["paths"]:
        paths["overview"] = [f"/groups/{group}/overview"]

    statements = 0

    def count(*_):
        nonlocal statements
        statements += 1

    with TestClient(app) as client:
        client.cookies.set("session", token)
        event.listen(engine, "before_cursor_execute", count)
        try:
            for name, routes in paths.items():
                samples = []
                for _ in range(22):
                    statements = 0
                    start = perf_counter()
                    responses = [client.get("/api/v1" + route) for route in routes]
                    assert all(r.status_code == 200 for r in responses)
                    samples.append((perf_counter() - start) * 1000)
                warm = sorted(samples[1:])
                print(
                    "table",
                    name,
                    "HTTP",
                    len(routes),
                    "SQL",
                    statements,
                    "first_ms",
                    round(samples[0], 2),
                    "warm_median_ms",
                    round(median(warm), 2),
                    "warm_p95_ms",
                    round(warm[ceil(len(warm) * 0.95) - 1], 2),
                    flush=True,
                )
        finally:
            event.remove(engine, "before_cursor_execute", count)


def measured(conn, run):
    queries = []

    def capture(_, cursor, sql, args, *rest):
        queries.append((sql, args))

    event.listen(conn, "before_cursor_execute", capture)
    try:
        start = perf_counter()
        result = run()
        return result, queries, (perf_counter() - start) * 1000
    finally:
        event.remove(conn, "before_cursor_execute", capture)


def legacy_list(conn, group):
    from data.repositories.events import EVENT
    from data.repositories.group_access import OCCASION_ORDER, membership, rows

    # List contract before pagination (3df37f4).
    membership(conn, group, USER["id"])
    return rows(
        conn,
        EVENT
        + f"""
        WHERE e.group_id=:g AND (e.status NOT IN ('closed','scheduled','open')
        OR coalesce(e.purge_after,e.ends_at+interval '2160 hours')>clock_timestamp())
        ORDER BY {OCCASION_ORDER}""",
        g=group,
        u=USER["id"],
    )


def walk(plan):
    yield plan
    for child in plan.get("Plans", []):
        yield from walk(child)


def first_page(group, repo):
    from domain.services import events

    return events.list_events(repo, group, USER["id"], view="past")["items"]


def archive(engine):
    from data.repositories.events import PostgresEventRepository
    from domain.services import events

    for size in (1, 10, 100):
        with engine.begin() as conn:
            group, _ = seed(conn, size, 20, "closed")
            conn.exec_driver_sql(
                "ANALYZE events, fortunes, memberships, draws, audio_assets"
            )
            repo = PostgresEventRepository(conn)
            for name, run in (
                ("legacy", partial(legacy_list, conn, group)),
                (
                    "current",
                    partial(
                        events.list_events, repo, group, USER["id"], view="current"
                    ),
                ),
                ("past", partial(first_page, group, repo)),
            ):
                run()
                samples = [measured(conn, run) for _ in range(9)]
                rows, statements, _ = samples[-1]
                assert (
                    len(rows)
                    == {"current": 0, "legacy": size, "past": min(size, 10)}[name]
                )
                plans = [
                    conn.exec_driver_sql(
                        "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + sql, args
                    ).scalar_one()[0]
                    for sql, args in statements
                ]
                visits = [
                    f"{n['Node Type']} x{n['Actual Loops']}"
                    for p in plans
                    for n in walk(p["Plan"])
                    if n.get("Relation Name") == "fortunes"
                ]
                print(
                    "archive",
                    size,
                    name,
                    "returned",
                    len(rows),
                    "SQL",
                    len(statements),
                    "median_ms",
                    round(median(t for _, _, t in samples), 2),
                    "plan_ms",
                    round(sum(p["Execution Time"] for p in plans), 2),
                    "hits",
                    sum(p["Plan"]["Shared Hit Blocks"] for p in plans),
                    "fortunes",
                    visits,
                    flush=True,
                )


def legacy_enqueue(conn, eid):
    from data.audio import formats
    from data.audio import queue as audio_queue

    # Successful path for new recordings in 3df37f4.
    rows = audio_queue.versions(conn, eid)
    audio_queue.check_capacity(conn, eid, len(rows), replacing=True)
    audio_queue.invalidate(conn, eid)
    for row in rows:
        assert row["model_revision"] == formats.registry.current.MODEL_REVISION
        asset = conn.execute(
            text("""
            INSERT INTO audio_assets(event_id,fortune_id,fingerprint) VALUES(:e,:f,:fp)
            ON CONFLICT(event_id,fortune_id,fingerprint) DO UPDATE
            SET status=CASE WHEN audio_assets.object_key IS NOT NULL THEN 'ready' ELSE 'pending' END
            RETURNING id,status,object_key"""),
            dict(e=eid, f=row["fortune_id"], fp=audio_queue.fingerprint(row)),
        ).one()
        assert asset.status == "pending"
        conn.execute(
            text(
                "UPDATE audio_assets SET status='pending',object_key=null,duration_ms=null WHERE id=:a"
            ),
            dict(a=asset.id),
        )
        conn.execute(
            text("""INSERT INTO jobs(asset_id) VALUES(:a)
          ON CONFLICT(asset_id) DO UPDATE SET status='queued',attempts=0,run_after=now(),
            lease_token=null,lease_until=null,last_error_code=null,updated_at=now()"""),
            dict(a=asset.id),
        )
    return audio_queue.ready(conn, eid)


def enqueue(engine):
    from data.audio import queue as audio_queue

    with engine.begin() as conn:
        _, [eid] = seed(conn, 1, 200, "preparing")
        conn.execute(text("SELECT id FROM events WHERE id=:e FOR UPDATE"), dict(e=eid))
        results = {"legacy": [], "current": []}
        for i in range(10):
            methods = [legacy_enqueue, audio_queue.enqueue]
            if i % 2:
                methods.reverse()
            for method in methods:
                sp = conn.begin_nested()
                ready, statements, elapsed = measured(conn, partial(method, conn, eid))
                assert (
                    not ready
                    and conn.exec_driver_sql("""SELECT count(*) FROM jobs j JOIN audio_assets a
                    ON j.asset_id=a.id WHERE a.status='pending' AND j.status='queued'""").scalar_one()
                    == 200
                )
                if i:
                    results[
                        "current" if method is audio_queue.enqueue else "legacy"
                    ].append((elapsed, len(statements)))
                sp.rollback()
        for name, samples in results.items():
            print(
                "enqueue",
                name,
                "SQL",
                samples[-1][1],
                "median_ms",
                round(median(t for t, _ in samples), 2),
                flush=True,
            )


def mixed(engine):
    from data.repositories.draws import PostgresDrawRepository
    from data.repositories.events import PostgresEventRepository
    from domain.entities.events import Action, Write
    from domain.errors import DomainError, ErrorKind
    from domain.services import events, fortunes
    from domain.services.draws import DrawService

    ops = ["draw"] * 4 + ["add", "close"]
    with engine.begin() as conn:
        _, ids = seed(conn, 30, 20, "open")

    def attempt(eid, barrier, op):
        barrier.wait()
        start = perf_counter()
        try:
            with Session(engine) as db:
                if op == "draw":
                    DrawService(PostgresDrawRepository(db), db).draw(
                        eid, USER["id"], uuid4()
                    )
                elif op == "add":
                    fortunes.add_fortune(
                        PostgresEventRepository(db),
                        eid,
                        USER["id"],
                        Write(display_text="Още един!"),
                    )
                else:
                    events.close_event(
                        PostgresEventRepository(db),
                        eid,
                        USER["id"],
                        Action(expected_version=1),
                    )
                if db.in_transaction():
                    db.commit()
            status = 200
        except DomainError as exc:
            if exc.kind is not ErrorKind.CONFLICT or exc.detail["code"] not in {
                "version_conflict",
                "invalid_state",
                "not_open",
            }:
                raise
            status = 409
        return op, status, (perf_counter() - start) * 1000

    def latency(*_):
        sleep(0.005)

    samples = []
    event.listen(engine, "after_cursor_execute", latency)
    try:
        with ThreadPoolExecutor(max_workers=len(ops)) as pool:
            for eid in ids:
                barrier = Barrier(len(ops))
                samples.extend(pool.map(partial(attempt, eid, barrier), ops))
    finally:
        event.remove(engine, "after_cursor_execute", latency)
    with engine.begin() as conn:
        assert conn.scalar(
            text("SELECT count(*) FROM fortunes WHERE event_id=ANY(:ids)"),
            dict(ids=ids),
        ) == 20 * len(ids) + sum(op == "add" and code == 200 for op, code, _ in samples)
        assert conn.scalar(text("SELECT count(*) FROM draws")) == sum(
            op == "draw" and code == 200 for op, code, _ in samples
        )
        assert conn.scalar(
            text("SELECT count(*) FROM events WHERE id=ANY(:ids) AND status='closed'"),
            dict(ids=ids),
        ) == sum(op == "close" and code == 200 for op, code, _ in samples)
    for op in ["draw", "add", "close", "all"]:
        data = [(t, code) for action, code, t in samples if action == op or op == "all"]
        print(
            "mixed",
            op,
            len(data),
            "409",
            sum(c == 409 for _, c in data),
            "p95_ms",
            round(sorted(data)[ceil(0.95 * len(data)) - 1][0], 2),
        )


if __name__ == "__main__":
    if len(sys.argv) == 1:
        # Preserve the original invocation from apps/api.
        qa = Path(__file__).resolve().with_name("qa.sh")
        os.execv(qa, [str(qa), "benchmark"])
    if len(sys.argv) != 3 or sys.argv[1] != "--qa":
        raise SystemExit("Use scripts/qa.sh benchmark")
    benchmark(sys.argv[2])
