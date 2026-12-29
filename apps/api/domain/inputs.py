"""Strict input values shared by creation, writing and moderation."""

import re
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

from domain.catalog import canonical
from domain.errors import ErrorKind, fail
from domain.occasion import AudioMode
from domain.speech_text import prepare_speech


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @model_validator(mode="after")
    def no_nul(self):
        if any(isinstance(v, str) and "\x00" in v for v in vars(self).values()):
            raise ValueError("Invalid character")
        return self


Text = Annotated[str, Field(min_length=1, max_length=400)]


class ManualFortune(Input):
    display_text: Text


def validate_spoken(value):
    spoken = prepare_speech(value)
    if re.search(r"\S{101}", spoken):
        fail(
            ErrorKind.INVALID_INPUT,
            "invalid_spoken",
            "Всяка дума в късмета може да е до 100 знака.",
        )
    if not re.search(r"[а-яА-Яa-zA-Z0-9]", spoken):
        fail(
            ErrorKind.INVALID_INPUT,
            "invalid_spoken",
            "Добави букви или цифри в късмета, за да го озвучим.",
        )


def manual_values(data: ManualFortune, audio_mode: AudioMode):
    if audio_mode == "required":
        validate_spoken(data.display_text)
    return {
        "display": data.display_text,
        "spoken": None,
        "key": canonical(data.display_text),
    }
