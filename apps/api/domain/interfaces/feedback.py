from typing import NamedTuple, Protocol
from uuid import UUID


class Submission(NamedTuple):
    fingerprint: bytes
    reference: str


class FeedbackOutbox(Protocol):
    def previous(self, key: bytes) -> Submission | None: ...
    def reserve(self, user_id: UUID, maximum: int, seconds: int) -> None: ...
    def enqueue(
        self, key: bytes, fingerprint: bytes, reference: str, deliveries: list
    ) -> None: ...
