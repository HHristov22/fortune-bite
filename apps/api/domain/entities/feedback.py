"""Validated feedback accepted from any presentation adapter."""

from dataclasses import dataclass
from typing import Literal, get_args
from uuid import UUID

from domain.text import trim_padding

FeedbackKind = Literal["opinion", "idea", "problem"]
ProblemArea = Literal[
    "login", "table", "invite", "add", "draw", "voice", "profile", "other"
]
MAX_MESSAGE_LENGTH = 800
MIN_RATING = 1
MAX_RATING = 5


@dataclass(frozen=True, slots=True, repr=False)
class Feedback:
    request_id: UUID
    kind: FeedbackKind
    message: str = ""
    rating: int | None = None
    area: ProblemArea | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.request_id, UUID):
            raise ValueError("Invalid request identifier")
        if self.kind not in get_args(FeedbackKind):
            raise ValueError("Unknown feedback kind")
        if not isinstance(self.message, str) or "\x00" in self.message:
            raise ValueError("Invalid message")
        message = trim_padding(self.message)
        if len(message) > MAX_MESSAGE_LENGTH:
            raise ValueError("Message too long")
        if self.rating is not None:
            if self.kind != "opinion":
                raise ValueError("Unexpected rating")
            if (
                type(self.rating) is not int
                or not MIN_RATING <= self.rating <= MAX_RATING
            ):
                raise ValueError("Invalid rating")
        if self.kind == "problem":
            if self.area not in get_args(ProblemArea):
                raise ValueError("Invalid problem area")
        elif self.area is not None:
            raise ValueError("Unexpected area")
        if not message and self.rating is None:
            raise ValueError("Empty feedback")
        object.__setattr__(self, "message", message)
