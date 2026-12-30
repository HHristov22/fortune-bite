"""The public account request and response contract."""

from typing import Literal
from uuid import UUID

from email_validator import EmailNotValidError, validate_email
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from config.settings import local
from domain.username import MAX_NAME_LENGTH, normalize_name


def normalize_email(value: str) -> str:
    try:
        return validate_email(
            value.strip().lower(),
            check_deliverability=False,
            test_environment=local,
            allow_smtputf8=False,
        ).normalized
    except EmailNotValidError as exc:
        raise ValueError("email") from exc


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Avatar(Input):
    avatar_id: int = Field(strict=True, ge=1, le=20)


class Names(Input):
    first_name: str = Field(max_length=MAX_NAME_LENGTH)
    middle_name: str = Field(max_length=MAX_NAME_LENGTH)
    last_name: str = Field(max_length=MAX_NAME_LENGTH)

    @field_validator("first_name", "middle_name", "last_name")
    @classmethod
    def clean(cls, v):
        return normalize_name(v)


class Address(Input):
    email: str = Field(max_length=254)

    @field_validator("email")
    @classmethod
    def clean_email(cls, v):
        return normalize_email(v)


class Password(Input):
    password: SecretStr = Field(min_length=8)


class Details(Address):
    gender: Literal["male", "female"]


class Signup(Names, Avatar, Details):
    pass


class Login(Password):
    identifier: str = Field(min_length=1, max_length=254)


class Confirmation(Input):
    challenge_id: UUID
    code: str = Field(pattern=r"^[0-9]{6}$")


class Register(Signup, Confirmation, Password):
    pass


class Verify(Confirmation, Password):
    pass


class RecoveryKey(BaseModel):
    recovery_key: str


class Recover(Login):
    recovery_key: SecretStr = Field(min_length=1, max_length=128)


class Challenge(BaseModel):
    challenge_id: UUID
    expires_in: int = 600
    retry_after: int = 60


class SignupChallenge(Challenge):
    test_mail: bool


class Identity(BaseModel):
    username: str


class Profile(Identity):
    avatar_id: int = Field(ge=1, le=20)
    id: UUID
    first_name: str
    middle_name: str
    last_name: str
    email: str | None
    email_verified: bool
    has_recovery_key: bool
    gender: Literal["male", "female"] | None


class ReleaseAddress(Confirmation, Address):
    pass


class EditProfile(Details, Password):
    pass
