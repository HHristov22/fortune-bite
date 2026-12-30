"""Argon2 credentials and keyed digests for account challenges."""

import hmac
import secrets
from uuid import UUID

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from config.settings import env

hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
dummy_hash = hasher.hash(secrets.token_urlsafe(32))


def verify(stored: str | None, password: str) -> bool:
    # Keep one full password check even for an unknown account.
    try:
        return hasher.verify(stored or dummy_hash, password) and bool(stored)
    except VerifyMismatchError:
        return False


def hash(password: str) -> str:
    return hasher.hash(password)


def sign(cid: UUID, code: str, purpose: str) -> bytes:
    return hmac.digest(
        env["OTP_PEPPER"].encode(), f"{cid}:{purpose}:{code}".encode(), "sha256"
    )


def signup_binding(email: str) -> bytes:
    return hmac.digest(env["OTP_PEPPER"].encode(), f"signup:{email}".encode(), "sha256")
