import json
import logging
import secrets
import time
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import text
from starlette.background import BackgroundTask

import audio
import audio_lifecycle
import auth
import draws
import events
import feedback
import groups
import housekeeping
from audio_queue import after_queue_commit, mark_queued
from core import (
    DB,
    User,
    authenticate,
    cloud,
    configured,
    consume_limit,
    engine,
    env,
    fail,
    local,
)
from http_errors import HANDLERS, ErrorResponse, error

SUPPORTED_REVISIONS = {"0025"}

app = FastAPI(
    title="FortuneBite",
    version="1.0",
    docs_url="/api/docs" if local else None,
    openapi_url="/api/openapi.json" if local else None,
    redoc_url=None,
    responses={"default": {"model": ErrorResponse}},
    exception_handlers=HANDLERS,
)
log = logging.getLogger("uvicorn.error")


@app.middleware("http")
async def observe(request, call_next):
    request.state.rid = uuid4().hex
    start = time.monotonic()
    try:
        if feedback.oversized(request):
            response = error(request, 413, "feedback_size", "Отзивът е твърде дълъг.")
        else:
            response = await call_next(request)
    except Exception as exc:
        log.error(
            json.dumps(dict(request_id=request.state.rid, error=type(exc).__name__))
        )
        response = error(request, 500, "internal", "Възникна грешка. Опитай отново.")
    if getattr(request.state, "audio_queued", False):
        response.background = BackgroundTask(housekeeping.drain)
    response.headers.update(
        {
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "X-Request-ID": request.state.rid,
            "Referrer-Policy": "no-referrer",
        }
    )
    log.info(
        json.dumps(
            dict(
                request_id=request.state.rid,
                route=getattr(request.scope.get("route"), "path", "unknown"),
                status=response.status_code,
                ms=round(1000 * (time.monotonic() - start), 1),
            )
        )
    )
    return response


class Health(BaseModel):
    ok: bool


class Readiness(BaseModel):
    ready: bool


class ServiceStatus(BaseModel):
    database: bool
    mail: Literal["test", "configured", "unavailable"]


class Processing(BaseModel):
    scheduled: bool


@app.get("/api/v1/health", response_model=Health)
def health():
    return {"ok": True}


@app.get("/api/v1/ready", response_model=Readiness)
def ready():
    with engine.connect() as conn:
        if conn.scalar(
            text("SELECT version_num FROM alembic_version")
        ) not in SUPPORTED_REVISIONS or not configured(require_mail=False):
            fail(503, "not_ready", "Услугата не е готова.")
    return {"ready": True}


@app.get("/api/v1/status", response_model=ServiceStatus)
def status():
    with engine.connect() as conn:
        return {
            "database": conn.scalar(text("select version_num from alembic_version"))
            in SUPPORTED_REVISIONS,
            "mail": "unavailable"
            if not configured()
            else (
                "test"
                if env.get("MAIL_BACKEND") == "mailpit"
                or (
                    env.get("MAIL_BACKEND") == "resend"
                    and "onboarding@resend.dev" in env.get("MAIL_FROM", "")
                )
                else "configured"
            ),
        }


def check_cron(request: Request, key="CRON_SECRET"):
    secret = env.get(key, "")
    if len(secret) < 32 or not secrets.compare_digest(
        request.headers.get("authorization", "").encode(), ("Bearer " + secret).encode()
    ):
        fail(403, "forbidden", "Нямаш достъп.")


@app.get("/api/v1/maintenance/audio-summer", include_in_schema=False)
@app.get("/api/v1/maintenance/audio-winter", include_in_schema=False)
def remove_expired_audio(request: Request):
    check_cron(request)
    with housekeeping.lease("expire-recordings") as acquired:
        if not acquired:
            return {"busy": True}
        return {
            "deleted": audio_lifecycle.expire_recordings(),
            "remaining": housekeeping.queue_metrics(),
        }


@app.get("/api/v1/maintenance/audio-tick", include_in_schema=False)
def audio_tick(request: Request):
    check_cron(request, "AUDIO_TICK_SECRET")
    result = housekeeping.audio_tick()
    feedback.drain()
    return JSONResponse(result, status_code=503 if result.get("failed") else 200)


@app.get("/api/v1/maintenance", include_in_schema=False)
def maintenance(request: Request):
    check_cron(request)
    result = housekeeping.daily()
    return JSONResponse(result, status_code=503 if result.get("failed") else 200)


def dispatch_after_commit(request: Request, db: DB):
    if not cloud:
        return

    # A missing recording may be requeued and committed even when playback
    # returns 503. Only committed work, never the URL, triggers a drain.
    def schedule():
        request.state.audio_queued = True

    after_queue_commit(db, schedule)


api = APIRouter(
    prefix="/api/v1",
    dependencies=[Depends(authenticate), Depends(dispatch_after_commit)],
    responses={409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)


@api.post("/events/{e}/process", status_code=202, response_model=Processing)
def process_audio(e: UUID, db: DB, user: User):
    audio.audio_member(db, e, user, lock=True)
    consume_limit(db, "audio-kick:" + str(user["id"]), 30, 60)
    mark_queued(db)
    return {"scheduled": cloud}


api.include_router(auth.router)
api.include_router(feedback.router)
api.include_router(groups.router)
api.include_router(events.router)
api.include_router(draws.router)
api.include_router(audio.router)
app.include_router(api)
