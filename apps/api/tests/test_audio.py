"""Private queue tests against a temporary PostgreSQL schema and actual FFmpeg."""

import os
import subprocess
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

import audio
import audio_store as store
import audio_worker as worker
import core
import draws
import events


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
    with pytest.raises(worker.Failure):
        worker.validate_mp3(b"ID3invalid")
    data = recording(b"\x00\x40\x00\xc0" * 1200)
    saved, ms = worker.validate_mp3(data)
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
    monkeypatch.setattr(worker.httpx, "stream", response)
    with pytest.raises(worker.Failure) as exc:
        worker.synthesize(
            dict(
                model_revision=audio.MODEL_REVISION,
                voice_id="niki",
                speed=1,
                spoken_text="Успех!",
            )
        )
    assert (exc.value.permanent, exc.value.delay) == (permanent, delay)
    assert exc.value.code == ("invalid_audio" if status == 200 else f"glaslab_{status}")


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
                {"rev": audio.MODEL_REVISION},
            )
            conn.exec_driver_sql("""
                insert into fortunes(event_id,group_id,author_id,display_text,spoken_text,normalized_key)
                select id,group_id,created_by,'Радост!','Радост!','радост!' from events;
            """)
            assert not audio.enqueue(conn, event)
            users = dict(
                conn.execute(text("select role,user_id from memberships")).all()
            )
        app = FastAPI()
        app.include_router(audio.router)
        app.include_router(draws.router)
        app.include_router(events.router)

        def identity(request: Request):
            return {"id": users[request.headers["actor"]]}

        app.dependency_overrides[core.current_user] = identity
        with TestClient(app, headers={"actor": "owner"}) as client:
            yield engine, event, client
    finally:
        engine.dispose()
        with engine.begin() as conn:
            conn.exec_driver_sql(f"drop schema {schema} cascade")
        engine.dispose()


def test_workers_and_crash(queue):
    engine, event, client = queue
    with Session(engine) as first, first.begin():
        stale = worker.claim(first)
        with Session(engine) as second, second.begin():
            assert worker.claim(second) is None
    with engine.begin() as conn:
        conn.exec_driver_sql("update jobs set lease_until=now()-interval '1 second'")
        current = worker.claim(conn)
        assert current["attempts"] == 1 and current["token"] != stale["token"]
        assert not worker.finish(conn, stale, "old.mp3", 100)
        worker.finish(conn, current, error=worker.Failure("glaslab_429", delay=40))
        assert conn.scalar(
            text("select run_after>now()+interval '39 seconds' from jobs")
        )
        conn.exec_driver_sql("update jobs set run_after=now()")
        job = worker.claim(conn)
        worker.finish(conn, job, error=worker.Failure("glaslab_401", True))
        assert conn.scalar(text("select status from jobs")) == "failed"
    path = f"/events/{event}/fortunes/{job['fortune_id']}/retry"
    assert client.post(path, json={}, headers={"actor": "member"}).status_code == 404
    with engine.begin() as conn:
        conn.exec_driver_sql("update events set ends_at=now()")
    assert client.post(path, json={}).status_code == 409
    with engine.begin() as conn:
        conn.exec_driver_sql("update events set ends_at=null")
    assert client.post(path, json={}).status_code == 202
    assert client.post(path, json={}).status_code == 409
    with engine.begin() as conn:
        old = worker.claim(conn)
        audio.invalidate(conn, event)
        conn.exec_driver_sql("update events set voice_id='yavor'")
        assert not audio.enqueue(conn, event)
        new = worker.claim(conn)
        assert old["fingerprint"] != new["fingerprint"]
        conn.exec_driver_sql(
            "update fortunes set spoken_text='Усмивки!', content_version=content_version+1"
        )
        assert not worker.finish(conn, new, "stale.mp3", 100)
        assert not audio.ready(conn, event)
        assert not audio.enqueue(conn, event)
        assert worker.claim(conn)["fingerprint"] != new["fingerprint"]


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
            worker,
            "synthesize",
            lambda row: worker.validate_mp3(recording(b"\x00\x40\x00\xc0" * 1200)),
        )
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "update events set status='collecting',ends_at=now()+interval '1 day'"
        )
    prepared = client.post(f"/events/{event}/prepare", json={"expected_version": 1})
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
        assert audio.enqueue(conn, event)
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
        worker,
        "synthesize",
        lambda row: worker.validate_mp3(recording(b"\x00\x40\x00\xc0" * 1200)),
    )
    assert worker.once()
    archive = f"/events/{event}/archive"
    member = {"actor": "member"}
    with engine.begin() as conn:
        fortune = conn.scalar(text("select id from fortunes"))
    audio_path = f"{archive}/{fortune}/audio"
    assert client.get(archive, headers=member).status_code == 404
    assert client.get(audio_path, headers=member).status_code == 404
    with engine.begin() as conn:
        conn.exec_driver_sql("""
            update events set status='open',ends_at=now()-interval '89 days';
            insert into draws(event_id,user_id,fortune_id)
            select event_id,author_id,id from fortunes;
        """)
        key = conn.scalar(text("select object_key from audio_assets"))
    result = client.get(archive, headers=member).json()
    assert result[0]["audio_url"] == "/api/v1" + audio_path
    assert client.get(f"{archive}/{uuid4()}/audio", headers=member).status_code == 404
    assert client.get(audio_path, headers=member).status_code == 200
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "update memberships set status='removed' where role='member'"
        )
    assert client.get(audio_path, headers=member).status_code == 404
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "update memberships set status='active' where role='member'"
        )
    worker.purge()
    assert client.get(audio_path, headers=member).status_code == 200
    assert client.get(f"/events/{event}/me/audio").status_code == 200
    with engine.begin() as conn:
        assert conn.scalar(text("select status from events")) == "closed"
        conn.exec_driver_sql("update events set purge_after=now()-interval '1 second'")
    assert client.get(f"/events/{event}/me/audio").status_code == 404
    assert client.get(archive, headers=member).status_code == 404
    assert client.get(audio_path, headers=member).status_code == 404

    def unavailable(key):
        raise OSError

    with monkeypatch.context() as patch:
        patch.setattr(store, "delete", unavailable)
        with pytest.raises(RuntimeError):
            worker.purge()
    with engine.begin() as conn:
        assert conn.scalar(text("select count(*) from events")) == 1
    worker.purge()
    worker.purge()
    with pytest.raises(FileNotFoundError):
        store.size(key)
    with engine.begin() as conn:
        for table in ("events", "draws", "audio_assets", "jobs", "fortunes"):
            assert conn.scalar(text(f"select count(*) from {table}")) == 0


def test_live_append_preserves_recordings_and_lease(queue, monkeypatch):
    engine, event, client = queue

    def synth(row):
        return worker.validate_mp3(
            recording(
                b"\x00\x40\x00\xc0"
                * (1200 if row["spoken_text"] == "Радост!" else 2400)
            )
        )

    monkeypatch.setattr(worker, "synthesize", synth)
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
        claimed = worker.claim(conn)
        assert claimed["spoken_text"] == "Успех!"
    append("Пътуване!")
    with engine.begin() as conn:
        audio.enqueue_new(conn, event)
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
        assert worker.finish(conn, claimed, "second.mp3", ms)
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
        worker,
        "synthesize",
        lambda row: worker.validate_mp3(recording(b"\x00\x40\x00\xc0" * 1200)),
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
        worker.httpx,
        "get",
        lambda *a, **k: httpx.Response(
            200, json=rows, request=httpx.Request("GET", "https://example.test")
        ),
    )
    assert worker.sync_voices() == 1
    rows[0]["id"] = "../broken"
    with pytest.raises(worker.Failure):
        worker.sync_voices()
    with engine.connect() as conn:
        assert conn.scalars(text("select label from voices where active")).all() == [
            "Искра"
        ]
        assert conn.scalar(text("select active from voices where id='lora'")) is False
        assert conn.scalar(text("select spoken_text from fortunes")) is None


def test_retention_reactivation_retry_and_leases(queue, monkeypatch):
    import housekeeping as maintenance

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
        assert audio.enqueue(conn, event)
    maintenance.prune()
    assert store.size("old.mp3") == 3
    with engine.begin() as conn:
        audio.invalidate(conn, event)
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
        assert not audio.enqueue(conn, event)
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
    monkeypatch.setattr(main.housekeeping, "daily", lambda: {"failed": []})
    with TestClient(main.app) as client:
        for header in ["", "Bearer bogus", "Basic " + token]:
            assert (
                client.get(
                    "/api/v1/maintenance", headers={"authorization": header}
                ).status_code
                == 403
            )
        assert (
            client.get(
                "/api/v1/maintenance", headers={"authorization": "Bearer " + token}
            ).status_code
            == 200
        )


def test_archived_work_is_paused_before_claim_and_finish(queue):
    engine, _, _ = queue
    with engine.begin() as conn:
        conn.exec_driver_sql("update groups set archived_at=now()")
        assert worker.claim(conn) is None
        conn.exec_driver_sql("update groups set archived_at=null")
        job = worker.claim(conn)
        conn.exec_driver_sql("update groups set archived_at=now()")
        assert not worker.finish(conn, job, "stale.mp3", 100)
        assert not conn.scalar(text("select object_key from audio_assets"))
        conn.exec_driver_sql("update groups set archived_at=null")
        conn.exec_driver_sql("update jobs set lease_until=now()-interval '1 second'")
        assert worker.claim(conn)["token"] != job["token"]
