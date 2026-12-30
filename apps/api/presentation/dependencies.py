"""HTTP identity, cookie and CSRF dependencies. The composition root supplies storage."""

import secrets
from typing import Annotated, Any

from fastapi import Depends, Request

from config.settings import local, origin, prefix
from domain.errors import ErrorKind, fail
from domain.identity import SessionUser
from domain.security import digest

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


async def get_db(request: Request):
    async with request.app.state.session(
        read_only=request.method in SAFE_METHODS
    ) as db:
        yield db


DB = Annotated[Any, Depends(get_db, scope="function")]


def session_user(request: Request, db: DB) -> SessionUser | None:
    return request.app.state.session_user(request.cookies.get(prefix + "session"), db)


def protect(request: Request) -> None:
    if request.method in SAFE_METHODS:
        return
    if (
        not origin
        or request.headers.get("origin") != origin
        or (not local and not origin.startswith("https://"))
    ):
        fail(ErrorKind.FORBIDDEN, "origin", "Заявката е отказана.")
    if request.cookies.get(prefix + "session"):
        user: SessionUser | None = request.state.user
        token = request.headers.get("x-csrf-token", "")
        if user and (
            not token
            or token != request.cookies.get(prefix + "csrf")
            or not secrets.compare_digest(user["csrf_digest"], digest(token))
        ):
            fail(ErrorKind.FORBIDDEN, "csrf", "Презареди страницата и опитай отново.")


def authenticate(request: Request, db: DB) -> None:
    if not request.app.state.configured(require_mail=False):
        fail(ErrorKind.UNAVAILABLE, "configuration", "Услугата не е готова.")
    request.state.user = session_user(request, db)
    protect(request)


def current_user(request: Request) -> SessionUser:
    user: SessionUser | None = request.state.user
    if not user:
        fail(ErrorKind.UNAUTHENTICATED, "unauthorized", "Влез в профила си.")
    # A legacy account may still read its data and update its profile.
    if (
        (not user["email"] or not user["gender"])
        and request.method not in SAFE_METHODS
        and request.url.path.removeprefix("/api/v1/").partition("/")[0]
        not in {"auth", "me"}
    ):
        fail(
            ErrorKind.FORBIDDEN,
            "profile_incomplete",
            "Попълни имейла и пола си в профила.",
        )
    return user


User = Annotated[SessionUser, Depends(current_user)]


def dispatch_after_commit(request: Request, db: DB):
    if not request.app.state.cloud:
        return

    # A missing recording may be requeued and committed even when playback
    # returns 503. Only committed work, never the URL, triggers a drain.
    def schedule():
        request.state.audio_queued = True

    request.app.state.after_queue_commit(db, schedule)
