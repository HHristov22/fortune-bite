"""Liveness, readiness and scheduler endpoints. No account session required."""

import secrets
from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from config.settings import env
from domain.errors import ErrorKind, fail

router = APIRouter()
SUPPORTED_REVISIONS = {"0026"}


class Health(BaseModel):
    ok: bool


class Readiness(BaseModel):
    ready: bool


class ServiceStatus(BaseModel):
    database: bool
    mail: Literal["test", "configured", "unavailable"]


@router.get("/api/v1/health", response_model=Health)
def health():
    return {"ok": True}


@router.get("/api/v1/ready", response_model=Readiness)
def ready(request: Request):
    state = request.app.state
    if state.revision() not in SUPPORTED_REVISIONS or not state.configured(
        require_mail=False
    ):
        fail(ErrorKind.UNAVAILABLE, "not_ready", "Услугата не е готова.")
    return {"ready": True}


@router.get("/api/v1/status", response_model=ServiceStatus)
def status(request: Request):
    state = request.app.state
    mail = "unavailable"
    if state.configured():
        test = env.get("MAIL_BACKEND") == "mailpit" or (
            env.get("MAIL_BACKEND") == "resend"
            and "onboarding@resend.dev" in env.get("MAIL_FROM", "")
        )
        mail = "test" if test else "configured"
    return {"database": state.revision() in SUPPORTED_REVISIONS, "mail": mail}


def check_cron(request: Request, key="CRON_SECRET"):
    secret = env.get(key, "")
    if len(secret) < 32 or not secrets.compare_digest(
        request.headers.get("authorization", "").encode(), ("Bearer " + secret).encode()
    ):
        fail(ErrorKind.FORBIDDEN, "forbidden", "Нямаш достъп.")


@router.get("/api/v1/maintenance/audio-summer", include_in_schema=False)
@router.get("/api/v1/maintenance/audio-winter", include_in_schema=False)
def remove_expired_audio(request: Request):
    check_cron(request)
    return request.app.state.expire_audio()


@router.get("/api/v1/maintenance/audio-tick", include_in_schema=False)
def audio_tick(request: Request):
    check_cron(request, "AUDIO_TICK_SECRET")
    result = request.app.state.tick()
    return JSONResponse(result, status_code=503 if result.get("failed") else 200)


@router.get("/api/v1/maintenance", include_in_schema=False)
def maintenance(request: Request):
    check_cron(request)
    result = request.app.state.daily()
    return JSONResponse(result, status_code=503 if result.get("failed") else 200)
