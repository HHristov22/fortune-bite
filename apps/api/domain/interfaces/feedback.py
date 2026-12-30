from typing import Literal, NamedTuple, NotRequired, Protocol, TypedDict
from uuid import UUID

from domain.entities.feedback import FeedbackKind, ProblemArea


class FeedbackAuthor(TypedDict):
    id: UUID
    email: str | None
    email_verified: bool


class OwnerPayload(TypedDict):
    kind: FeedbackKind
    message: str
    rating: NotRequired[int]
    area: NotRequired[ProblemArea]


class ConfirmationPayload(TypedDict):
    kind: FeedbackKind


type Delivery = (
    tuple[Literal["owner"], str, OwnerPayload]
    | tuple[Literal["sender"], str, ConfirmationPayload]
)


class Submission(NamedTuple):
    fingerprint: bytes
    reference: str


class FeedbackOutbox(Protocol):
    def previous(self, key: bytes) -> Submission | None: ...
    def reserve(self, user_id: UUID, maximum: int, seconds: int) -> None: ...
    def enqueue(
        self, key: bytes, fingerprint: bytes, reference: str, deliveries: list[Delivery]
    ) -> None: ...
