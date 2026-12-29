"""Delivery retry boundaries for a single outbox recipient."""


def prior_outcome(job):
    # SMTP has no delivery lookup or idempotent replay. Never blindly resend
    # after a lost final response or a crash between sending and recording it.
    if job["previous"] == "sending" and job["backend"] != "resend":
        return "unknown"
    if job["expired"] or job["attempts"] > 5:
        return "failed"
    return None


def delivery_outcome(state: str, attempts: int):
    if state == "pending" and attempts >= 5:
        return "failed", None
    return state, 60 * 4 ** (attempts - 1) if state == "pending" else None
