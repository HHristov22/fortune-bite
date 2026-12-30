"""GlasLab voice discovery, bounded MP3 downloads and FFmpeg validation."""

import os
import re
import subprocess
import time

import httpx
from imageio_ffmpeg import get_ffmpeg_exe

from data.audio import MAX_BYTES
from data.audio.glaslab_v1 import (
    MODEL_REVISION,
    reading,
)
from data.audio.glaslab_v1 import catalog_key as catalog_key
from data.audio.glaslab_v1 import fingerprint as fingerprint
from data.audio.glaslab_v1 import matches_fingerprint as matches_fingerprint
from data.audio.glaslab_v1 import sample_key as sample_key
from domain.policies.recordings import RecordingFailure

EXTENSION = ".mp3"
MEDIA_TYPE = "audio/mpeg"
BACKOFF_KEY = "glaslab-backoff"


def validate_audio(data: bytes) -> tuple[bytes, int]:
    # Decode a bounded stream to verify duration and reject empty audio.
    result = subprocess.run(
        [
            get_ffmpeg_exe(),
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-f",
            "mp3",
            "-i",
            "pipe:0",
            "-t",
            "181",
            "-ar",
            "24000",
            "-ac",
            "1",
            "-f",
            "s16le",
            "pipe:1",
        ],
        input=data,
        capture_output=True,
        timeout=15,
    )
    pcm = result.stdout
    if result.returncode or not 480 <= len(pcm) <= 180 * 48000 or not any(pcm):
        raise RecordingFailure("invalid_audio")
    return bytes(data), round(len(pcm) / 48)


def glaslab_url():
    base = os.getenv(
        "GLASLAB_URL", "https://glaslab-840583036406.europe-west1.run.app"
    ).rstrip("/")
    return base


def response_failure(status: int, retry_after: str = "") -> RecordingFailure:
    delay = (
        min(int(retry_after), 3600)
        if retry_after.isdecimal() and len(retry_after) < 8
        else 0
    )
    return RecordingFailure(
        f"glaslab_{status}",
        permanent=400 <= status < 500 and status not in (408, 425, 429),
        delay=delay or (60 if status == 429 else 0),
        shared_backoff=status == 429,
    )


def fetch_mp3(path, payload=None):
    base = glaslab_url()
    with httpx.stream(
        "GET" if payload is None else "POST",
        base + path,
        json=payload,
        timeout=httpx.Timeout(85, connect=5),
        trust_env=False,
    ) as response:
        if response.status_code != 200:
            raise response_failure(
                response.status_code, response.headers.get("retry-after", "")
            )
        if response.headers.get("content-type", "").split(";")[0] != MEDIA_TYPE:
            raise RecordingFailure("invalid_audio")
        data = bytearray()
        for block in response.iter_bytes(65536):
            data.extend(block)
            if len(data) > MAX_BYTES:
                raise RecordingFailure("oversize", True)
    return validate_audio(bytes(data))


def synthesize(row):
    if row["model_revision"] != MODEL_REVISION:
        raise RecordingFailure("model_mismatch", True)
    return fetch_mp3(
        "/v1/speech",
        {
            "text": reading(row),
            "voice": row["voice_id"],
            "speed": float(row["speed"]),
            "format": "mp3",
        },
    )


def sample_audio(voice: str, *, scheduled: bool) -> tuple[bytes, int]:
    # The scheduler has a bounded runtime. Interactive preparation may retry.
    path = f"/v1/voices/{voice}/sample"
    pauses = () if scheduled else (2, 8, 30)
    for pause in pauses:
        try:
            return fetch_mp3(path)
        except (RecordingFailure, httpx.TransportError) as error:
            if isinstance(error, RecordingFailure) and (
                error.permanent or error.shared_backoff
            ):
                raise
            time.sleep(max(pause, getattr(error, "delay", 0)))
    return fetch_mp3(path)


def fetch_voices() -> dict[str, str]:
    response = httpx.get(glaslab_url() + "/v1/voices", timeout=20, trust_env=False)
    if response.status_code == 429:
        raise response_failure(429, response.headers.get("retry-after", ""))
    response.raise_for_status()
    rows = response.json()
    if not isinstance(rows, list) or not 1 <= len(rows) <= 64:
        raise RecordingFailure("invalid_catalog")
    voices = {}
    for item in rows:
        voice = item["id"]
        label = item["name"].strip()
        if (
            item.get("language") != "bg"
            or not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", voice)
            or not 1 <= len(label) <= 60
            or voice in voices
        ):
            raise RecordingFailure("invalid_catalog")
        voices[voice] = label
    return voices
