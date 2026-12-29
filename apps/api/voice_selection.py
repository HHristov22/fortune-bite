"""Reader selection shared by table creation and event settings."""

from typing import Annotated

from pydantic import Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from core import fail
from occasion import AudioMode

Voice = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")]


def check_voice(db: Session, voice: Voice, audio_mode: AudioMode) -> None:
    # Text-only events also need a valid FK, but never use the reader.
    active = db.scalar(
        text("SELECT active FROM voices WHERE id=:voice FOR SHARE"), {"voice": voice}
    )
    if active is None or (audio_mode == "required" and not active):
        fail(422, "invalid_voice", "Избери от списъка кой да чете късметите.")
