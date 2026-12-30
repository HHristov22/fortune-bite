"""Typed rows for the two phases of a feedback delivery."""

from datetime import datetime
from typing import Literal, NotRequired, TypedDict

from domain.entities.feedback import FeedbackKind
from domain.interfaces.feedback import OwnerPayload

type Audience = Literal["owner", "sender"]


class DueDelivery(TypedDict):
    submission: bytes
    audience: Audience
    attempts: int
    state: Literal["pending", "sending"]
    backend: Literal["mailpit", "gmail", "resend"]
    expired: bool


class _Sending(TypedDict):
    submission: bytes
    attempts: int
    state: Literal["sending"]
    reference: str
    recipient: str
    created_at: datetime


class OwnerDelivery(_Sending):
    audience: Literal["owner"]
    payload: OwnerPayload


class _SavedConfirmation(TypedDict):
    # Confirmations queued before category-specific greetings can be empty.
    kind: NotRequired[FeedbackKind]


class SenderDelivery(_Sending):
    audience: Literal["sender"]
    payload: _SavedConfirmation


type ClaimedDelivery = OwnerDelivery | SenderDelivery
