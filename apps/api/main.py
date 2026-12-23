import json
import logging
import time
from uuid import uuid4

from fastapi import FastAPI, Depends, APIRouter
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError, IntegrityError
import auth
import groups
import events
import draws
from core import DB, User
from core import authenticate, engine, fail, local, env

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
    start = time.monotonic()
    try:
        response = await call_next(request)
    except Exception as exc:
        log.error(
            json.dumps(dict(request_id=request.state.rid, error=type(exc).__name__))
        )
        response = error(request, 500, "internal", "Възникна грешка. Опитай отново.")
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
        request, 409, "conflict", "Промяната е в конфликт със съществуващ запис."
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
        ) != "0001" or not all(
            len(env.get(k, "")) >= 32 for k in ("OTP_PEPPER", "INVITE_PEPPER")
        ):
            fail(503, "not_ready", "Услугата не е готова.")
    return {"ready": True}


api = APIRouter(prefix="/api/v1", dependencies=[Depends(authenticate)])
api.include_router(auth.router)
api.include_router(groups.router)
api.include_router(events.router)
api.include_router(draws.router)


@api.get("/voices")
def voices(db: DB, user: User):
    return (
        db.execute(
            text(
                "SELECT id,label,null AS sample_url FROM voices WHERE active ORDER BY id"
            )
        )
        .mappings()
        .all()
    )


app.include_router(api)
