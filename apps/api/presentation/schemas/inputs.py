"""HTTP input constraints shared by tables, events and feedback."""

import re
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

from domain.voice_selection import VOICE_ID_PATTERN

Voice = Annotated[str, Field(pattern=VOICE_ID_PATTERN)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @model_validator(mode="after")
    def no_nul(self):
        if any(isinstance(v, str) and "\x00" in v for v in vars(self).values()):
            raise ValueError("Invalid character")
        return self


def calendar_day(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value
    ):
        raise ValueError("Избери дата от календара.")
    return value
