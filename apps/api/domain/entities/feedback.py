from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator

from domain.inputs import Input


class FeedbackInput(Input):
    request_id: UUID
    kind: Literal["opinion", "idea", "problem"]
    message: str = Field(default="", max_length=800)
    rating: int | None = Field(default=None, strict=True, ge=1, le=5)
    area: (
        Literal["login", "table", "invite", "add", "draw", "voice", "profile", "other"]
        | None
    ) = Field(
        default=None, description="Required for problems. Omit for opinions and ideas."
    )

    @model_validator(mode="after")
    def check_fields(self):
        if self.kind != "opinion" and "rating" in self.model_fields_set:
            raise ValueError("Unexpected rating")
        if self.kind == "problem" and self.area is None:
            raise ValueError("Missing problem area")
        if self.kind != "problem" and "area" in self.model_fields_set:
            raise ValueError("Unexpected area")
        if not self.message and self.rating is None:
            raise ValueError("Empty feedback")
        return self
