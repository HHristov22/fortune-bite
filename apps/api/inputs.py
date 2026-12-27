"""Strict input values shared by creation, writing and moderation."""

import re
from typing import Annotated
from unicodedata import normalize
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from catalog import canonical
from core import fail
from occasion import AudioMode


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
    spoken_text: Text | None = None


class CatalogPick(Input):
    builtin_id: UUID


def validate_spoken(value):
    spoken = normalize("NFC", value)
    if re.search(r"\S{101}", spoken):
        fail(
            422,
            "invalid_spoken",
            "Всяка дума в текста за четене трябва да е до 100 знака.",
        )
    if re.search(r"[\[\]]", normalize("NFKC", spoken)) or not re.search(
        r"[а-яА-Яa-zA-Z0-9]", spoken
    ):
        fail(
            422,
            "invalid_spoken",
            "Текстът за четене трябва да съдържа букви или цифри и да е без квадратни скоби.",
        )


def manual_values(data: ManualFortune, audio_mode: AudioMode):
    if audio_mode == "text_only" and data.spoken_text:
        fail(
            422,
            "text_only",
            "Тази баница е без озвучаване. Добави само текста на късмета.",
        )
    spoken = data.spoken_text or data.display_text
    if audio_mode == "required" or data.spoken_text:
        validate_spoken(spoken)
    key = canonical(data.display_text)
    return {"display": data.display_text, "spoken": spoken, "key": key}
