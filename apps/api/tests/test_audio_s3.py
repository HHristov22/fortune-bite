"""Optional S3 integration using a disposable RustFS container on loopback."""

import os
import secrets
import subprocess
import time

import httpx
import pytest

from data.audio import storage
from data.database import runtime as core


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
        assert not list(storage.objects())
    finally:
        storage.remote.cache_clear()
        subprocess.run(["docker", "stop", cid], check=True)
