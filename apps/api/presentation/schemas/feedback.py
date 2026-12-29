"""HTTP contract for a feedback submission and its receipt."""

from typing import Self
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from domain.entities.feedback import (
    MAX_MESSAGE_LENGTH,
    MAX_RATING,
    MIN_RATING,
    Feedback,
    FeedbackKind,
    ProblemArea,
)
from presentation.schemas.inputs import Input


class FeedbackInput(Input):
    request_id: UUID
    kind: FeedbackKind
    message: str = Field(default="", max_length=MAX_MESSAGE_LENGTH)
    rating: int | None = Field(default=None, strict=True, ge=MIN_RATING, le=MAX_RATING)
    area: ProblemArea | None = Field(
        default=None, description="Required for problems. Omit for opinions and ideas."
    )

    @model_validator(mode="after")
    def check_fields(self) -> Self:
        self.to_domain()
        return self

    def to_domain(self) -> Feedback:
        # Only the wire representation distinguishes missing keys from null.
        if self.kind != "opinion" and "rating" in self.model_fields_set:
            raise ValueError("Unexpected rating")
        if self.kind != "problem" and "area" in self.model_fields_set:
            raise ValueError("Unexpected area")
        return Feedback(
            request_id=self.request_id,
            kind=self.kind,
            message=self.message,
            rating=self.rating,
            area=self.area,
        )


class Receipt(BaseModel):
    reference: str
