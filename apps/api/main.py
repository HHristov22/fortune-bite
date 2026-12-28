import json
import logging
import secrets
import time
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from starlette.background import BackgroundTask
from starlette.exceptions import HTTPException

import audio
import audio_lifecycle
import auth
import draws
import events
import feedback
import groups
import housekeeping
from core import (
    DB,
    User,
    authenticate,
    cloud,
    configured,
    engine,
    env,
    fail,
    limit,
    local,
)

SUPPORTED_REVISIONS = {"0025"}

app = FastAPI(
    title="FortuneBite",
    version="1.0",
    docs_url="/api/docs" if local else None,
    openapi_url="/api/openapi.json" if local else None,
    redoc_url=None,
)
log = logging.getLogger("uvicorn.error")


def error(request, status, code, message, headers=None):
    return JSONResponse(
        {"error": {"code": code, "message": message, "request_id": request.state.rid}},
        status_code=status,
        headers=headers,
    )


@app.middleware("http")
async def observe(request, call_next):
    request.state.rid = uuid4().hex
    if request.url.path.rstrip("/") == "/api/v1/feedback" and request.method == "POST":
        size = request.headers.get("content-length", "")
        if (
            not size.isdecimal()
            or len(size) > 5
            or int(size) > 16384
            or "transfer-encoding" in request.headers
        ):
            return error(request, 413, "feedback_size", "Отзивът е твърде дълъг.")
    start = time.monotonic()
    try:
        response = await call_next(request)
    except Exception as exc:
        log.error(
            json.dumps(dict(request_id=request.state.rid, error=type(exc).__name__))
        )
        response = error(request, 500, "internal", "Възникна грешка. Опитай отново.")
    if cloud and (
        getattr(request.state, "repair_audio", False)
        or (
            request.method in ("POST", "PATCH")
            and response.status_code < 300
            and request.url.path.startswith("/api/v1/events/")
            and (
                "/fortunes/" in request.url.path
                or request.url.path.endswith(
                    (
                        "/prepare",
                        "/fortunes",
                        "/fill-builtin",
                        "/retry",
                        "/process",
                        "/approve",
                    )
                )
            )
        )
    ):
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


@app.exception_handler(HTTPException)
async def http_error(request, exc):
    detail = (
        exc.detail
        if isinstance(exc.detail, dict)
        else {"code": "http_error", "message": "Заявката е отказана."}
    )
    return JSONResponse(
        {"error": {**detail, "request_id": request.state.rid}},
        status_code=exc.status_code,
        headers=exc.headers,
    )


@app.exception_handler(RequestValidationError)
async def validation(request, exc):
    return error(request, 422, "validation", "Провери въведените данни.")


@app.exception_handler(IntegrityError)
async def conflict(request, exc):
    return error(
        request,
        409,
        "conflict",
        "Не успяхме да запазим промените. Обнови страницата и опитай отново.",
    )


@app.exception_handler(SQLAlchemyError)
async def unavailable(request, exc):
    return error(request, 503, "database", "Услугата временно е недостъпна.")


@app.get("/api/v1/health")
def health():
    return {"ok": True}


@app.get("/api/v1/ready")
def ready():
    with engine.connect() as conn:
        if conn.scalar(
            text("SELECT version_num FROM alembic_version")
        ) not in SUPPORTED_REVISIONS or not configured(require_mail=False):
            fail(503, "not_ready", "Услугата не е готова.")
    return {"ready": True}


@app.get("/api/v1/status")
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


api = APIRouter(prefix="/api/v1", dependencies=[Depends(authenticate)])


@api.post("/events/{e}/process", status_code=202)
def process_audio(e: UUID, db: DB, user: User):
    audio.audio_member(db, e, user, lock=True)
    limit(db, "audio-kick:" + str(user["id"]), 30, 60)
    return {"scheduled": cloud}


api.include_router(auth.router)
api.include_router(feedback.router)
api.include_router(groups.router)
api.include_router(events.router)
api.include_router(draws.router)


api.include_router(audio.router)
app.include_router(api)
