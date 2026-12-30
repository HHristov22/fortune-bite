"""Private, bounded audio storage. Keys are generated only by the worker."""

import os
import re
import tempfile
from contextlib import contextmanager
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from uuid import UUID

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from data.audio import MAX_BYTES as MAX_BYTES
from data.audio import formats

PREFIX = "fortunebite/"
CATALOG = re.compile(r"(catalog-[0-9a-f]{64})(?:-[0-9a-f]{32})?(\.[a-z0-9]+)")


def catalog_reference(key: str, asset_id: UUID) -> str:
    """Keep audio_assets.object_key unique while sharing one catalog object."""
    match = CATALOG.fullmatch(key)
    if not match:
        raise ValueError("Invalid catalog key")
    return f"{match[1]}-{asset_id.hex}{match[2]}"


def media_key(key: str) -> str:
    match = CATALOG.fullmatch(key)
    return match[1] + match[2] if match else key


def local():
    backend = os.getenv("STORAGE_BACKEND", "local")
    if (
        backend == "local"
        and os.getenv("APP_ENV", "development") in ("development", "test")
        and (not os.getenv("VERCEL") or os.getenv("VERCEL_ENV") == "development")
    ):
        return True
    if backend != "s3":
        raise RuntimeError("Private S3 storage required")
    return False


def directory():
    return Path(os.getenv("AUDIO_DIR", "./private/audio")).resolve()


@lru_cache
def remote():
    return boto3.client(
        "s3",
        endpoint_url=os.getenv("S3_ENDPOINT_URL") or os.getenv("S3_ENDPOINT"),
        region_name=os.getenv("S3_REGION") or os.getenv("AWS_REGION", "eu-central-1"),
        config=Config(connect_timeout=3, read_timeout=10, retries={"max_attempts": 2}),
    ), os.environ["S3_BUCKET"]


def params(key):
    client, bucket = remote()
    return client, {"Bucket": bucket, "Key": PREFIX + key}


def put(key, data):
    if not 0 < len(data) <= MAX_BYTES:
        raise ValueError("Invalid encoded length")
    if local():
        root = directory()
        root.mkdir(parents=True, exist_ok=True, mode=0o700)
        with tempfile.NamedTemporaryFile(
            dir=root, delete=False, prefix="upload-"
        ) as out:
            out.write(data)
        os.replace(out.name, root / key)
    else:
        client, args = params(key)
        client.put_object(
            **args,
            Body=data,
            ContentType=formats.registry.media_type(key),
            CacheControl="private, no-store",
        )


def delete(key):
    if local():
        (directory() / key).unlink(missing_ok=True)
    else:
        client, args = params(key)
        client.delete_object(**args)


def delete_many(keys):
    """Report only confirmed deletions. Missing keys are safe to delete again."""
    client, bucket = remote()
    response = client.delete_objects(
        Bucket=bucket, Delete={"Objects": [{"Key": PREFIX + key} for key in keys]}
    )
    confirmed = {item["Key"] for item in response.get("Deleted", [])}
    return [key for key in keys if PREFIX + key in confirmed]


def object_page(cursor=None, batch=500):
    """List at most one page. Treat the S3 continuation token as opaque."""
    if local():
        root = directory()
        if not root.exists():
            return [], None
        names = sorted(
            p.name for p in root.iterdir() if p.name > (cursor or "") and p.is_file()
        )
        entries = []
        for name in names[:batch]:
            try:
                modified = (root / name).stat().st_mtime
            except FileNotFoundError:
                continue
            entries.append((name, datetime.fromtimestamp(modified, UTC)))
        return entries, names[batch - 1] if len(names) > batch else None
    client, bucket = remote()
    args = {"Bucket": bucket, "Prefix": PREFIX, "MaxKeys": batch}
    if cursor:
        args["ContinuationToken"] = cursor
    page = client.list_objects_v2(**args)
    entries = [
        (item["Key"][len(PREFIX) :], item["LastModified"])
        for item in page.get("Contents", [])
    ]
    return entries, page.get("NextContinuationToken")


def objects():
    cursor = None
    while True:
        entries, cursor = object_page(cursor)
        yield from entries
        if not cursor:
            return


@contextmanager
def _object_access():
    """A missing recording has the same meaning on HEAD and on a later GET."""
    try:
        yield
    except ClientError as error:
        status = error.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
        code = error.response.get("Error", {}).get("Code")
        if status == 404 and code != "NoSuchBucket":
            raise FileNotFoundError from None
        raise


def size(key: str) -> int:
    key = media_key(key)
    if local():
        return (directory() / key).stat().st_size
    client, args = params(key)
    with _object_access():
        return client.head_object(**args)["ContentLength"]


def read_bounded(key: str) -> bytes:
    """Validate a whole cached object with one GET, without a separate HEAD."""
    key = media_key(key)
    if local():
        with (directory() / key).open("rb") as stream:
            data = stream.read(MAX_BYTES + 1)
            return data if len(data) <= MAX_BYTES else b""
    client, args = params(key)
    with _object_access():
        result = client.get_object(**args)
        body = result["Body"]
        try:
            length = result["ContentLength"]
            if not 0 < length <= MAX_BYTES:
                return b""
            data = body.read(length + 1)
            if len(data) != length:
                # A truncated download is not evidence that synthesis is needed.
                raise OSError("Incomplete object")
            return data
        finally:
            body.close()


def read(key, start, end):
    key = media_key(key)
    if local():
        with (directory() / key).open("rb") as stream:
            stream.seek(start)
            return stream.read(end - start + 1)
    client, args = params(key)
    with _object_access():
        stream = client.get_object(**args, Range=f"bytes={start}-{end}")["Body"]
        try:
            return stream.read(end - start + 1)
        finally:
            stream.close()


def samples():
    if local():
        return {
            p.name
            for p in directory().glob("sample-*")
            if p.name.endswith(formats.registry.extensions)
            and 0 < p.stat().st_size <= MAX_BYTES
        }
    client, bucket = remote()
    return {
        entry["Key"][len(PREFIX) :]
        for page in client.get_paginator("list_objects_v2").paginate(
            Bucket=bucket, Prefix=PREFIX + "sample-"
        )
        for entry in page.get("Contents", [])
        if 0 < entry["Size"] <= MAX_BYTES
    }
