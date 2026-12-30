"""Text constraints shared by manual submission and moderation."""

import re
from dataclasses import dataclass
from typing import TypedDict

from domain.catalog import canonical
from domain.errors import ErrorKind, fail
from domain.occasion import AudioMode
from domain.speech_text import prepare_speech
from domain.text import trim_padding

MAX_DISPLAY_LENGTH = 400


@dataclass(frozen=True, slots=True, kw_only=True)
class ManualFortune:
    display_text: str

    def __post_init__(self) -> None:
        if not isinstance(self.display_text, str):
            raise ValueError("Invalid fortune text")
        text = trim_padding(self.display_text)
        if not text or len(text) > MAX_DISPLAY_LENGTH or "\x00" in text:
            raise ValueError("Invalid fortune text")
        object.__setattr__(self, "display_text", text)


def validate_spoken(value: str) -> None:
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


class ManualValues(TypedDict):
    display: str
    spoken: str | None
    key: str


def manual_values(data: ManualFortune, audio_mode: AudioMode) -> ManualValues:
    if audio_mode == "required":
        validate_spoken(data.display_text)
    return {
        "display": data.display_text,
        "spoken": None,
        "key": canonical(data.display_text),
    }
