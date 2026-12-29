"""One public error contract for FastAPI, the generated client and runtime handlers."""

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from starlette.exceptions import HTTPException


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


HANDLERS = {
    HTTPException: http_error,
    RequestValidationError: validation,
    IntegrityError: conflict,
    SQLAlchemyError: unavailable,
}
