"""Public stock, allocation and playback must agree on the same recorded version."""

from unittest.mock import Mock
from uuid import uuid4

import pytest
from sqlalchemy import text
from test_groups import household

from data.audio import glaslab, storage
from data.database import runtime
from data.jobs import audio as worker
from presentation.routers import audio, draws, events


@pytest.fixture
def prepared(monkeypatch, tmp_path):
    monkeypatch.setenv("AUDIO_DIR", str(tmp_path))
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setattr(glaslab, "synthesize", lambda _: (b"local-audio", 160))
    with household(events.router, draws.router, audio.router) as (clients, _):
        host = clients["maria"]
        group = host.post(
            "/groups", json={"name": "Проверка", "audio_mode": "required"}
        ).json()
        path = "/events/" + group["event_id"]
        assert (
            host.post(path + "/fortunes", json={"display_text": "Радост!"}).status_code
            == 201
        )
        assert worker.once()
        assert host.get(path + "/me").json()["can_draw"]
        yield host, "/groups/" + group["id"], path, group["event_id"]


@pytest.mark.parametrize(
    "change", ["unknown", "unknown_pending", "extension", "fingerprint"]
)
def test_invalid_recording_is_neither_counted_nor_allocated(
    prepared, change, monkeypatch
):
    host, group, path, event = prepared
    with runtime.engine.begin() as conn:
        updates = {
            "unknown": "UPDATE events SET model_revision='unsupported' WHERE id=:e",
            "extension": "UPDATE audio_assets SET object_key=object_key||'.ogg' WHERE event_id=:e",
            "fingerprint": "UPDATE audio_assets SET fingerprint='stale' WHERE event_id=:e",
        }
        if change == "unknown_pending":
            conn.execute(
                text(
                    """UPDATE audio_assets SET status='pending',object_key=null,duration_ms=null WHERE event_id=:e"""
                ),
                {"e": event},
            )
            change = "unknown"
        conn.execute(text(updates[change]), {"e": event})
    # These requests must not probe S3 or the local filesystem under the draw lock.
    monkeypatch.setattr(
        storage, "size", lambda _: pytest.fail("unexpected storage access")
    )
    preparation = host.get(path + "/preparation").json()
    assert preparation["ready"] == 0 and preparation["failed"] == 1
    assert preparation["items"][0]["status"] == "missing"
    personal = host.get(path + "/me").json()
    assert not personal["can_draw"]
    assert host.get(group + "/audio-status").json()["ready"] == 0
    for result in (
        personal,
        host.get(path + "/manage").json(),
        host.get(group + "/events").json()[0],
        host.get(group).json()["nearest_event"],
        host.get("/groups").json()[0]["nearest_event"],
    ):
        assert result["total"] == result["remaining"] == result["pending"] == 0
        assert result["failed"] == 1
        assert "_recordings" not in result
    assert host.post(path + "/draw", json={}).status_code == 409
    assert host.get("/history").json() == []


def test_repair_removes_only_the_link_and_replay_never_allocates_again(prepared):
    host, _, path, event = prepared
    request = {"request_id": str(uuid4())}
    draw = host.post(path + "/draw", json=request)
    assert draw.status_code == 201
    original = draw.json()
    url = original["audio_url"].removeprefix("/api/v1")
    assert host.get(url).content == b"local-audio"
    with runtime.engine.connect() as conn:
        key = conn.scalar(
            text("SELECT object_key FROM audio_assets WHERE event_id=:e"), {"e": event}
        )
    storage.delete(key)
    assert host.get(url).status_code == 503
    for available in (False, True):
        if available:
            assert worker.once()
        replay = host.post(path + "/draw", json=request)
        assert replay.status_code == 200
        mine = host.get(path + "/me").json()
        assert mine["total"] == 1 and mine["remaining"] == 0 and not mine["can_draw"]
        history = host.get("/history").json()
        assert len(history) == 1 and history[0]["available_until"]
        for item in (replay.json(), mine["result"], history[0]):
            assert item["display_text"] == original["display_text"]
            assert item["draw_id"] == original["draw_id"]
            assert item["audio_url"] == (original["audio_url"] if available else None)
            assert "_recordings" not in item
    assert host.get(url).content == b"local-audio"


def test_invalidated_asset_never_hides_a_received_text(prepared, monkeypatch):
    host, _, path, event = prepared
    first = host.post(path + "/draw", json={}).json()
    with runtime.engine.begin() as conn:
        conn.execute(
            text("UPDATE events SET model_revision='unrecognized' WHERE id=:e"),
            {"e": event},
        )
    read = Mock()
    monkeypatch.setattr(storage, "size", read)
    assert host.get(first["audio_url"].removeprefix("/api/v1")).status_code == 404
    read.assert_not_called()
    for item in (
        host.get("/history").json()[0],
        host.get(path + "/me").json()["result"],
    ):
        assert (
            item["display_text"] == first["display_text"] and item["audio_url"] is None
        )
