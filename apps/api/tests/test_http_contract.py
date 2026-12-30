"""Public HTTP responses and post-commit work, on the full application and Alembic head."""

from secrets import token_urlsafe
from unittest.mock import Mock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from test_groups import household

import main
from data.audio import lifecycle as audio_lifecycle
from data.audio import storage as audio_store
from data.database import runtime as core
from domain.services import fortunes
from presentation.errors import ErrorResponse

BASE = "/api/v1"


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("AUDIO_DIR", str(tmp_path))
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    with household() as (_, users):
        session, csrf = token_urlsafe(), token_urlsafe()
        with core.engine.begin() as conn:
            conn.execute(
                text("""INSERT INTO sessions(user_id,token_digest,csrf_digest,expires_at)
                VALUES(:u,:token,:csrf,now()+interval '1 hour')"""),
                dict(
                    u=users["maria"]["id"],
                    token=core.digest(session),
                    csrf=core.digest(csrf),
                ),
            )
        with TestClient(
            main.create_app(),
            headers={"Origin": core.origin, "X-CSRF-Token": csrf},
            cookies={"session": session, "csrf": csrf},
        ) as api:
            yield api


def new_event(client, mode):
    response = client.post(
        BASE + "/groups", json={"name": "Празник", "audio_mode": mode}
    )
    assert response.status_code == 201
    return BASE + "/events/" + response.json()["event_id"]


def add_piece(client, path):
    response = client.post(path + "/fortunes", json={"display_text": "Радост!"})
    assert response.status_code == 201
    return {"expected_version": response.json()["version"]}


def test_close_commits_before_cleanup_and_survives_queue_outage(client, caplog):
    path = new_event(client, "required")
    action = add_piece(client, path)
    key = f"{uuid4()}.mp3"
    audio_store.put(key, b"private test recording")
    with core.engine.begin() as conn:
        conn.execute(
            text("""UPDATE audio_assets SET status='ready', duration_ms=1000, object_key=:key
            WHERE event_id=:event"""),
            dict(key=key, event=path.split("/")[-1]),
        )
    with patch.object(
        audio_lifecycle,
        "_claim_deletions",
        side_effect=OperationalError(None, None, RuntimeError(key)),
    ) as claim:
        response = client.post(path + "/close", json=action)
    assert response.status_code == 200 and response.json()["status"] == "closed"
    claim.assert_called_once()
    assert "audio_deletion_deferred" in caplog.text and key not in caplog.text
    with core.engine.connect() as conn:
        assert conn.scalar(
            text("SELECT 1 FROM retired_objects WHERE object_key=:key"), {"key": key}
        )
        assert not conn.scalar(
            text("SELECT 1 FROM audio_assets WHERE object_key=:key"), {"key": key}
        )
    assert client.get(path + "/manage").json()["status"] == "closed"
    assert audio_store.size(key) > 0
    audio_lifecycle.flush_retired(strict=True)
    with pytest.raises(FileNotFoundError):
        audio_store.size(key)


def test_close_text_skips_physical_cleanup(client):
    path = new_event(client, "text_only")
    action = add_piece(client, path)
    with patch.object(audio_lifecycle, "_claim_deletions") as claim:
        assert client.post(path + "/close", json=action).status_code == 200
        claim.assert_not_called()


def test_public_responses_use_the_documented_shape(client):
    paths = main.app.openapi()["paths"]
    path = new_event(client, "text_only")
    registration = client.post(BASE + "/auth/register", json={})
    stale = client.patch(path, json={"expected_version": 2, "audio_mode": "required"})
    for result, route, method, status, code in [
        (registration, "/auth/register", "post", 422, "validation"),
        (stale, "/events/{e}", "patch", 409, "version_conflict"),
    ]:
        assert result.status_code == status
        schema = paths[BASE + route][method]["responses"][str(status)]["content"][
            "application/json"
        ]["schema"]
        assert schema == {"$ref": "#/components/schemas/ErrorResponse"}
        error = ErrorResponse.model_validate(result.json()).error
        assert error.code == code and error.message
        assert error.request_id == result.headers["X-Request-ID"]
    assert stale.json()["error"]["version"] == 1
    assert "version" not in registration.json()["error"]


def test_openapi_declares_json_results_and_shared_errors():
    spec = main.app.openapi()
    assert "HTTPValidationError" not in spec["components"]["schemas"]
    for path in spec["paths"].values():
        for operation in path.values():
            assert "default" in operation["responses"]
            for status, response in operation["responses"].items():
                media = response.get("content", {}).get("application/json")
                if media is not None:
                    assert media.get("schema"), (operation["operationId"], status)
                if status in {"409", "422", "default"}:
                    assert media["schema"] == {
                        "$ref": "#/components/schemas/ErrorResponse"
                    }


def test_cloud_drain_follows_committed_queue_work_and_repair(client):
    drain = Mock()
    client.app.state.drain_audio = drain
    client.app.state.cloud = True
    add_piece(client, new_event(client, "text_only"))
    drain.assert_not_called()
    path = new_event(client, "required")
    add_piece(client, path)
    drain.assert_called_once()
    drain.reset_mock()
    event_id = path.split("/")[-1]
    with core.engine.begin() as conn:
        fortune = conn.scalar(
            text("""UPDATE audio_assets SET status='ready', duration_ms=1000, object_key=:key
            WHERE event_id=:event RETURNING fortune_id"""),
            dict(key=f"{uuid4()}.mp3", event=event_id),
        )
    # A missing file commits a repair job before returning an HTTP error.
    result = client.get(f"{path}/fortunes/{fortune}/preview")
    assert result.status_code == 503
    drain.assert_called_once()
    drain.reset_mock()
    result = client.post(path + "/process")
    assert result.status_code == 202 and result.json() == {"scheduled": True}
    drain.assert_called_once()


def test_rolled_back_queue_work_does_not_dispatch(client):
    drain = Mock()
    client.app.state.drain_audio = drain
    client.app.state.cloud = True
    path = new_event(client, "required")
    with patch.object(
        fortunes, "changed", side_effect=OperationalError(None, None, RuntimeError())
    ):
        result = client.post(path + "/fortunes", json={"display_text": "Радост!"})
    assert result.status_code == 503
    drain.assert_not_called()
    assert client.get(path + "/manage").json()["count"] == 0


def test_initial_deadline_is_optional_but_not_nullable_in_the_contract():
    schemas = main.app.openapi()["components"]["schemas"]
    edit = schemas["Edit"]
    assert "ends_on" not in edit["required"]
    assert edit["properties"]["ends_on"]["type"] == "string"
    assert edit["properties"]["ends_on"]["format"] == "date"
