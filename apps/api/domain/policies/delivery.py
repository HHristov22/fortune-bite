"""Delivery retry boundaries for a single outbox recipient."""

MAX_ATTEMPTS = 5
MAX_AGE_HOURS = 20


def prior_outcome(
    *, previous: str, expired: bool, attempts: int, replay_safe: bool
) -> str | None:
    """Assess attempts already made before leasing another delivery."""
    # A worker may have crashed after delivery but before recording the result.
    if previous == "sending" and not replay_safe:
        return "unknown"
    if expired or attempts >= MAX_ATTEMPTS:
        return "failed"
    return None


def delivery_outcome(state: str, attempts: int) -> tuple[str, int | None]:
    if state == "pending" and attempts >= MAX_ATTEMPTS:
        return "failed", None
    return state, 60 * 4 ** (attempts - 1) if state == "pending" else None
