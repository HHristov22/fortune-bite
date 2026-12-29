"""HTTP account routes and cookie lifecycle."""

import secrets
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response

from config.settings import env, local, prefix
from domain.identity import IssuedCode, SessionGrant, SessionUser, SignupDetails
from domain.policies.sessions import IDLE_SECONDS
from domain.services.auth import AuthService
from presentation.dependencies import DB, User
from presentation.schemas.auth import (
    Address,
    Avatar,
    Challenge,
    Confirmation,
    EditProfile,
    Identity,
    Login,
    Password,
    Profile,
    Recover,
    RecoveryKey,
    Register,
    ReleaseAddress,
    Signup,
    SignupChallenge,
    Verify,
)

router = APIRouter()


def services(request: Request, db: DB) -> AuthService:
    return request.app.state.auth(db)


Auth = Annotated[AuthService, Depends(services)]


def ip(request: Request) -> str:
    if env.get("VERCEL"):
        return request.headers.get("x-vercel-forwarded-for", "unknown").split(",")[0]
    return request.client.host if request.client else "unknown"


def previous(request: Request) -> UUID | None:
    user: SessionUser | None = request.state.user
    return user["session_id"] if user else None


def cookies(response: Response, token: str, csrf: str) -> None:
    for key, value in (("session", token), ("csrf", csrf)):
        response.set_cookie(
            prefix + key,
            value,
            max_age=IDLE_SECONDS,
            secure=not local,
            httponly=key == "session",
            samesite="lax",
        )


def clear_cookies(response: Response) -> None:
    for name in ("session", "csrf"):
        response.delete_cookie(
            prefix + name, secure=not local, httponly=name == "session"
        )


def accept(response: Response, grant: SessionGrant) -> Identity:
    cookies(response, grant.token, grant.csrf)
    return Identity(username=grant.username)


def challenge(
    result: IssuedCode, auth: AuthService, background: BackgroundTasks
) -> Challenge:
    if result.mail:
        background.add_task(auth.codes.delivery.deliver, result.mail)
    return Challenge(challenge_id=result.challenge_id)


def details(data: Signup) -> SignupDetails:
    return SignupDetails(**data.model_dump(include=set(Signup.model_fields)))


@router.post("/auth/reset/start", status_code=202)
def reset_start(
    data: Address, request: Request, auth: Auth, background: BackgroundTasks
) -> Challenge:
    return challenge(auth.codes.start_reset(data.email, ip(request)), auth, background)


@router.post("/auth/reset/verify")
def reset_verify(
    data: Verify, request: Request, response: Response, auth: Auth
) -> Identity:
    grant = auth.credentials.reset(
        data.challenge_id,
        data.code,
        data.password.get_secret_value(),
        ip(request),
        previous(request),
    )
    return accept(response, grant)


@router.post("/me/email/start", status_code=202)
def request_confirmation(
    data: Password, user: User, auth: Auth, background: BackgroundTasks
) -> Challenge:
    issued = auth.profiles.request_confirmation(
        user["id"], user["email"], data.password.get_secret_value()
    )
    return challenge(issued, auth, background)


@router.post("/me/email/verify")
def confirm_address(data: Confirmation, user: User, auth: Auth) -> Profile:
    account = auth.profiles.confirm(user["id"], data.challenge_id, data.code)
    return Profile.model_validate(account, from_attributes=True)


@router.post("/auth/email-release/start", status_code=202)
def release_start(
    data: Address,
    request: Request,
    response: Response,
    auth: Auth,
    background: BackgroundTasks,
) -> Challenge:
    nonce = secrets.token_urlsafe(32)
    issued = auth.codes.start_release(data.email, ip(request), nonce)
    response.set_cookie(
        prefix + "release",
        nonce,
        max_age=600,
        secure=not local,
        httponly=True,
        samesite="strict",
    )
    return challenge(issued, auth, background)


@router.post("/auth/email-release/verify", status_code=204)
def release_verify(
    data: ReleaseAddress, request: Request, response: Response, auth: Auth
):
    auth.codes.release(
        data.challenge_id,
        data.code,
        data.email,
        request.cookies.get(prefix + "release"),
        ip(request),
    )
    response.delete_cookie(
        prefix + "release", secure=not local, httponly=True, samesite="strict"
    )


@router.post("/auth/register/start", status_code=202)
def register_start(data: Signup, request: Request, auth: Auth) -> SignupChallenge:
    cid = auth.registration.start(details(data), ip(request))
    return SignupChallenge(
        challenge_id=cid, test_mail=local and env.get("MAIL_BACKEND") == "mailpit"
    )


@router.post("/auth/register", status_code=201)
def register(
    data: Register, request: Request, response: Response, auth: Auth
) -> Identity:
    grant = auth.registration.register(
        details(data),
        data.challenge_id,
        data.code,
        data.password.get_secret_value(),
        ip(request),
        previous(request),
    )
    return accept(response, grant)


@router.post("/auth/login")
def login(data: Login, request: Request, response: Response, auth: Auth) -> Identity:
    grant = auth.credentials.login(
        data.identifier,
        data.password.get_secret_value(),
        ip(request),
        previous(request),
    )
    return accept(response, grant)


@router.patch("/me/profile")
def edit_profile(data: EditProfile, user: User, auth: Auth) -> Profile:
    account = auth.profiles.edit(
        user["id"], data.password.get_secret_value(), data.email, data.gender
    )
    return Profile.model_validate(account, from_attributes=True)


@router.post("/me/recovery-key")
def new_recovery_key(data: Password, user: User, auth: Auth) -> RecoveryKey:
    key = auth.profiles.recovery_key(user["id"], data.password.get_secret_value())
    return RecoveryKey(recovery_key=key)


@router.post("/auth/recover")
def recover(
    data: Recover, request: Request, response: Response, auth: Auth
) -> Identity:
    grant = auth.credentials.recover(
        data.identifier,
        data.recovery_key.get_secret_value(),
        data.password.get_secret_value(),
        ip(request),
        previous(request),
    )
    return accept(response, grant)


@router.post("/auth/activity", status_code=204)
def activity(request: Request, response: Response, user: User, auth: Auth):
    auth.sessions.activity(user["session_id"])
    cookies(
        response, request.cookies[prefix + "session"], request.cookies[prefix + "csrf"]
    )


@router.get("/me")
def profile(user: User) -> Profile:
    return Profile.model_validate(user)


@router.patch("/me/avatar")
def change_avatar(data: Avatar, user: User, auth: Auth) -> Profile:
    return Profile.model_validate(auth.profiles.avatar(user["id"], data.avatar_id))


@router.post("/auth/logout", status_code=204)
def logout(user: User, auth: Auth, response: Response):
    auth.sessions.logout(user["session_id"])
    clear_cookies(response)


@router.post("/auth/logout-all", status_code=204)
def logout_all(user: User, auth: Auth, response: Response):
    auth.sessions.logout_all(user["id"])
    clear_cookies(response)


@router.delete("/me", status_code=204)
def delete_account(data: Password, user: User, auth: Auth, response: Response):
    auth.profiles.delete(user["id"], data.password.get_secret_value())
    clear_cookies(response)
