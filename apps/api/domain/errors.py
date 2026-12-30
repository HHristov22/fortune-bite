"""Application failures. The HTTP boundary converts these to public error documents."""

from enum import Enum, auto
from typing import NoReturn, NotRequired, TypedDict


class ErrorKind(Enum):
    UNAUTHENTICATED = auto()
    FORBIDDEN = auto()
    NOT_FOUND = auto()
    CONFLICT = auto()
    INVALID_INPUT = auto()
    RATE_LIMITED = auto()
    UNAVAILABLE = auto()


class FailureDetail(TypedDict):
    code: str
    message: str
    version: NotRequired[int]


class DomainError(Exception):
    def __init__(
        self, kind: ErrorKind, detail: FailureDetail, *, retry_after: int | None = None
    ) -> None:
        super().__init__(detail["code"])
        self.kind = kind
        self.detail = detail
        self.retry_after = retry_after


def fail(kind: ErrorKind, code: str, message: str) -> NoReturn:
    raise DomainError(kind, {"code": code, "message": message})


def conflict(message: str, code: str = "invalid_state") -> NoReturn:
    fail(ErrorKind.CONFLICT, code, message)


def stale(version: int) -> NoReturn:
    raise DomainError(
        ErrorKind.CONFLICT,
        {
            "code": "version_conflict",
            "version": version,
            "message": "Има промени. Обнови страницата и опитай отново.",
        },
    )
