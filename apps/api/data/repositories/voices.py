from sqlalchemy import text
from sqlalchemy.orm import Session

from data.projections import optional_scalar
from domain.occasion import AudioMode
from domain.voice_selection import Voice, validate_voice


def check_voice(db: Session, voice: Voice, audio_mode: AudioMode) -> None:
    # Text-only events also need a valid FK, but never use the reader.
    active = db.scalar(
        text("SELECT active FROM voices WHERE id=:voice FOR SHARE"), {"voice": voice}
    )
    validate_voice(optional_scalar(bool, active), audio_mode)
