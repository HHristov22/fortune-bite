"""Daily retention for technical records. No accounts or event data are removed."""

from sqlalchemy import text

from core import engine


def prune():
    with engine.begin() as conn:
        for table, condition in (
            ("rate_limits", "resets_at <= now()"),
            ("otp_challenges", "expires_at < now() - interval '24 hours'"),
            (
                "sessions",
                "expires_at < now() OR revoked_at IS NOT NULL OR last_seen_at < now()-interval '168 hours'",
            ),
            ("invites", "expires_at < now()-interval '30 days'"),
            ("personal_invites", "expires_at < now()-interval '30 days'"),
            ("audit_log", "occurred_at < now()-interval '180 days'"),
        ):
            conn.execute(text(f"DELETE FROM {table} WHERE {condition}"))


if __name__ == "__main__":
    prune()
