"""Rules shared by the event views and locked contribution commands."""

from datetime import datetime

ADDING = frozenset({"collecting", "ready", "open", "scheduled", "preparing"})
MAX_FORTUNES = 200
MAX_PROPOSALS = 200


def can_write(status: str, ends_at: datetime | None, read_only: bool) -> bool:
    return status in ADDING and ends_at is not None and not read_only


def requires_approval(writer_mode: str, role: str) -> bool:
    return writer_mode == "review" and role != "owner"
