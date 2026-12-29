from domain.errors import ErrorKind, fail
from domain.occasion import AudioMode

Voice = str
VOICE_ID_PATTERN = r"^[a-z][a-z0-9_-]{0,63}$"


def validate_voice(active: bool | None, audio_mode: AudioMode) -> None:
    if active is None or (audio_mode == "required" and not active):
        fail(
            ErrorKind.INVALID_INPUT,
            "invalid_voice",
            "Избери от списъка кой да чете късметите.",
        )
