"""One explicitly selected transport. Never retry a code via another provider."""

import os
import smtplib
import ssl
from base64 import b64encode
from contextlib import contextmanager
from email.message import EmailMessage
from typing import TYPE_CHECKING

import httpx
from email_validator import EmailNotValidError, validate_email

if TYPE_CHECKING:
    from data.mail.templates import Letter


def gmail_credentials():
    sender = os.environ.get("GMAIL_USER", "").strip().lower()
    password = "".join(os.environ.get("GMAIL_APP_PASSWORD", "").split())
    try:
        address = validate_email(
            sender, check_deliverability=False, allow_smtputf8=False
        )
    except EmailNotValidError:
        return None
    if address.domain != "gmail.com" or len(password) != 16 or not password.isascii():
        return None
    return address.normalized, password


def local_gmail_enabled():
    # QA always sets the backend to Mailpit and disables this switch.
    return (
        os.environ.get("APP_ENV") == "development"
        and os.environ.get("MAIL_BACKEND") == "gmail"
        and os.environ.get("LOCAL_GMAIL_ENABLED") == "1"
        and not os.environ.get("FB_ISOLATED_BROWSER")
    )


def cloud_mail_ready():
    if os.environ.get("MAIL_BACKEND") == "gmail":
        return gmail_credentials() is not None
    return os.environ.get("MAIL_BACKEND") == "resend" and all(
        os.environ.get(k) for k in ("RESEND_API_KEY", "MAIL_FROM")
    )


def supports_idempotent_delivery(backend: str) -> bool:
    """Resend honors the outbox key. SMTP Message-ID cannot prevent duplicates."""
    return backend == "resend"


class DeliveryUnknown(Exception):
    """The SMTP server may already have accepted DATA."""


@contextmanager
def smtp_session(connection):
    accepted = False
    try:
        with connection as smtp:
            yield smtp
            accepted = True
    except OSError:
        # A failed QUIT cannot undo acceptance of DATA. Retrying here would
        # duplicate feedback or revoke a code that was successfully sent.
        if not accepted:
            raise


def send_smtp(smtp, msg, delivery_key, **kwargs):
    try:
        smtp.send_message(msg, **kwargs)
    except (smtplib.SMTPResponseException, smtplib.SMTPRecipientsRefused):
        raise
    except OSError as exc:
        if delivery_key:
            raise DeliveryUnknown from exc
        raise


def deliver(
    email: str, letter: "Letter", *, local: bool, delivery_key: str | None = None
):
    env = os.environ
    backend = env.get("MAIL_BACKEND")
    if (
        not local
        and env.get("APP_ENV") != "production"
        and email not in env.get("PREVIEW_RECIPIENTS", "").split(",")
    ):
        raise RuntimeError("Recipient outside preview allowlist")
    if not local and backend == "resend":
        httpx.post(
            "https://api.resend.com/emails",
            headers={
                "Authorization": "Bearer " + env["RESEND_API_KEY"],
                **({"Idempotency-Key": delivery_key} if delivery_key else {}),
            },
            json={
                "from": env["MAIL_FROM"],
                "to": [email],
                "subject": letter.subject,
                "text": letter.text,
                "html": letter.html,
                "attachments": [
                    {
                        "content_id": cid,
                        "filename": f"image-{i}.png",
                        "content": b64encode(content).decode("ascii"),
                    }
                    for i, (cid, content) in enumerate(letter.images.items())
                ],
            },
            timeout=6,
        ).raise_for_status()
        return

    msg = EmailMessage()
    msg["To"], msg["Subject"] = email, letter.subject
    if delivery_key:
        msg["Message-ID"] = f"<{delivery_key}@fortune-bite.vercel.app>"
    msg.set_content(letter.text)
    msg.add_alternative(letter.html, subtype="html")
    html = msg.get_body(preferencelist=("html",))
    if html is None:
        raise RuntimeError("Missing HTML message body")
    for cid, content in letter.images.items():
        html.add_related(
            content,
            maintype="image",
            subtype="png",
            cid=f"<{cid}>",
            disposition="inline",
        )
    if local and backend == "mailpit":
        msg["From"] = env["SMTP_FROM"]
        with smtp_session(
            smtplib.SMTP(env["SMTP_HOST"], int(env["SMTP_PORT"]), timeout=5),
        ) as smtp:
            send_smtp(smtp, msg, delivery_key)
        return
    if backend == "gmail" and (not local or local_gmail_enabled()):
        if local and email.lower().endswith(".test"):
            raise RuntimeError("Test addresses require Mailpit")
        credentials = gmail_credentials()
        if credentials is None:
            raise RuntimeError("gmail configuration")
        sender, password = credentials
        msg["From"] = f"FortuneBite <{sender}>"
        with smtp_session(
            smtplib.SMTP_SSL(
                "smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=6
            ),
        ) as smtp:
            smtp.login(sender, password)
            send_smtp(smtp, msg, delivery_key, from_addr=sender, to_addrs=[email])
        return
    raise RuntimeError("mail backend")
