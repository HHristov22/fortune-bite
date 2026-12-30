"""Private queue tests against a temporary PostgreSQL schema and actual FFmpeg."""

import os
import subprocess
from pathlib import Path
from unittest.mock import Mock
from uuid import UUID, uuid4

import httpx
import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy import event as sql_event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from test_groups import household

from bootstrap import configure
from data.audio import formats, glaslab
from data.audio import queue as audio_queue
from data.audio import storage as store
from data.database import runtime as core
from data.jobs import audio as worker
from data.jobs import maintenance as housekeeping
from data.repositories import recordings
from data.repositories.catalog import import_catalog
from domain.catalog import canonical
from domain.policies.recordings import RecordingFailure
from migrations.versions import (
    account_recovery,
    audio_maintenance,
    avatars,
    builtin_recordings,
    fortune_recaps,
    inbox_notifications,
    moderation,
    passwords,
    prepare_simplification,
    references,
    registration,
    simplify_data,
    table_access,
)
from presentation.dependencies import current_user
from presentation.routers import audio, draws, events


def recording(signal):
    return subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "s16le",
            "-ar",
            "24000",
            "-ac",
            "1",
            "-i",
            "pipe:0",
            "-f",
            "mp3",
            "pipe:1",
        ],
        input=signal,
        capture_output=True,
        check=True,
    ).stdout


def test_checked_conversion():
    with pytest.raises(RecordingFailure):
        glaslab.validate_audio(b"ID3invalid")
    data = recording(b"\x00\x40\x00\xc0" * 1200)
    saved, ms = glaslab.validate_audio(data)
    assert saved == data and 100 <= ms < 200


@pytest.mark.parametrize(
    "status,permanent,delay",
    [(422, True, 0), (429, False, 31), (503, False, 0), (200, False, 0)],
)
def test_glaslab_contract(monkeypatch, status, permanent, delay):
    from contextlib import contextmanager

    @contextmanager
    def response(method, url, **kwargs):
        assert (
            method == "POST"
            and url == "https://glaslab-840583036406.europe-west1.run.app/v1/speech"
        )
        assert kwargs["json"] == {
            "text": "Успех!",
            "voice": "niki",
            "format": "mp3",
            "speed": 1,
        }
        yield httpx.Response(
            status, headers={"retry-after": str(delay), "content-type": "text/html"}
        )

    monkeypatch.delenv("GLASLAB_URL", raising=False)
    monkeypatch.setattr(glaslab.httpx, "stream", response)
    with pytest.raises(RecordingFailure) as exc:
        glaslab.synthesize(
            dict(
                model_revision=glaslab.MODEL_REVISION,
                voice_id="niki",
                speed=1,
                spoken_text="Успех!",
            )
        )
    assert (exc.value.permanent, exc.value.delay) == (permanent, delay)
    assert exc.value.shared_backoff == (status == 429)
    assert exc.value.code == ("invalid_audio" if status == 200 else f"glaslab_{status}")


@pytest.mark.parametrize("scheduled", [True, False])
def test_sample_retry_budget(monkeypatch, scheduled):
    attempts = []
    pauses = []

    def fetch(path):
        attempts.append(path)
        raise glaslab.response_failure(503, "10")

    monkeypatch.setattr(glaslab, "fetch_mp3", fetch)
    monkeypatch.setattr(glaslab.time, "sleep", pauses.append)
    with pytest.raises(RecordingFailure, match="glaslab_503"):
        glaslab.sample_audio("lora", scheduled=scheduled)
    assert attempts == ["/v1/voices/lora/sample"] * (1 if scheduled else 4)
    assert pauses == ([] if scheduled else [10, 10, 30])


@pytest.fixture
def queue(monkeypatch, tmp_path):
    assert core.local
    monkeypatch.setenv("AUDIO_DIR", str(tmp_path))
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    schema = "audio_" + uuid4().hex
    with core.engine.begin() as conn:
        conn.exec_driver_sql(f"create schema {schema}")
    engine = create_engine(
        core.engine.url, connect_args={"options": f"-c search_path={schema}"}
    )
    monkeypatch.setattr(core, "engine", engine)
    monkeypatch.setattr(worker, "engine", engine)
    monkeypatch.setattr(housekeeping, "engine", engine)
    try:
        with engine.begin() as conn:
            for migration in (
                "initial.sql",
                "multiple.sql",
                "glaslab.sql",
                "occasion.sql",
                "history.sql",
                "retention.sql",
                "automation.sql",
                "membership.sql",
            ):
                conn.exec_driver_sql(
                    (
                        Path(__file__).parents[1] / "migrations/versions" / migration
                    ).read_text()
                )
            conn.exec_driver_sql("""
                insert into users(email,first_name,middle_name,last_name,username) values
                ('owner@example.test','A','B','C','abc0001'),('member@example.test','D','E','F','def0002');
                insert into groups(name,default_voice_id,default_target_count,default_source_mode)
                values ('Тест','lora',1,'manual');
                insert into memberships(group_id,user_id,role)
                select g.id,u.id,case when u.username='abc0001' then 'owner' else 'member' end
                from groups g cross join users u;
            """)
            event = conn.scalar(
                text("""insert into events(group_id,created_by,title,target_count,source_mode,voice_id,model_revision,status)
                select group_id,user_id,'Празник',1,'manual','lora',:rev,'preparing'
                from memberships where role='owner' returning id"""),
                {"rev": glaslab.MODEL_REVISION},
            )
            conn.exec_driver_sql("""
                insert into fortunes(event_id,group_id,author_id,display_text,spoken_text,normalized_key)
                select id,group_id,created_by,'Радост!','Радост!','радост!' from events;
            """)
            with Operations.context(MigrationContext.configure(conn)):
                for step in (
                    passwords,
                    avatars,
                    account_recovery,
                    table_access,
                    prepare_simplification,
                    simplify_data,
                    registration,
                    inbox_notifications,
                    moderation,
                    references,
                    audio_maintenance,
                    fortune_recaps,
                    builtin_recordings,
                ):
                    step.upgrade()
            assert not audio_queue.enqueue(conn, event)
            users = dict(
                conn.execute(text("select role,user_id from memberships")).all()
            )
        app = FastAPI()
        configure(app)
        app.include_router(audio.router)
        app.include_router(draws.router)
        app.include_router(events.router)

        def identity(request: Request):
            return {"id": users[request.headers["actor"]]}

        app.dependency_overrides[current_user] = identity
        with TestClient(app, headers={"actor": "owner"}) as client:
            yield engine, event, client
    finally:
        engine.dispose()
        with engine.begin() as conn:
            conn.exec_driver_sql(f"drop schema {schema} cascade")
        engine.dispose()


def test_worker_leaves_unknown_revisions_for_a_compatible_worker(queue):
    engine, event, _ = queue
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE events SET model_revision='newer-format' WHERE id=:e"),
            {"e": event},
        )
        assert recordings.claim(conn) is None
        assert conn.execute(text("SELECT status,attempts FROM jobs")).one() == (
            "queued",
            0,
        )
        conn.execute(
            text("UPDATE events SET model_revision=:rev WHERE id=:e"),
            {"e": event, "rev": glaslab.MODEL_REVISION},
        )
        assert recordings.claim(conn)["event_id"] == event


def test_prepare_and_reopen_keep_the_existing_recording_revision(queue, monkeypatch):
    engine, event, client = queue
    current = Mock(
        MODEL_REVISION="another-v2",
        EXTENSION=".ogg",
        MEDIA_TYPE="audio/ogg",
        BACKOFF_KEY="another-backoff",
    )
    monkeypatch.setattr(formats, "registry", formats.RecordingFormats(current, glaslab))
    with engine.begin() as conn:
        version = conn.scalar(
            text("""UPDATE events SET status='collecting',
            ends_at=now()+interval '1 day' RETURNING version""")
        )
        first = audio_queue.versions(conn, event)[0]
    prepared = client.post(
        f"/events/{event}/prepare", json={"expected_version": version}
    )
    assert prepared.status_code == 202, prepared.text
    added = client.post(f"/events/{event}/fortunes", json={"display_text": "Празник!"})
    assert added.status_code == 201, added.text
    with engine.connect() as conn:
        rows = audio_queue.versions(conn, event)
        assert len(rows) == 2 and first["asset_id"] in {row["asset_id"] for row in rows}
        assert all(
            row["model_revision"] == "glaslab-v1" and formats.matches_fingerprint(row)
            for row in rows
        )
    current.fingerprint.assert_not_called()


def test_two_revisions_share_a_queue_and_retain_ready_audio(queue, monkeypatch):
    engine, original, client = queue
    current = Mock(
        MODEL_REVISION="another-v2",
        EXTENSION=".ogg",
        MEDIA_TYPE="audio/ogg",
        BACKOFF_KEY="another-backoff",
    )
    current.fingerprint.return_value = "e" * 64

    def compatible(row):
        # The draw projection must preserve the types and decimal precision
        # that the adapter saw while recording, even through SQL JSON aggregates.
        return (
            row["fingerprint"] == "e" * 64
            and isinstance(row["event_id"], UUID)
            and isinstance(row["fortune_id"], UUID)
            and str(row["speed"]) == str(row["melody"]) == "1.00"
        )

    current.matches_fingerprint.side_effect = compatible
    current.synthesize.return_value = (b"new-format", 100)
    previous = Mock(return_value=(b"earlier-format", 100))
    monkeypatch.setattr(glaslab, "synthesize", previous)
    monkeypatch.setattr(formats, "registry", formats.RecordingFormats(current, glaslab))
    with engine.begin() as conn:
        conn.exec_driver_sql("""
            UPDATE events SET ends_at=now()+interval '1 day';
            INSERT INTO groups(name,default_voice_id) VALUES('Втора','yavor');
            INSERT INTO memberships(group_id,user_id,role)
              SELECT g.id,m.user_id,m.role FROM groups g CROSS JOIN memberships m
              WHERE g.name='Втора';
        """)
        new = conn.scalar(
            text("""
            INSERT INTO events(group_id,created_by,title,target_count,voice_id,model_revision,status,ends_at)
            SELECT g.id,m.user_id,g.name,1,'yavor','unprepared','collecting',now()+interval '1 day'
            FROM groups g JOIN memberships m ON g.id=m.group_id WHERE g.name='Втора' AND m.role='owner'
            RETURNING id
        """)
        )
    added = client.post(f"/events/{new}/fortunes", json={"display_text": "Празник!"})
    assert added.status_code == 201, added.text
    with engine.begin() as conn:
        recordings.pause_provider(conn, glaslab.BACKOFF_KEY, 60)
        conn.exec_driver_sql("UPDATE jobs SET run_after=now()-interval '16 minutes'")
    assert worker.queue_metrics()["overdue_seconds"] >= 960
    assert worker.once() and not worker.once()
    assert worker.queue_metrics()["overdue_seconds"] == 0
    previous.assert_not_called()
    current.synthesize.assert_called_once()
    with engine.begin() as conn:
        conn.exec_driver_sql("DELETE FROM worker_leases WHERE task='glaslab-backoff'")
    assert worker.once() and not worker.once()
    previous.assert_called_once()
    current.synthesize.assert_called_once()
    assert previous.call_args.args[0]["event_id"] == original
    assert current.synthesize.call_args.args[0]["event_id"] == new

    with engine.begin() as conn:
        conn.exec_driver_sql("UPDATE voices SET active=false WHERE id='lora'")
        assert audio_queue.ready(conn, original) and audio_queue.ready(conn, new)
        version = conn.scalar(
            text("SELECT version FROM events WHERE id=:e"), {"e": original}
        )
    published = client.post(
        f"/events/{original}/publish", json={"expected_version": version}
    )
    assert published.status_code == 200, published.text
    for event, expected, mime in (
        (original, b"earlier-format", "audio/mpeg"),
        (new, b"new-format", "audio/ogg"),
    ):
        assert client.get(f"/events/{event}/me").json()["remaining"] == 1
        result = client.post(f"/events/{event}/draw", json={})
        assert result.status_code == 201, result.text
        audio = client.get(result.json()["audio_url"].removeprefix("/api/v1"))
        assert audio.headers["Content-Type"] == mime and audio.content == expected


def test_workers_and_crash(queue):
    engine, event, client = queue
    with Session(engine) as first, first.begin():
        stale = recordings.claim(first)
        with Session(engine) as second, second.begin():
            assert recordings.claim(second) is None
    with engine.begin() as conn:
        conn.exec_driver_sql("update jobs set lease_until=now()-interval '1 second'")
        current = recordings.claim(conn)
        assert current["attempts"] == 1 and current["token"] != stale["token"]
        assert not recordings.finish(conn, stale, "old.mp3", 100)
        recordings.finish(conn, current, error=glaslab.response_failure(429, "40"))
        assert conn.scalar(
            text("select run_after>now()+interval '39 seconds' from jobs")
        )
        conn.exec_driver_sql("update jobs set run_after=now()")
        assert recordings.claim(conn) is None
        conn.exec_driver_sql(
            "update worker_leases set expires_at=now() where task='glaslab-backoff'"
        )
        job = recordings.claim(conn)
        recordings.finish(conn, job, error=glaslab.response_failure(401))
        assert conn.scalar(text("select status from jobs")) == "failed"
    path = f"/events/{event}/fortunes/{job['fortune_id']}/retry"
    response = client.post(path, json={}, headers={"actor": "member"})
    assert response.status_code == 202 and response.json() == {"status": "queued"}
    assert client.post(path, json={}).status_code == 409
    with engine.begin() as conn:
        old = recordings.claim(conn)
        audio_queue.invalidate(conn, event)
        conn.exec_driver_sql("update events set voice_id='yavor'")
        assert not audio_queue.enqueue(conn, event)
        new = recordings.claim(conn)
        assert old["fingerprint"] != new["fingerprint"]
        conn.exec_driver_sql(
            "update fortunes set spoken_text='Усмивки!', content_version=content_version+1"
        )
        assert not recordings.finish(conn, new, "stale.mp3", 100)
        assert not audio_queue.ready(conn, event)
        assert not audio_queue.enqueue(conn, event)
        assert recordings.claim(conn)["fingerprint"] != new["fingerprint"]


@pytest.mark.parametrize(
    "real",
    [
        False,
        pytest.param(
            True,
            marks=pytest.mark.skipif(
                os.getenv("REAL_GLASLAB") != "1",
                reason="Start GlasLab and set REAL_GLASLAB=1",
            ),
        ),
    ],
)
def test_playback_and_recovery(queue, monkeypatch, real):
    engine, event, client = queue
    if not real:
        monkeypatch.setattr(
            glaslab,
            "synthesize",
            lambda row: glaslab.validate_audio(recording(b"\x00\x40\x00\xc0" * 1200)),
        )
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "update events set status='collecting',ends_at=now()+interval '1 day'"
        )
        version = conn.scalar(text("select version from events"))
    prepared = client.post(
        f"/events/{event}/prepare", json={"expected_version": version}
    )
    assert prepared.status_code == 202, prepared.text
    assert worker.once()
    assert not worker.once()
    detail = client.get(f"/events/{event}/preparation").json()
    assert detail["status"] == "ready" and detail["ready"] == 1
    url = detail["items"][0]["preview_url"].removeprefix("/api/v1")
    assert client.get(url, headers={"actor": "member"}).status_code == 404
    expected = client.get(url)
    assert expected.status_code == 200 and expected.content.startswith(
        (b"ID3", b"\xff")
    )
    with engine.begin() as conn:
        assert audio_queue.enqueue(conn, event)
    published = client.post(
        f"/events/{event}/publish",
        json={"expected_version": detail["version"], "mode": "now"},
    )
    assert published.status_code == 200, published.text
    monkeypatch.setenv("GLASLAB_URL", "http://127.0.0.1:1")
    draw = client.post(f"/events/{event}/draw", json={})
    assert draw.status_code == 201
    path = draw.json()["audio_url"].removeprefix("/api/v1")
    assert path == f"/events/{event}/me/audio?draw_id={draw.json()['draw_id']}"
    pcm = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", "pipe:0", "-f", "s16le", "pipe:1"],
        input=expected.content,
        capture_output=True,
        check=True,
    )
    assert any(pcm.stdout)
    assert client.get(path, headers={"actor": "member"}).status_code == 404
    for _ in range(2):
        result = client.get(path)
        assert result.content == expected.content
        assert "no-store" in result.headers["cache-control"]
    sample = client.get(path, headers={"Range": "bytes=1-9"})
    assert sample.status_code == 206 and sample.content == expected.content[1:10]
    assert (
        client.get(path, headers={"Range": "bytes=-5"}).content == expected.content[-5:]
    )
    assert client.get(path, headers={"Range": "bytes=99999999-"}).status_code == 416
    with engine.begin() as conn:
        conn.exec_driver_sql("delete from jobs where status='succeeded'")
        store.delete(conn.scalar(text("select object_key from audio_assets")))
    assert client.get(path).status_code == 503
    with engine.begin() as conn:
        assert conn.scalar(text("select status from jobs")) == "queued"
        assert conn.scalar(text("select count(*) from draws")) == 1


@pytest.mark.skipif(os.getenv("REAL_GLASLAB") != "1", reason="Requires GlasLab API")
def test_six_samples(queue):
    _, _, client = queue
    assert all(v["sample_url"] is None for v in client.get("/voices").json())
    worker.samples()
    voices = client.get("/voices").json()
    assert {v["id"] for v in voices} == {
        "niki",
        "ivo",
        "yavor",
        "lora",
        "vera",
        "siyana",
    }
    recordings = set()
    for voice in voices:
        sample = client.get(voice["sample_url"].removeprefix("/api/v1"))
        assert (
            sample.status_code == 200 and sample.headers["content-type"] == "audio/mpeg"
        )
        recordings.add(sample.content)
    assert len(recordings) == 6


def test_purge_after_automatic_close(queue, monkeypatch):
    engine, event, client = queue
    monkeypatch.setattr(
        glaslab,
        "synthesize",
        lambda row: glaslab.validate_audio(recording(b"\x00\x40\x00\xc0" * 1200)),
    )
    assert worker.once()
    archive = f"/events/{event}/archive"
    member = {"actor": "member"}
    with engine.begin() as conn:
        fortune = conn.scalar(text("select id from fortunes"))
        key = conn.scalar(text("select object_key from audio_assets"))
        conn.exec_driver_sql(
            "update events set status='open',ends_at=now()+interval '1 day'"
        )
    result = client.post(f"/events/{event}/draw", json={}).json()
    path = result["audio_url"].removeprefix("/api/v1")
    preview = f"/events/{event}/fortunes/{fortune}/preview"
    assert client.get(path).status_code == client.get(preview).status_code == 200
    assert client.get(archive, headers=member).status_code == 404
    with engine.begin() as conn:
        # Simulate the passage of time without an UPDATE touching an audio trigger.
        conn.exec_driver_sql("alter table events disable trigger close_audio")
        conn.exec_driver_sql("update events set ends_at=now()-interval '89 days'")
        conn.exec_driver_sql("alter table events enable trigger close_audio")
    assert store.size(key) > 0
    assert client.get(path).status_code == client.get(preview).status_code == 404
    assert client.get(f"{archive}/{fortune}/audio", headers=member).status_code == 404
    assert client.get(archive, headers=member).json()[0]["audio_url"] is None
    assert client.get("/history").json()[0]["audio_url"] is None
    assert client.get(f"/events/{event}/me").json()["result"]["audio_url"] is None

    def unavailable(key):
        raise OSError

    with monkeypatch.context() as patch:
        patch.setattr(store, "delete", unavailable)
        with pytest.raises(OSError):
            worker.purge()
    with engine.begin() as conn:
        assert conn.scalar(text("select status from events")) == "closed"
        assert conn.scalar(text("select count(*) from audio_assets")) == 0
        assert conn.scalar(text("select count(*) from jobs")) == 0
        assert conn.scalar(text("select count(*) from retired_objects")) == 1
        conn.exec_driver_sql("update retired_objects set retry_after=now()")
    worker.purge()
    with pytest.raises(FileNotFoundError):
        store.size(key)
    assert client.get(archive, headers=member).json()[0]["display_text"] == "Радост!"
    with engine.begin() as conn:
        assert conn.scalar(text("select count(*) from retired_objects")) == 0
        conn.exec_driver_sql("update events set purge_after=now()-interval '1 second'")
    assert client.get(archive, headers=member).status_code == 404
    worker.purge()
    worker.purge()
    assert client.get("/history").json()[0]["display_text"] == "Радост!"
    with engine.begin() as conn:
        for table in ("events", "draws", "audio_assets", "jobs", "fortunes"):
            assert conn.scalar(text(f"select count(*) from {table}")) == 0


def test_manual_close_immediately_removes_recordings(queue, monkeypatch):
    engine, event, client = queue
    monkeypatch.setattr(
        glaslab,
        "synthesize",
        lambda row: glaslab.validate_audio(recording(b"\x00\x40\x00\xc0" * 1200)),
    )
    assert worker.once()
    with engine.begin() as conn:
        version = conn.scalar(
            text(
                "update events set status='open', ends_at=now()+interval '1 day' returning version"
            )
        )
        key = conn.scalar(text("select object_key from audio_assets"))
    assert store.size(key) > 0
    r = client.post(
        f"/events/{event}/close",
        json={"expected_version": version},
        headers={"actor": "member"},
    )
    assert r.status_code == 403
    assert store.size(key) > 0
    r = client.post(f"/events/{event}/close", json={"expected_version": version})
    assert r.status_code == 200, r.text
    with pytest.raises(FileNotFoundError):
        store.size(key)
    assert client.get(f"/events/{event}/archive").json()[0]["display_text"] == "Радост!"


@pytest.mark.parametrize("mode", ["text_only", "required"])
def test_preparation_counts_actual_pieces_when_empty(mode):
    with household(events.router, audio.router) as (clients, _):
        host = clients["maria"]
        group = host.post(
            "/groups", json={"name": "Проверка", "audio_mode": mode}
        ).json()
        path = "/events/" + group["event_id"]

        def pieces(count):
            with core.engine.connect() as conn:
                revision = conn.scalar(
                    text("SELECT model_revision FROM events WHERE id=:e"),
                    {"e": group["event_id"]},
                )
            assert revision == (
                formats.registry.current.MODEL_REVISION
                if count and mode == "required"
                else "unprepared"
            )
            preparation = host.get(path + "/preparation").json()
            assert preparation["total"] == len(preparation["items"]) == count
            return preparation["items"]

        pieces(0)
        assert (
            host.post(path + "/fortunes", json={"display_text": "Празник!"}).status_code
            == 201
        )
        piece = pieces(1)[0]
        assert host.delete(
            path + "/fortunes/" + piece["fortune_id"], headers={"If-Match": "1"}
        ).is_success
        pieces(0)


def test_append_after_collect_restores_ready_audio_and_requeues_cancelled_jobs(
    monkeypatch, tmp_path
):
    monkeypatch.setenv("AUDIO_DIR", str(tmp_path))
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    with household(events.router, audio.router) as (clients, _):
        host = clients["maria"]
        group = host.post(
            "/groups", json={"name": "Проверка", "audio_mode": "required"}
        ).json()
        event = group["event_id"]
        path = "/events/" + event

        def append(phrase):
            result = host.post(path + "/fortunes", json={"display_text": phrase})
            assert result.status_code == 201, result.text
            return result.json()["version"]

        append("Радост!")
        version = append("Празник!")
        # Reproduce a legacy partially prepared event on the current schema.
        store.put("ready.mp3", recording(b"\x00\x40\x00\xc0" * 1200))
        with core.engine.begin() as conn:
            conn.execute(
                text("UPDATE events SET status='preparing',starts_at=NULL WHERE id=:e"),
                {"e": event},
            )
            ready, pending = conn.scalars(
                text("SELECT id FROM audio_assets WHERE event_id=:e ORDER BY id"),
                {"e": event},
            )
            conn.execute(
                text(
                    "UPDATE audio_assets SET status='ready',object_key='ready.mp3',duration_ms=100 WHERE id=:a"
                ),
                {"a": ready},
            )
            conn.execute(
                text("UPDATE jobs SET status='succeeded',attempts=1 WHERE asset_id=:a"),
                {"a": ready},
            )
            conn.execute(
                text("""UPDATE jobs SET status='running',attempts=2,lease_token=gen_random_uuid(),
                     lease_until=now()+interval '2 minutes' WHERE asset_id=:a"""),
                {"a": pending},
            )
        back = host.post(
            path + "/collect", json={"expected_version": version, "confirm": True}
        )
        assert back.status_code == 200 and back.json()["status"] == "collecting"
        append("И още един!")
        with core.engine.connect() as conn:
            rows = conn.execute(
                text("""SELECT a.id,a.status,a.object_key,j.status AS job,j.attempts,
                     j.lease_token,j.run_after<=now() AS due,a.obsolete_at
                     FROM audio_assets a LEFT JOIN jobs j ON j.asset_id=a.id WHERE event_id=:e"""),
                {"e": event},
            ).all()
        assert len(rows) == 3 and {ready, pending} <= {r.id for r in rows}
        assert all(r.obsolete_at is None for r in rows)
        for r in rows:
            if r.id == ready:
                assert (r.status, r.object_key, r.job) == (
                    "ready",
                    "ready.mp3",
                    "succeeded",
                )
            else:
                assert (r.status, r.job, r.attempts) == ("pending", "queued", 0)
                assert r.due and r.lease_token is None


def test_live_append_preserves_recordings_and_lease(queue, monkeypatch):
    engine, event, client = queue

    def synth(row):
        return glaslab.validate_audio(
            recording(
                b"\x00\x40\x00\xc0"
                * (1200 if row["spoken_text"] == "Радост!" else 2400)
            )
        )

    monkeypatch.setattr(glaslab, "synthesize", synth)
    assert worker.once()
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "update events set status='open', ends_at=now()+interval '1 day'"
        )
        old = conn.execute(
            text(
                "select a.id,a.object_key,j.id,j.attempts,j.updated_at from audio_assets a join jobs j on j.asset_id=a.id"
            )
        ).one()
    draw_path = f"/events/{event}/draw"
    first = client.post(draw_path, json={}).json()["draw_id"]
    path = f"/events/{event}/me/audio"
    initial = client.get(path)
    assert initial.status_code == 200

    def append(phrase):
        response = client.post(
            f"/events/{event}/fortunes", json={"display_text": phrase}
        )
        assert response.status_code == 201, response.text

    append("Успех!")
    with engine.begin() as conn:
        claimed = recordings.claim(conn)
        assert claimed["spoken_text"] == "Успех!"
    append("Пътуване!")
    with engine.begin() as conn:
        audio_queue.enqueue_new(conn, event)
        assert conn.scalar(text("select count(*) from jobs")) == 3
        assert (
            conn.scalar(text("select lease_token from jobs where status='running'"))
            == claimed["token"]
        )
        assert conn.scalar(text("select count(*) from jobs where status='queued'")) == 1
        assert (
            old
            == conn.execute(
                text(
                    "select a.id,a.object_key,j.id,j.attempts,j.updated_at from audio_assets a join jobs j on j.asset_id=a.id where j.status='succeeded'"
                )
            ).one()
        )
        assert conn.scalar(text("select status from events")) == "open"

    assert client.get(path).content == initial.content
    assert client.get(path, params={"draw_id": first}).content == initial.content
    assert client.get(path, params={"draw_id": uuid4()}).status_code == 404
    assert (
        client.get(
            path, params={"draw_id": first}, headers={"actor": "member"}
        ).status_code
        == 404
    )
    assert (
        client.get(f"/events/{uuid4()}/me/audio", params={"draw_id": first}).status_code
        == 404
    )
    request = {"request_id": str(uuid4())}
    assert client.post(draw_path, json=request).status_code == 409
    data, ms = synth(claimed)
    store.put("second.mp3", data)
    with engine.begin() as conn:
        assert recordings.finish(conn, claimed, "second.mp3", ms)
    result = client.post(draw_path, json=request)
    assert result.status_code == 201
    second = result.json()["draw_id"]
    assert client.post(draw_path, json=request).json() == result.json()
    assert [r["draw_id"] for r in client.get("/history").json()] == [second, first]
    assert data != initial.content
    assert client.get(path).content == data
    assert client.get(path, params={"draw_id": second}).content == data
    assert client.get(path, params={"draw_id": first}).content == initial.content
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "update memberships set status='removed', role='member' where role='owner'"
        )
    assert client.get(path, params={"draw_id": first}).status_code == 404


def test_scheduled_append_does_not_open_event(queue, monkeypatch):
    engine, event, client = queue
    monkeypatch.setattr(
        glaslab,
        "synthesize",
        lambda row: glaslab.validate_audio(recording(b"\x00\x40\x00\xc0" * 1200)),
    )
    assert worker.once()
    with engine.begin() as conn:
        conn.exec_driver_sql(
            """update events set status='scheduled',starts_at=now()+interval '1 hour',ends_at=now()+interval '2 hours'"""
        )
    response = client.post(
        f"/events/{event}/fortunes", json={"display_text": "Здраве!"}
    )
    assert response.status_code == 201
    assert worker.once()
    assert not worker.once()
    detail = client.get(f"/events/{event}/preparation").json()
    assert detail["status"] == "scheduled" and detail["ready"] == 2
    assert client.post(f"/events/{event}/draw", json={}).status_code == 409


def test_catalog_is_atomic_and_retains_historical_voices(queue, monkeypatch):
    engine, _, _ = queue
    rows = [dict(id="new_voice", name="Искра", language="bg")]
    monkeypatch.setattr(
        glaslab.httpx,
        "get",
        lambda *a, **k: httpx.Response(
            200, json=rows, request=httpx.Request("GET", "https://example.test")
        ),
    )
    assert worker.sync_voices() == 1
    rows[0]["id"] = "../broken"
    with pytest.raises(RecordingFailure):
        worker.sync_voices()
    with engine.connect() as conn:
        assert conn.scalars(text("select label from voices where active")).all() == [
            "Искра"
        ]
        assert conn.scalar(text("select active from voices where id='lora'")) is False
        assert conn.scalar(text("select spoken_text from fortunes")) is None


def test_retention_reactivation_retry_and_leases(queue, monkeypatch):
    from data.jobs import maintenance

    engine, event, _ = queue
    monkeypatch.setattr(maintenance, "engine", engine)
    with maintenance.lease("audio") as first, maintenance.lease("audio") as second:
        assert first and not second
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "update audio_assets set status='obsolete',object_key='old.mp3',duration_ms=300"
        )
        conn.exec_driver_sql(
            "update audio_assets set obsolete_at=now()-interval '73 hours'"
        )
        store.put("old.mp3", b"old")
        assert audio_queue.enqueue(conn, event)
    maintenance.prune()
    assert store.size("old.mp3") == 3
    with engine.begin() as conn:
        audio_queue.invalidate(conn, event)
        assert not conn.scalar(
            text("select obsolete_at<now()-interval '72 hours' from audio_assets")
        )
        conn.exec_driver_sql(
            "update audio_assets set obsolete_at=now()-interval '73 hours'"
        )
    with monkeypatch.context() as patch:

        def offline(key):
            raise OSError

        patch.setattr(store, "delete", offline)
        with pytest.raises(OSError):
            maintenance.prune()
    assert maintenance.report()["retired_objects"] == 1
    with engine.begin() as conn:
        conn.exec_driver_sql("update retired_objects set retry_after=now()")
        assert not audio_queue.enqueue(conn, event)
    maintenance.prune()
    maintenance.prune()
    assert maintenance.report()["retired_objects"] == 0
    assert not (store.directory() / "old.mp3").exists()
    with engine.connect() as conn:
        assert conn.scalar(text("select status from audio_assets")) == "pending"


def test_cron_is_private(monkeypatch):
    import main

    token = uuid4().hex
    monkeypatch.setenv("CRON_SECRET", token)
    monkeypatch.setattr(housekeeping, "queue_metrics", lambda: {})
    app = main.create_app()
    app.state.daily = lambda: {"failed": []}
    monkeypatch.setattr(worker, "expire_recordings", lambda: 1)
    with TestClient(app) as client:
        for suffix in ["", "/audio-summer", "/audio-winter"]:
            path = "/api/v1/maintenance" + suffix
            for header in ["", "Bearer bogus", "Basic " + token]:
                assert (
                    client.get(path, headers={"authorization": header}).status_code
                    == 403
                )
            assert (
                client.get(
                    path, headers={"authorization": "Bearer " + token}
                ).status_code
                == 200
            )


def test_partial_storage_failure_retries_only_unconfirmed_keys(queue, monkeypatch):
    from data.audio.lifecycle import flush_retired

    engine, _, _ = queue
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "insert into retired_objects(object_key) values ('ok.mp3'),('retry.mp3')"
        )
    monkeypatch.setattr(store, "local", lambda: False)
    monkeypatch.setattr(store, "delete_many", lambda keys: ["ok.mp3"])
    with pytest.raises(RuntimeError, match="confirmed"):
        flush_retired(strict=True)
    with engine.connect() as conn:
        assert conn.scalars(text("select object_key from retired_objects")).all() == [
            "retry.mp3"
        ]
    monkeypatch.setattr(store, "delete_many", lambda keys: keys)
    assert flush_retired(strict=True) == 0
    with engine.begin() as conn:
        conn.exec_driver_sql("update retired_objects set retry_after=now()")
    assert flush_retired(strict=True) == 1


def test_archived_work_is_paused_before_claim_and_finish(queue):
    engine, _, _ = queue
    with engine.begin() as conn:
        conn.exec_driver_sql("update groups set archived_at=now()")
        assert recordings.claim(conn) is None
        conn.exec_driver_sql("update groups set archived_at=null")
        job = recordings.claim(conn)
        conn.exec_driver_sql("update groups set archived_at=now()")
        assert not recordings.finish(conn, job, "stale.mp3", 100)
        assert not conn.scalar(text("select object_key from audio_assets"))
        conn.exec_driver_sql("update groups set archived_at=null")
        conn.exec_driver_sql("update jobs set lease_until=now()-interval '1 second'")
        assert recordings.claim(conn)["token"] != job["token"]


def test_scheduled_audio_is_private(monkeypatch):
    import main

    token = uuid4().hex
    monkeypatch.setenv("AUDIO_TICK_SECRET", token)
    monkeypatch.setenv("CRON_SECRET", "other-secret")
    monkeypatch.setattr(housekeeping, "audio_tick", lambda: {"failed": []})
    path = "/api/v1/maintenance/audio-tick"
    with TestClient(main.app) as client:
        for header in ["", "Bearer other-secret", "Basic " + token]:
            assert (
                client.get(path, headers={"authorization": header}).status_code == 403
            )
        headers = {"authorization": "Bearer " + token}
        assert client.get(path, headers=headers).status_code == 200
        monkeypatch.setattr(
            housekeeping, "audio_tick", lambda: {"failed": ["synthesis_overdue"]}
        )
        assert client.get(path, headers=headers).status_code == 503


def test_scheduled_retry_without_an_open_browser(queue, monkeypatch):
    engine, _, _ = queue
    calls = []

    def synth(row):
        calls.append(row["asset_id"])
        if len(calls) == 1:
            raise glaslab.response_failure(429, "40")
        return b"mp3", 60

    monkeypatch.setattr(glaslab, "synthesize", synth)
    with housekeeping.lease("audio-tick"):
        assert housekeeping.audio_tick()["busy"]
    first = housekeeping.audio_tick()
    assert first["processed"] == 1 and not first["failed"]
    assert first["remaining"]["backoff_seconds"] > 0
    assert housekeeping.audio_tick()["processed"] == 0
    assert len(calls) == 1
    with engine.begin() as conn:
        conn.exec_driver_sql("UPDATE jobs SET run_after=now()")
        conn.exec_driver_sql(
            "UPDATE worker_leases SET expires_at=now() WHERE task='glaslab-backoff'"
        )
    second = housekeeping.audio_tick()
    assert second["processed"] == 1 and not second["remaining"]["queued"]
    assert not second["failed"] and len(calls) == 2 and calls[0] == calls[1]
    with engine.connect() as conn:
        assert conn.scalar(text("select status from events")) == "ready"
        assert (
            conn.scalar(
                text("select summary from maintenance_runs where task='audio-tick'")
            )
            == second
        )


def test_idle_tick_skips_empty_queue_and_storage_leases(queue, monkeypatch):
    engine, _, _ = queue
    with engine.begin() as conn:
        conn.exec_driver_sql("UPDATE jobs SET run_after=now()+interval '1 hour'")
    drain, scan = Mock(), Mock()
    monkeypatch.setattr(housekeeping, "drain", drain)
    monkeypatch.setattr(housekeeping, "scan", scan)
    tick = housekeeping.audio_tick()
    assert tick["remaining"]["due"] == 0 and not tick["failed"]
    drain.assert_not_called()
    scan.assert_not_called()


def test_multiple_deletion_pages_skip_failed_objects(queue, monkeypatch):
    engine, _, _ = queue
    with engine.begin() as conn:
        conn.exec_driver_sql("""
            INSERT INTO retired_objects(object_key,queued_at)
            SELECT lpad(i::text,3,'0')||'.mp3',now()-interval '25 hours'
            FROM generate_series(1,600) i
        """)
    attempts = []

    def partial(keys):
        attempts.append(len(keys))
        return [k for k in keys if k > "500.mp3"]

    monkeypatch.setattr(store, "local", lambda: False)
    monkeypatch.setattr(store, "delete_many", partial)
    assert worker.flush_retired(seconds=0) == 0
    assert worker.flush_retired() == 100
    assert attempts == [500, 100]
    remaining = housekeeping.queue_metrics()
    assert remaining["deletion_retries"] == remaining["retired_objects"] == 500
    assert remaining["oldest_deletion_seconds"] > 86400
    with housekeeping.lease("audio"):
        assert "deletion_overdue" in housekeeping.audio_tick()["failed"]
    assert attempts == [500, 100]
    with engine.begin() as conn:
        conn.exec_driver_sql("update retired_objects set retry_after=now()")
    monkeypatch.setattr(store, "delete_many", lambda keys: keys)
    assert worker.flush_retired(strict=True) == 500
    assert housekeeping.queue_metrics()["retired_objects"] == 0


def test_checkpointed_cleanup_keeps_referenced_and_recent_objects(queue):
    engine, _, _ = queue
    for name in ["upload-a", "upload-b", "upload-c", "upload-d", "upload-e"]:
        store.put(name, b"data")
        if name != "upload-e":
            os.utime(store.directory() / name, (0, 0))
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "update audio_assets set object_key='upload-b',duration_ms=80,status='ready'"
        )
    worker.cleanup(batch=2, max_pages=1)
    assert housekeeping.queue_metrics()["scan_pending"]
    assert not (store.directory() / "upload-a").exists()
    assert store.size("upload-b") == store.size("upload-c") == 4
    worker.cleanup(resume_only=True, batch=2)
    assert not housekeeping.queue_metrics()["scan_pending"]
    assert sorted(k for k, _ in store.objects()) == ["upload-b", "upload-e"]


def test_bulk_enqueue_200_portions_has_bounded_queries(queue):
    engine, event, _ = queue
    statements = []

    def count(*args):
        statements.append(1)

    with engine.begin() as conn:
        conn.exec_driver_sql("""
            UPDATE events SET target_count=200;
            INSERT INTO fortunes(event_id,group_id,author_id,display_text,normalized_key)
            SELECT e.id,e.group_id,e.created_by,'Късмет '||n,encode(sha256(convert_to(n::text,'UTF8')),'hex')
            FROM events e CROSS JOIN generate_series(2,200) n
        """)
        sql_event.listen(conn, "before_cursor_execute", count)
        try:
            assert not audio_queue.enqueue(conn, event)
        finally:
            sql_event.remove(conn, "before_cursor_execute", count)
        assert len(statements) <= 9
        assert (
            conn.scalar(text("select count(*) from jobs where status='queued'")) == 200
        )
        assert (
            conn.scalar(
                text("select count(*) from audio_assets where status='pending'")
            )
            == 200
        )


@pytest.mark.parametrize(
    "original,expected",
    [
        ("Очакват те 12 повода!", "Очакват те дванадесет повода!"),
        ("1 година, 2 дни и 3 пътувания", "една година, два дни и три пътувания"),
        ("[Късмет]  100%\nрадост!", "(Късмет) сто процента радост!"),
        ("［Здраве!］", "(Здраве!)"),
        ("25% и 1 %", "двадесет и пет процента и един процент"),
        ("22 усмивки!", "двадесет и две усмивки!"),
        ("На 24.12.2026 в 12:30", "На 24.12.2026 в 12:30"),
        ("A12, 007, 2,50 и 3-ти", "A12, 007, 2,50 и 3-ти"),
        ("2 нови посоки", "2 нови посоки"),
    ],
)
def test_automatic_reading(original, expected):
    from domain.speech_text import prepare_speech

    assert prepare_speech(original) == expected


def test_automatic_reading_in_background_preserves_display_and_old_assets(
    queue, monkeypatch
):
    from audio_identity import fingerprint as original_fingerprint

    engine, event, _ = queue
    original = "Очакват те 12 повода за празник!"
    prepared = "Очакват те дванадесет повода за празник!"
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE fortunes SET display_text=:text, spoken_text=NULL, content_version=content_version+1"
            ),
            {"text": original},
        )
        assert not audio_queue.enqueue(conn, event)
        current = audio_queue.versions(conn, event)[0]
        old_key = original_fingerprint(current)
        assert current["fingerprint"] != old_key
        assert current["fingerprint"] == original_fingerprint(
            {**current, "spoken_text": prepared}
        )

    sent = []

    def capture(path, payload):
        assert path == "/v1/speech"
        sent.append(payload["text"])
        return b"mp3", 100

    monkeypatch.setattr(glaslab, "fetch_mp3", capture)
    assert worker.once()
    assert sent == [prepared]
    with engine.begin() as conn:
        assert audio_queue.ready(conn, event)
        assert conn.execute(
            text("SELECT display_text,spoken_text FROM fortunes")
        ).one() == (original, None)
        conn.execute(
            text("UPDATE audio_assets SET fingerprint=:fp WHERE status='ready'"),
            {"fp": old_key},
        )
        assert audio_queue.ready(conn, event)
        audio_queue.reset(conn, current["asset_id"])
    assert worker.once()
    assert sent == [prepared, original]


def test_prewarm_selected_readers(queue, monkeypatch):
    engine, _, _ = queue
    with engine.begin() as conn:
        assert import_catalog(conn) == 10
    calls = []

    def cached(row):
        calls.append((row["builtin_id"], row["voice_id"]))
        return worker.catalog_key(row), 5000, False

    monkeypatch.setattr(worker, "catalog_recording", cached)
    assert worker.prewarm(10, ["lora", "yavor"]) == dict(generated=0, reused=20)
    assert worker.prewarm(10) == dict(generated=0, reused=20)
    assert len(set(calls)) == 20
    assert {voice for _, voice in calls} == {"lora", "yavor"}
    with pytest.raises(ValueError):
        worker.prewarm(21)


@pytest.mark.skipif(
    os.getenv("REAL_CATALOG_AUDIO") != "1", reason="Opt in to two real GlasLab calls"
)
def test_real_catalog_audio(monkeypatch, tmp_path):
    assert core.local and core.engine.url.database.startswith("fb_qa_")
    monkeypatch.setenv("AUDIO_DIR", os.getenv("QA_CATALOG_DIR", str(tmp_path)))
    monkeypatch.delenv("GLASLAB_URL", raising=False)
    assert store.local()
    with core.engine.connect() as conn:
        assert (
            conn.scalar(text("select count(*) from builtin_fortunes where active"))
            == 10
        )
        assert set(conn.scalars(text("select id from voices where active"))) == {
            "ivo",
            "lora",
            "niki",
            "siyana",
            "vera",
            "yavor",
        }
    first = worker.prewarm(1)
    assert first["generated"] + first["reused"] == 2
    monkeypatch.setattr(
        glaslab, "synthesize", lambda _: pytest.fail("unexpected synthesis")
    )
    assert worker.prewarm(1) == dict(generated=0, reused=2)


def test_catalog_cache_is_shared_but_permissions_are_not(queue, monkeypatch):
    engine, event, client = queue
    mp3 = glaslab.validate_audio(recording(b"\x00\x40\x00\xc0" * 1200))
    calls = []

    def synth(row):
        calls.append(row)
        return mp3

    monkeypatch.setattr(glaslab, "synthesize", synth)
    with engine.begin() as conn:
        conn.exec_driver_sql("""
            DELETE FROM fortunes;
            INSERT INTO builtin_fortunes(display_text,spoken_text,normalized_key)
                VALUES ('Радост!', 'Радост!',repeat('a',64));
            INSERT INTO groups(name,default_voice_id) VALUES('Втора','lora');
            INSERT INTO memberships(group_id,user_id,role)
              SELECT g.id,m.user_id,m.role FROM groups g CROSS JOIN memberships m
              WHERE g.name='Втора';
            INSERT INTO events(group_id,created_by,title,target_count,voice_id,model_revision,status,ends_at)
              SELECT g.id,m.user_id,g.name,1,'lora','glaslab-v1','open',now()+interval '1 day'
              FROM groups g JOIN memberships m ON g.id=m.group_id WHERE g.name='Втора' AND m.role='owner';
            INSERT INTO fortunes(event_id,group_id,builtin_id,display_text,spoken_text,normalized_key)
              SELECT e.id,e.group_id,b.id,b.display_text,b.spoken_text,b.normalized_key
              FROM events e CROSS JOIN builtin_fortunes b;
        """)
        other = conn.scalar(text("select id from events where status='open'"))
        a, b = [
            conn.scalar(text("select id from fortunes where event_id=:e"), dict(e=e))
            for e in (event, other)
        ]
        assert not audio_queue.enqueue(conn, event)
    assert worker.once()
    with engine.begin() as conn:
        audio_queue.enqueue_new(conn, other, b)
        assert audio_queue.ready(conn, other)
    assert not worker.once()
    assert len(calls) == 1
    key = worker.catalog_key(calls[0])
    assert [name for name, _ in store.objects()] == [key]
    with engine.connect() as conn:
        refs = conn.scalars(
            text("select object_key from audio_assets where status='ready'")
        ).all()
        assert len(set(refs)) == 2
        assert {store.media_key(ref) for ref in refs} == {key}
        assert audio_queue.ready(conn, event) and audio_queue.ready(conn, other)
    guest = {"actor": "member"}
    preview = f"/events/{event}/fortunes/{a}/preview"
    assert client.get(preview).content == mp3[0]
    assert client.get(preview, headers=guest).status_code == 404
    assert client.get(f"/events/{event}/fortunes/{b}/preview").status_code == 404
    personal = f"/events/{other}/me/audio"
    assert client.get(personal, headers=guest).status_code == 404
    result = client.post(f"/events/{other}/draw", json={}, headers=guest)
    assert result.status_code == 201, result.text
    assert client.get(personal, headers=guest).content == mp3[0]
    with engine.begin() as conn:
        conn.execute(
            text("update events set status='closed',closed_at=now() where id=:e"),
            dict(e=event),
        )
    worker.flush_retired(strict=True)
    assert client.get(preview).status_code == 404
    assert (
        client.get(personal, headers={**guest, "Range": "bytes=0-7"}).content
        == mp3[0][:8]
    )
    store.delete(key)
    assert client.get(personal, headers=guest).status_code != 200
    with engine.connect() as conn:
        assert (
            conn.scalar(
                text("select status from builtin_recordings where voice_id='lora'")
            )
            == "pending"
        )
    assert worker.once() and len(calls) == 2
    with engine.connect() as conn:
        assert (
            conn.scalar(
                text("select object_key from builtin_recordings where voice_id='lora'")
            )
            == key
        )
    assert client.get(personal, headers=guest).content == mp3[0]
    with engine.begin() as conn:
        conn.execute(
            text("update events set status='closed',closed_at=now() where id=:e"),
            dict(e=other),
        )
    worker.flush_retired(strict=True)
    assert client.get(personal, headers=guest).status_code == 404
    assert store.size(key) == len(mp3[0])
    with engine.connect() as conn:
        assert conn.scalar(text("select count(*) from retired_objects")) == 0


def test_catalog_version_and_busy_lease(queue, monkeypatch):
    engine, _, _ = queue
    row = dict(
        builtin_id=uuid4(),
        spoken_text="Радост!",
        voice_id="lora",
        model_revision=glaslab.MODEL_REVISION,
        speed=1,
        melody=1,
    )
    key = worker.catalog_key(row)
    for field, value in (
        ("builtin_id", uuid4()),
        ("spoken_text", "Успех!"),
        ("voice_id", "ivo"),
        ("speed", 1.01),
    ):
        assert worker.catalog_key({**row, field: value}) != key
    with pytest.raises(RecordingFailure, match="model_mismatch"):
        worker.catalog_key({**row, "model_revision": "future"})
    with engine.begin() as conn:
        conn.execute(
            text(
                "insert into worker_leases values(:t,gen_random_uuid(),now()+interval '1 minute')"
            ),
            dict(t=key),
        )
    monkeypatch.setattr(
        glaslab, "synthesize", lambda _: pytest.fail("duplicate synthesis")
    )
    with pytest.raises(RecordingFailure, match="catalog_busy"):
        worker.catalog_recording(row)


@pytest.mark.skipif(
    not os.getenv("QA_CATALOG_DIR"), reason="Requires the recordings for Lora and Yavor"
)
def test_full_catalog_playback_without_synthesis(monkeypatch, tmp_path):
    """Use a private copy of the complete catalog. No network or demo writes."""
    from shutil import copyfile

    assert core.local and core.engine.url.database.startswith("fb_qa_")
    for path in Path(os.environ["QA_CATALOG_DIR"]).glob("catalog-*.mp3"):
        copyfile(path, tmp_path / path.name)
    monkeypatch.setenv("AUDIO_DIR", str(tmp_path))
    monkeypatch.setattr(
        glaslab, "synthesize", lambda _: pytest.fail("Unexpected synthesis")
    )
    readers = ["lora", "yavor"]
    assert worker.prewarm(10, readers) == dict(generated=0, reused=20)
    with core.engine.connect() as conn:
        readings = dict(
            conn.execute(
                text(
                    "SELECT id::text, coalesce(spoken_text,display_text) FROM builtin_fortunes WHERE active"
                )
            ).all()
        )
    received = set()
    with household(events.router, draws.router, audio.router) as (clients, _):
        host = clients["maria"]
        for voice in readers:
            group = host.post(
                "/groups",
                json={
                    "name": "Проверка " + voice,
                    "default_voice_id": voice,
                    "audio_mode": "required",
                },
            )
            assert group.status_code == 201
            base = "/events/" + group.json()["event_id"]
            choices = host.get(base + "/catalog").json()
            ids = [item["id"] for item in choices]
            expected = {
                item["display_text"]: tmp_path
                / worker.catalog_key(
                    dict(
                        builtin_id=item["id"],
                        spoken_text=readings[item["id"]],
                        voice_id=voice,
                        model_revision=glaslab.MODEL_REVISION,
                        speed=1,
                        melody=1,
                    )
                )
                for item in choices
            }
            assert len(expected) == 10
            selected = host.post(
                base + "/fill-builtin", json={"builtin_ids": ids, "expected_version": 1}
            )
            assert selected.status_code == 200 and selected.json()["status"] == "open"
            assert not worker.once()
            assert host.get(base + "/me").json()["remaining"] == 10
            for _ in range(len(ids)):
                result = host.post(base + "/draw", json={"request_id": str(uuid4())})
                assert result.status_code == 201
                response = host.get(result.json()["audio_url"].removeprefix("/api/v1"))
                assert response.status_code == 200
                glaslab.validate_audio(response.content)
                assert (
                    response.content
                    == expected.pop(result.json()["display_text"]).read_bytes()
                )
                received.add(response.content)
            assert not expected
    assert len(received) == 20


@pytest.mark.parametrize("cached", [True, False])
def test_paused_provider_reuses_catalog_and_preserves_attempts(
    queue, monkeypatch, cached
):
    engine, event, _ = queue
    mp3 = glaslab.validate_audio(recording(b"\x00\x40\x00\xc0" * 1200))
    with engine.begin() as conn:
        conn.exec_driver_sql("""
            DELETE FROM fortunes;
            INSERT INTO builtin_fortunes(display_text,spoken_text,normalized_key)
              VALUES ('Радост!', 'Радост!',repeat('a',64));
            INSERT INTO fortunes(event_id,group_id,builtin_id,display_text,spoken_text,normalized_key)
              SELECT e.id,e.group_id,b.id,b.display_text,b.spoken_text,b.normalized_key
              FROM events e CROSS JOIN builtin_fortunes b;
        """)
        builtin_id = conn.scalar(text("select id from builtin_fortunes"))
        assert not audio_queue.enqueue(conn, event)
        recordings.pause_provider(conn, glaslab.BACKOFF_KEY, 60)
    key = worker.catalog_key(
        dict(
            builtin_id=builtin_id,
            spoken_text="Радост!",
            voice_id="lora",
            model_revision=glaslab.MODEL_REVISION,
            speed=1,
            melody=1,
        )
    )
    if cached:
        store.put(key, mp3[0])
    synth = Mock(return_value=mp3)
    monkeypatch.setattr(glaslab, "synthesize", synth)
    assert worker.once() and not worker.once()
    synth.assert_not_called()
    with engine.begin() as conn:
        assert audio_queue.ready(conn, event) is cached
        if not cached:
            assert conn.execute(
                text("SELECT status,attempts,run_after>now() FROM jobs")
            ).one() == ("queued", 0, True)
            conn.exec_driver_sql(
                "DELETE FROM worker_leases WHERE task='glaslab-backoff'; UPDATE jobs SET run_after=now()"
            )
    if not cached:
        assert worker.once()
        synth.assert_called_once()


def test_pause_restores_exact_budget_on_reclaimed_last_lease(queue):
    engine, _, _ = queue
    with engine.begin() as conn:
        assert recordings.claim(conn)
        conn.exec_driver_sql(
            "UPDATE jobs SET attempts=max_attempts,lease_until=now()-interval '1 second'"
        )
        job = recordings.claim(conn)
        assert job["attempts"] == job["max_attempts"]
        recordings.finish(
            conn, job, error=RecordingFailure("provider_paused", delay=40)
        )
        assert conn.execute(
            text("SELECT status,attempts=max_attempts,run_after>now() FROM jobs")
        ).one() == ("queued", True, True)


@pytest.mark.parametrize("scheduled", [True, False])
def test_first_sample_429_pauses_voice_and_private_requests(
    queue, monkeypatch, scheduled
):
    engine, _, _ = queue
    fetch = Mock(side_effect=glaslab.response_failure(429, "40"))
    voices = Mock()
    monkeypatch.setattr(glaslab, "fetch_mp3", fetch)
    monkeypatch.setattr(glaslab, "fetch_voices", voices)
    monkeypatch.setattr(
        glaslab.time, "sleep", lambda _: pytest.fail("unexpected local retry")
    )
    with pytest.raises(RecordingFailure, match="glaslab_429"):
        worker.samples(scheduled=scheduled)
    with pytest.raises(RecordingFailure, match="provider_paused"):
        worker.samples(scheduled=scheduled)
    with pytest.raises(RecordingFailure, match="provider_paused"):
        worker.sync_voices()
    fetch.assert_called_once()
    voices.assert_not_called()
    with engine.begin() as conn:
        assert recordings.claim(conn) is None
        assert conn.scalar(text("select attempts from jobs")) == 0


@pytest.mark.parametrize("lost", ["occasion", "lease"])
def test_quota_survives_cancellation_during_synthesis(queue, monkeypatch, lost):
    engine, _, _ = queue

    def synthesize(row):
        with engine.begin() as conn:
            if lost == "occasion":
                conn.exec_driver_sql(
                    "UPDATE events SET status='closed',closed_at=now()"
                )
            else:
                conn.exec_driver_sql(
                    "UPDATE jobs SET lease_until=now()-interval '1 second'"
                )
        raise glaslab.response_failure(429, "60")

    monkeypatch.setattr(glaslab, "synthesize", synthesize)
    assert worker.once()
    with engine.begin() as conn:
        assert recordings.provider_delay(conn, glaslab.BACKOFF_KEY) > 0
        assert conn.scalar(text("SELECT status FROM jobs")) == (
            None if lost == "occasion" else "running"
        )
        assert recordings.claim(conn) is None


def test_database_catalog_refresh_and_concurrent_edit(queue, monkeypatch):
    engine, _, _ = queue
    calls = []
    data = glaslab.validate_audio(recording(b"\x00\x40\x00\xc0" * 1200))
    monkeypatch.setattr(worker.time, "sleep", lambda _: None)
    with engine.begin() as conn:
        b = conn.scalar(
            text("""INSERT INTO builtin_fortunes(display_text,spoken_text)
            VALUES ('Късмет   за БДЖ!', 'Късмет за бе де же!') RETURNING id""")
        )
        assert import_catalog(conn) == 1
        folded = conn.scalar(
            text(
                "INSERT INTO builtin_fortunes(display_text) VALUES (:text) RETURNING normalized_key"
            ),
            {"text": "  УСПЕХ   Weiß ѝ! "},
        )
        assert folded == canonical("успех WEISS ѝ!")
        conn.execute(
            text("DELETE FROM builtin_fortunes WHERE normalized_key=:key"),
            {"key": folded},
        )
        assert conn.scalar(
            text("SELECT normalized_key FROM builtin_fortunes")
        ) == canonical("КЪСМЕТ за бдж!")
        with pytest.raises(IntegrityError), conn.begin_nested():
            conn.execute(
                text(
                    "INSERT INTO builtin_fortunes(display_text) VALUES ('  КЪСМЕТ за БДЖ! ')"
                )
            )
        assert conn.execute(
            text("SELECT voice_id,status FROM builtin_recordings ORDER BY voice_id")
        ).all() == [("lora", "pending"), ("yavor", "pending")]

    def render(row):
        calls.append((row["voice_id"], row["spoken_text"]))
        if len(calls) == 1:
            # The operator replaces the text while the first recording is in flight.
            with engine.begin() as conn:
                conn.exec_driver_sql("SET LOCAL lock_timeout='1s'")
                conn.execute(
                    text("UPDATE builtin_fortunes SET display_text='Нов късмет!'")
                )
        return data

    monkeypatch.setattr(glaslab, "synthesize", render)
    assert worker.prepare_catalog(limit=1) == 1
    with engine.begin() as conn:
        assert conn.scalar(text("SELECT spoken_text FROM builtin_fortunes")) is None
        assert (
            conn.scalar(
                text("SELECT count(*) FROM builtin_recordings WHERE status='pending'")
            )
            == 2
        )
        conn.execute(text("UPDATE builtin_fortunes SET active=false"))
    assert not worker.prepare_catalog()
    with engine.begin() as conn:
        conn.execute(text("UPDATE builtin_fortunes SET active=true"))
    assert worker.prepare_catalog() == 2
    assert calls == [
        ("lora", "Късмет за бе де же!"),
        ("lora", "Нов късмет!"),
        ("yavor", "Нов късмет!"),
    ]
    with engine.begin() as conn:
        for reader, key in conn.execute(
            text(
                "SELECT voice_id,object_key FROM builtin_recordings WHERE status='ready'"
            )
        ):
            assert key == worker.catalog_key(
                dict(
                    builtin_id=b,
                    voice_id=reader,
                    spoken_text="Нов късмет!",
                    model_revision=glaslab.MODEL_REVISION,
                    speed=1,
                    melody=1,
                )
            )
        conn.execute(text("UPDATE builtin_fortunes SET display_text=display_text"))
        assert (
            conn.scalar(
                text("SELECT count(DISTINCT object_key) FROM builtin_recordings")
            )
            == 2
        )
    assert not worker.prepare_catalog()


def test_database_catalog_migration_checks_files_only(queue, monkeypatch):
    engine, _, _ = queue
    with engine.begin() as conn:
        with Operations.context(MigrationContext.configure(conn)):
            builtin_recordings.downgrade()
            conn.execute(
                text("""INSERT INTO builtin_fortunes(display_text,normalized_key)
                VALUES ('Щастие!',:key)"""),
                {"key": canonical("Щастие!")},
            )
            builtin_recordings.upgrade()
        assert (
            conn.scalar(
                text("SELECT count(*) FROM builtin_recordings WHERE check_only")
            )
            == 2
        )
    monkeypatch.setattr(
        glaslab, "synthesize", lambda _: pytest.fail("unwanted paid synthesis")
    )
    assert worker.prepare_catalog() == 2
    assert not worker.prepare_catalog()
    with engine.begin() as conn:
        assert (
            conn.scalar(
                text(
                    "SELECT count(*) FROM builtin_recordings WHERE status='failed' AND last_error_code='missing_audio'"
                )
            )
            == 2
        )
        conn.execute(text("UPDATE builtin_fortunes SET spoken_text='Успех!'"))
        assert (
            conn.scalar(
                text(
                    "SELECT count(*) FROM builtin_recordings WHERE NOT check_only AND status='pending' AND last_error_code IS NULL"
                )
            )
            == 2
        )


def test_catalog_background_retries_only_the_missing_voice(queue, monkeypatch):
    engine, _, _ = queue
    with engine.begin() as conn:
        conn.execute(text("UPDATE jobs SET run_after=now()+interval '1 hour'"))
        conn.execute(
            text("INSERT INTO builtin_fortunes(display_text) VALUES ('Радост!')")
        )
    data = glaslab.validate_audio(recording(b"\x00\x40\x00\xc0" * 1200))
    calls = []

    def synth(row):
        calls.append(row["voice_id"])
        if len(calls) == 2:
            raise RecordingFailure("temporary", delay=60)
        return data

    monkeypatch.setattr(glaslab, "synthesize", synth)
    monkeypatch.setattr(worker.time, "sleep", lambda _: None)
    assert not housekeeping.audio_tick()["failed"]
    assert calls == ["lora", "yavor"]
    assert not worker.prepare_catalog()
    with engine.begin() as conn:
        assert (
            conn.scalar(
                text("SELECT voice_id FROM builtin_recordings WHERE status='ready'")
            )
            == "lora"
        )
        assert (
            conn.scalar(
                text(
                    "UPDATE builtin_recordings SET run_after=now() WHERE status='pending' RETURNING attempts"
                )
            )
            == 1
        )
    assert worker.prepare_catalog() == 1
    assert calls == ["lora", "yavor", "yavor"]
    with engine.connect() as conn:
        assert (
            conn.scalar(
                text("SELECT count(*) FROM builtin_recordings WHERE status='ready'")
            )
            == 2
        )
