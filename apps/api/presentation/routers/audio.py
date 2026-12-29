import re
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response

from domain.errors import ErrorKind, fail
from domain.services.audio import AudioService
from presentation.dependencies import DB, User
from presentation.schemas.audio import (
    Item,
    Preparation,
    Processing,
    Retry,
    RetryResult,
    Voice,
)

router = APIRouter()
processing = APIRouter()

_BINARY = {"audio/mpeg": {"schema": {"type": "string", "format": "binary"}}}
_RANGE = {"Content-Range": {"schema": {"type": "string"}}}
AUDIO_RESPONSES: dict[int | str, dict[str, Any]] = {
    200: {"description": "Complete recording", "content": _BINARY},
    206: {"description": "Requested byte range", "headers": _RANGE, "content": _BINARY},
    416: {"description": "Byte range not satisfiable", "headers": _RANGE},
}


def service(request: Request, db: DB):
    return request.app.state.audio(db)


Audio = Annotated[AudioService, Depends(service)]


@processing.post("/events/{e}/process", status_code=202, response_model=Processing)
def process_audio(e: UUID, audio: Audio, user: User, request: Request):
    audio.schedule(e, user["id"])
    return {"scheduled": request.app.state.cloud}


def serve(request, store, key, missing=None):
    try:
        total = store.size(key)
        headers = {
            "Accept-Ranges": "bytes",
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        }
        start, end = 0, total - 1
        span = request.headers.get("Range")
        if span is not None:
            match = re.fullmatch(r"bytes=([0-9]{0,15})-([0-9]{0,15})", span)
            if not match or not any(match.groups()):
                return Response(
                    status_code=416, headers={"Content-Range": f"bytes */{total}"}
                )
            left, right = match.groups()
            if left:
                start = int(left)
                if right:
                    end = min(end, int(right))
            else:
                start = max(0, total - int(right))
            if start > end:
                return Response(
                    status_code=416, headers={"Content-Range": f"bytes */{total}"}
                )
            headers["Content-Range"] = f"bytes {start}-{end}/{total}"
        data = store.read(key, start, end)
        return Response(
            data,
            206 if span else 200,
            headers=headers,
            media_type=store.media_type(key),
        )
    except FileNotFoundError:
        if missing:
            missing()
    except OSError:
        pass
    fail(ErrorKind.UNAVAILABLE, "audio_unavailable", "Записът временно не е достъпен.")


@router.get("/voices")
def voices(audio: Audio, user: User) -> list[Voice]:
    return [
        Voice(
            id=v,
            label=label,
            sample_url=f"/api/v1/voices/{v}/sample" if available else None,
        )
        for v, label, available in audio.voices()
    ]


@router.get("/voices/{v}/sample", response_class=Response, responses=AUDIO_RESPONSES)
def sample(v: str, request: Request, audio: Audio, user: User):
    return serve(request, audio.recordings, audio.sample(v))


@router.get("/events/{e}/preparation")
def preparation(e: UUID, audio: Audio, user: User) -> Preparation:
    event, rows = audio.preparation(e, user["id"])
    items = [
        Item(
            fortune_id=f,
            status=status,
            error_code=error,
            preview_url=f"/api/v1/events/{e}/fortunes/{f}/preview" if preview else None,
        )
        for f, status, error, preview in rows
    ]
    return Preparation(
        version=event["version"],
        status=event["status"],
        total=len(items),
        ready=sum(i.status == "ready" for i in items),
        failed=sum(i.status in ("failed", "missing") for i in items),
        items=items,
    )


@router.post("/events/{e}/fortunes/{f}/retry", status_code=202)
def retry(e: UUID, f: UUID, audio: Audio, user: User, body: Retry) -> RetryResult:
    audio.retry(e, f, user["id"])
    return RetryResult(status="queued")


@router.get(
    "/events/{e}/fortunes/{f}/preview",
    response_class=Response,
    responses=AUDIO_RESPONSES,
)
def preview(e: UUID, f: UUID, request: Request, audio: Audio, user: User):
    return serve(request, audio.recordings, *audio.preview(e, f, user["id"]))


@router.get("/events/{e}/me/audio", response_class=Response, responses=AUDIO_RESPONSES)
def mine(
    e: UUID, request: Request, audio: Audio, user: User, draw_id: UUID | None = None
):
    return serve(request, audio.recordings, *audio.mine(e, user["id"], draw_id))
