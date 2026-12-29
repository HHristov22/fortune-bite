from typing import Literal, NamedTuple, Protocol
from uuid import UUID

type Delivery = tuple[Literal["owner", "sender"], str, dict[str, object]]


class Submission(NamedTuple):
    fingerprint: bytes
    reference: str


class FeedbackOutbox(Protocol):
    def previous(self, key: bytes) -> Submission | None: ...
    def reserve(self, user_id: UUID, maximum: int, seconds: int) -> None: ...
    def enqueue(
        self, key: bytes, fingerprint: bytes, reference: str, deliveries: list[Delivery]
    ) -> None: ...
