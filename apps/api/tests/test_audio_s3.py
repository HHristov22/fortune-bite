"""Playback contract tests and opt-in S3 integration against local RustFS."""

import os
import secrets
import subprocess
import time
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from botocore.exceptions import ClientError

from data.audio import playback, storage
from data.database import runtime as core
from domain.errors import DomainError, ErrorKind
from presentation.routers.audio import serve


@pytest.mark.parametrize("operation", ["head_object", "get_object"])
@pytest.mark.parametrize(
    "status,code,repairs",
    [(404, "NoSuchKey", 1), (404, "NoSuchBucket", 0), (503, "SlowDown", 0)],
)
def test_missing_recording_recovery(monkeypatch, operation, status, code, repairs):
    client = Mock()
    client.head_object.return_value = {"ContentLength": 4}
    getattr(client, operation).side_effect = ClientError(
        {"Error": {"Code": code}, "ResponseMetadata": {"HTTPStatusCode": status}},
        operation,
    )
    monkeypatch.setenv("STORAGE_BACKEND", "s3")
    monkeypatch.setattr(storage, "remote", lambda: (client, "private-tests"))
    repair = Mock()
    with pytest.raises(DomainError) as error:
        serve(SimpleNamespace(headers={}), playback, "private.mp3", repair)
    assert error.value.kind is ErrorKind.UNAVAILABLE
    assert repair.call_count == repairs
    assert client.get_object.called == (operation == "get_object")


@pytest.mark.skipif(os.getenv("TEST_S3_DOCKER") != "1", reason="Requires local Docker")
def test_private_bucket(monkeypatch):
    assert core.local
    endpoint = "http://127.0.0.1:19867"
    key = secrets.token_urlsafe(24)
    for name, val in {
        "AWS_ACCESS_KEY_ID": "localadmin",
        "AWS_SECRET_ACCESS_KEY": key,
        "AWS_REGION": "us-east-1",
        "S3_BUCKET": "private-tests",
        "S3_ENDPOINT_URL": endpoint,
        "STORAGE_BACKEND": "s3",
        "RUSTFS_ACCESS_KEY": "localadmin",
        "RUSTFS_SECRET_KEY": key,
    }.items():
        monkeypatch.setenv(name, val)
    monkeypatch.delenv("AWS_SESSION_TOKEN", raising=False)
    storage.remote.cache_clear()
    cid = subprocess.check_output(
        [
            "docker",
            "run",
            "-d",
            "--rm",
            "-e",
            "RUSTFS_ACCESS_KEY",
            "-e",
            "RUSTFS_SECRET_KEY",
            "-p",
            "127.0.0.1:19867:9000",
            "rustfs/rustfs",
        ],
        text=True,
    ).strip()
    try:
        for _ in range(60):
            try:
                if httpx.get(endpoint).status_code == 403:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(0.25)
        client, bucket = storage.remote()
        client.create_bucket(Bucket=bucket)
        storage.put("sample.mp3", b"data-private")
        assert storage.size("sample.mp3") == 12
        assert storage.read_bounded("sample.mp3") == b"data-private"
        storage.put("sample-man.mp3", b"sample")
        assert storage.samples() == {"sample-man.mp3"}
        storage.delete("sample-man.mp3")
        assert storage.read("sample.mp3", 0, 3) == b"data"
        assert (
            httpx.get(endpoint + "/private-tests/fortunebite/sample.mp3").status_code
            == 403
        )
        assert len(list(storage.objects())) == 1
        storage.put("second.mp3", b"second")
        assert storage.delete_many(["sample.mp3", "second.mp3"]) == [
            "sample.mp3",
            "second.mp3",
        ]
        assert storage.delete_many(["second.mp3"]) == ["second.mp3"]
        with pytest.raises(FileNotFoundError):
            playback.size("sample.mp3")
        with pytest.raises(FileNotFoundError):
            playback.read("sample.mp3", 0, 3)
        assert not list(storage.objects())
    finally:
        storage.remote.cache_clear()
        subprocess.run(["docker", "stop", cid], check=True)


@pytest.mark.parametrize("size", [0, 4, 5, storage.MAX_BYTES + 1])
def test_cached_audio_only_needs_one_bounded_get(monkeypatch, size):
    body = Mock()
    body.read.return_value = b"data"
    client = Mock()
    client.get_object.return_value = {"ContentLength": size, "Body": body}
    monkeypatch.setenv("STORAGE_BACKEND", "s3")
    monkeypatch.setattr(storage, "remote", lambda: (client, "private-tests"))
    if size == 5:
        with pytest.raises(OSError):
            storage.read_bounded("sample.mp3")
    elif size == 4:
        assert storage.read_bounded("sample.mp3") == b"data"
        body.read.assert_called_once_with(5)
    else:
        assert storage.read_bounded("sample.mp3") == b""
        body.read.assert_not_called()
    client.head_object.assert_not_called()
    client.get_object.assert_called_once()
    body.close.assert_called_once()
