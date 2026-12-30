"""Version compatibility without network access or a running database."""

from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock
from uuid import UUID

import pytest

from data.audio import formats, glaslab, playback, queue, storage
from data.jobs import audio as worker
from domain.errors import DomainError
from domain.policies.recordings import RecordingFailure, require_supported_models
from migrations.versions import glaslab as migration
from presentation.routers.audio import serve

ROW: dict[str, Any] = dict(
    event_id=UUID(int=1),
    fortune_id=UUID(int=2),
    builtin_id=UUID(int=3),
    voice_id="lora",
    model_revision="glaslab-v1",
    content_version=2,
    speed=1,
    melody=1,
    spoken_text="Очакват те 12 повода!",
)
# Captured before introducing the registry. Never derive these from the adapter.
ORIGINAL = "ec97a740bf09ba5adf1802c82624030cfdfbaaa7e6c5375504e38f50d916912d"
PREPARED = "93f14274d5cc5be4e5fac841dbf67f23631f62846cd824d4c7c25acb33e6406b"
OLD_CATALOG = (
    "catalog-bda5174dc4dd474dbbe847bf2a6c3bb86aeb7308733f1220451e242150a2e2c8.mp3"
)
CATALOG = "catalog-e238024ab114860e10a372511d16a06d6fcf9094808a921e87bef8cf8fe3c839.mp3"


@pytest.fixture
def alternate(monkeypatch):
    adapter = Mock(
        MODEL_REVISION="another-v2",
        EXTENSION=".ogg",
        MEDIA_TYPE="audio/ogg",
        BACKOFF_KEY="another-backoff",
    )
    adapter.fingerprint.return_value = "new-key"
    adapter.matches_fingerprint.side_effect = lambda row: (
        row["fingerprint"] == "new-key"
    )
    adapter.catalog_key.return_value = f"catalog-{'e' * 64}.ogg"
    adapter.sample_key.side_effect = lambda voice: f"sample-v2-{voice}.ogg"
    adapter.validate_audio.return_value = (b"audio", 90)
    monkeypatch.setattr(formats, "registry", formats.RecordingFormats(adapter, glaslab))
    return adapter


@pytest.mark.parametrize(
    "fingerprint,expected,catalog",
    [
        (ORIGINAL, ROW["spoken_text"], OLD_CATALOG),
        (PREPARED, "Очакват те дванадесет повода!", CATALOG),
    ],
)
def test_original_and_prepared_jobs_keep_their_keys_and_readings(
    monkeypatch, alternate, fingerprint, expected, catalog
):
    row = dict(ROW, fingerprint=fingerprint)
    assert migration.fingerprint(row) == ORIGINAL
    assert queue.fingerprint(row) == PREPARED
    assert formats.matches_fingerprint(row)
    assert worker.catalog_key(row) == catalog
    assert glaslab.sample_key("lora") == "sample-glaslab-v1-glaslab-mp3-v1-lora.mp3"
    fetch = Mock(return_value=(b"audio", 100))
    monkeypatch.setattr(glaslab, "fetch_mp3", fetch)
    formats.registry.for_job(row).synthesize(row)
    assert fetch.call_args.args[1]["text"] == expected
    alternate.synthesize.assert_not_called()


def test_alternate_catalog_cache_and_old_media_coexist(
    alternate, monkeypatch, tmp_path
):
    monkeypatch.setenv("AUDIO_DIR", str(tmp_path))
    monkeypatch.setattr(storage, "local", lambda: True)
    row = dict(ROW, model_revision=alternate.MODEL_REVISION, fingerprint="new-key")
    require_supported_models(
        [ROW["model_revision"], row["model_revision"]], formats.registry.revisions
    )
    assert queue.fingerprint(row) == row["fingerprint"]
    assert queue.sample_key("lora") == "sample-v2-lora.ogg"
    key = worker.catalog_key(row)
    for shared, mime in ((key, "audio/ogg"), (CATALOG, "audio/mpeg")):
        storage.put(shared, b"audio")
        ref = storage.catalog_reference(shared, ROW["fortune_id"])
        assert storage.CATALOG.fullmatch(ref)
        assert storage.media_key(ref) == shared
        response = serve(SimpleNamespace(headers={"Range": "bytes=1-3"}), playback, ref)
        assert response.status_code == 206 and response.body == b"udi"
        assert response.headers["Content-Type"] == mime
    assert worker.catalog_recording(row) == (key, 90, False)
    alternate.validate_audio.assert_called_once_with(b"audio")
    alternate.synthesize.assert_not_called()


def test_unknown_or_mixed_revisions_never_select_the_default(alternate):
    with pytest.raises(ValueError, match="duplicate"):
        formats.RecordingFormats(glaslab, glaslab)
    with pytest.raises(DomainError, match="model_version"):
        require_supported_models(["unknown"], formats.registry.revisions)
    for revision, failure in (
        ("unknown", "model_mismatch"),
        ("another-v2", "stale_job"),
    ):
        stale = dict(ROW, model_revision=revision, fingerprint=ORIGINAL)
        assert not formats.matches_fingerprint(stale)
        with pytest.raises(RecordingFailure, match=failure) as rejected:
            worker.catalog_recording(stale)
        assert rejected.value.permanent
    assert not formats.matches_fingerprint(
        dict(ROW, fingerprint=PREPARED, object_key=alternate.catalog_key.return_value)
    )
    alternate.synthesize.assert_not_called()
    alternate.catalog_key.assert_not_called()


def test_remote_uploads_use_the_encoding_of_the_object_key(alternate, monkeypatch):
    client = Mock()
    monkeypatch.setattr(storage, "local", lambda: False)
    monkeypatch.setattr(storage, "remote", lambda: (client, "private-tests"))
    for extension, mime in ((".ogg", "audio/ogg"), (".mp3", "audio/mpeg")):
        storage.put("sample-lora" + extension, b"recording")
        assert client.put_object.call_args.kwargs["ContentType"] == mime
    with pytest.raises(OSError):
        playback.media_type("unrecognized.wav")


@pytest.mark.parametrize("bad_key", [CATALOG, "elsewhere.ogg", "../sample.ogg"])
def test_mismatched_catalog_key_rejected_before_io(alternate, monkeypatch, bad_key):
    alternate.catalog_key.return_value = bad_key
    read = Mock()
    monkeypatch.setattr(storage, "size", read)
    row = dict(ROW, model_revision=alternate.MODEL_REVISION, fingerprint="new-key")
    with pytest.raises(RecordingFailure, match="invalid_catalog_key"):
        worker.catalog_recording(row)
    read.assert_not_called()
    alternate.synthesize.assert_not_called()


def test_invalid_sample_and_reserved_revision_are_rejected(alternate):
    alternate.sample_key.side_effect = lambda _: "sample-old.mp3"
    with pytest.raises(RecordingFailure, match="invalid_sample_key"):
        queue.sample_key("lora")
    alternate.MODEL_REVISION = "unprepared"
    with pytest.raises(ValueError, match="revision"):
        formats.RecordingFormats(alternate)
