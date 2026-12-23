"""Single-process Bulgarian speech service. Run behind the application's backend."""
from contextlib import asynccontextmanager
import io
import os
from pathlib import Path
import secrets
from threading import Lock
from typing import Annotated, Literal
import unicodedata
import wave

from download import REVISION

import numpy as np
from fastapi import Depends, FastAPI, HTTPException, Response
from fastapi.responses import FileResponse
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, ConfigDict, Field, field_validator

BASE = Path(__file__).resolve().parent
Voice = Literal["woman", "man", "woman2", "man2", "woman3", "man3"]
VOICES = dict(zip(Voice.__args__, ["Жена 1", "Мъж 1", "Жена 2", "Мъж 2", "Жена 3", "Мъж 3"]))
key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


class Speech(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=400)
    voice: Voice = "woman2"
    speed: float = Field(1.0, ge=0.8, le=1.2, allow_inf_nan=False)
    melody: float = Field(1.0, ge=0.7, le=1.5, allow_inf_nan=False)

    @field_validator("text")
    @classmethod
    def validate_text(cls, value):
        # The model accepts inline voice tags. Enforce the single voice chosen by the backend.
        normalized = unicodedata.normalize("NFKC", value)
        if "[" in normalized or "]" in normalized:
            raise ValueError("Избери глас от менюто. Тагове в текста не са разрешени.")
        if not any(c.isalnum() for c in value) or any(unicodedata.category(c) == "Cc" and c not in "\r\n\t" for c in value):
            raise ValueError("Невалиден текст.")
        return value


def load_engine():
    from bgmtts3 import TTS
    directory = Path(os.environ.get("MODEL_DIR", BASE / "model"))
    if not (directory / "stress_small.onnx").is_file():
        raise RuntimeError("Run python download.py before starting the API")
    if (directory / "REVISION").read_text().strip() != REVISION:
        raise RuntimeError("Unexpected model revision")
    return TTS(model_dir=str(directory), small=os.getenv("SMALL", "1") == "1")


def as_wav(audio):
    signal = np.asarray(audio, dtype=np.float32).reshape(-1)
    if not signal.size or not np.isfinite(signal).all():
        raise ValueError("Invalid generated signal")
    pcm = np.rint(np.clip(signal, -1.0, 1.0) * 32767).astype("<i2")
    output = io.BytesIO()
    with wave.open(output, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(24000)
        out.writeframes(pcm.tobytes())
    return output.getvalue()


def create_app(engine_factory=load_engine):
    lock = Lock()

    @asynccontextmanager
    async def lifespan(app):
        secret = os.environ.get("TTS_API_KEY", "")
        if len(secret) < 32 or not secret.isascii() or not secret.isprintable():
            raise RuntimeError("Set TTS_API_KEY to a random ASCII value of at least 32 characters")
        app.state.key = secret.encode()
        app.state.engine = engine_factory()
        yield
        app.state.engine = None

    service = FastAPI(title="Глас БГ • Частен API", version="1.0.0", lifespan=lifespan,
                      docs_url=None, redoc_url=None, openapi_url=None)

    async def authorize(key: Annotated[str | None, Depends(key_header)]):
        if not key or not secrets.compare_digest(key.encode(), service.state.key):
            raise HTTPException(401, "Липсва или е невалиден API ключът.")

    @service.get("/")
    def page():
        return FileResponse(BASE / "index.html", headers={"Cache-Control": "no-store",
            "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer"})

    @service.get("/health")
    async def health():
        return {"ready": service.state.engine is not None}

    @service.get("/v1/voices", dependencies=[Depends(authorize)])
    async def voices():
        return {"voices": [{"id": k, "name": v} for k, v in VOICES.items()]}

    @service.post("/v1/tts", dependencies=[Depends(authorize)])
    def synthesize(body: Speech):
        if not lock.acquire(blocking=False):
            raise HTTPException(429, "Моделът е зает.", headers={"Retry-After": "2"})
        try:
            audio = service.state.engine.synth(body.text, voice=body.voice, speed=body.speed, melody=body.melody)
            data = as_wav(audio)
        except Exception:
            raise HTTPException(500, "Синтезът е неуспешен.") from None
        finally:
            lock.release()
        return Response(data, media_type="audio/wav", headers={
            "X-Model-Revision": REVISION + ("-small" if os.getenv("SMALL", "1") == "1" else "-full"),
            "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
            "Content-Disposition": 'inline; filename="fortune.wav"'})

    return service


app = create_app()
