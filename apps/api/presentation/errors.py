"""One public error contract for FastAPI, the generated client and runtime handlers."""

from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException

from domain.errors import DomainError, ErrorKind


class ErrorDetail(BaseModel):
    code: str
    message: str
    request_id: str
    version: int | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


def error(request: Request, status, code, message, *, version=None, headers=None):
    payload = ErrorResponse(
        error=ErrorDetail(
            code=code, message=message, request_id=request.state.rid, version=version
        )
    )
    return JSONResponse(
        payload.model_dump(exclude_none=True), status_code=status, headers=headers
    )


STATUS = {
    ErrorKind.UNAUTHENTICATED: 401,
    ErrorKind.FORBIDDEN: 403,
    ErrorKind.NOT_FOUND: 404,
    ErrorKind.CONFLICT: 409,
    ErrorKind.INVALID_INPUT: 422,
    ErrorKind.RATE_LIMITED: 429,
    ErrorKind.UNAVAILABLE: 503,
}


async def domain_error(request: Request, exc: DomainError):
    headers = {"Retry-After": str(exc.retry_after)} if exc.retry_after else None
    status = STATUS[exc.kind]
    if not hasattr(request.state, "rid"):
        # Standalone routers follow FastAPI's default detail envelope.
        return JSONResponse({"detail": exc.detail}, status_code=status, headers=headers)
    return error(
        request,
        status,
        exc.detail["code"],
        exc.detail["message"],
        version=exc.detail.get("version"),
        headers=headers,
    )


async def http_error(request, exc):
    detail = exc.detail if isinstance(exc.detail, dict) else {}
    return error(
        request,
        exc.status_code,
        detail.get("code", "http_error"),
        detail.get("message", "Заявката е отказана."),
        version=detail.get("version"),
        headers=exc.headers,
    )


async def validation(request, exc):
    return error(request, 422, "validation", "Провери въведените данни.")


async def conflict(request, exc):
    return error(
        request,
        409,
        "conflict",
        "Не успяхме да запазим промените. Обнови страницата и опитай отново.",
    )


async def unavailable(request, exc):
    return error(request, 503, "database", "Услугата временно е недостъпна.")


type ErrorHandlers = dict[
    int | type[Exception], Callable[[Request, Any], Coroutine[Any, Any, Response]]
]

HANDLERS: ErrorHandlers = {
    HTTPException: http_error,
    RequestValidationError: validation,
    DomainError: domain_error,
}
