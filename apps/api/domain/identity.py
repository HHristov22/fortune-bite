"""Values crossing the boundary of the account use cases."""

from dataclasses import dataclass, field
from typing import Literal, NoReturn
from uuid import UUID

from email_validator import EmailNotValidError, validate_email

from domain.errors import ErrorKind, fail


@dataclass(frozen=True)
class SignupDetails:
    first_name: str
    middle_name: str
    last_name: str
    avatar_id: int
    gender: str
    email: str


@dataclass(frozen=True)
class Membership:
    id: UUID
    owner: bool
    archived: bool


@dataclass(frozen=True)
class SessionGrant:
    username: str
    token: str = field(repr=False)
    csrf: str = field(repr=False)


@dataclass(frozen=True, repr=False)
class CodeMail:
    challenge_id: UUID
    email: str
    code: str
    purpose: Literal["register", "reset", "confirm", "release"]
    recipient: tuple[str, int] | None = None


@dataclass(frozen=True)
class IssuedCode:
    challenge_id: UUID
    mail: CodeMail | None = field(default=None, repr=False)


class EmailTaken(Exception):
    """The unique address was claimed concurrently."""


def normalize_email(value: str, *, test_environment: bool) -> str:
    try:
        return validate_email(
            value.strip().lower(),
            check_deliverability=False,
            test_environment=test_environment,
            allow_smtputf8=False,
        ).normalized
    except EmailNotValidError as exc:
        raise ValueError("email") from exc


def email_taken() -> NoReturn:
    fail(
        ErrorKind.CONFLICT,
        "email",
        "Този имейл вече се използва. Влез в профила си или избери друг имейл.",
    )
