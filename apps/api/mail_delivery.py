"""One explicitly selected transport. Never retry a code via another provider."""

import os
import smtplib
import ssl
from email.message import EmailMessage

import httpx
from email_validator import EmailNotValidError, validate_email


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


def cloud_mail_ready():
    if os.environ.get("MAIL_BACKEND") == "gmail":
        return gmail_credentials() is not None
    return os.environ.get("MAIL_BACKEND") == "resend" and all(
        os.environ.get(k) for k in ("RESEND_API_KEY", "MAIL_FROM")
    )


def deliver(email, subject, body, *, local):
    env = os.environ
    backend = env.get("MAIL_BACKEND")
    if (
        not local
        and env.get("APP_ENV") != "production"
        and email not in env.get("PREVIEW_RECIPIENTS", "").split(",")
    ):
        return
    if not local and backend == "resend":
        httpx.post(
            "https://api.resend.com/emails",
            headers={"Authorization": "Bearer " + env["RESEND_API_KEY"]},
            json={
                "from": env["MAIL_FROM"],
                "to": [email],
                "subject": subject,
                "text": body,
            },
            timeout=6,
        ).raise_for_status()
        return

    msg = EmailMessage()
    msg["To"], msg["Subject"] = email, subject
    msg.set_content(body)
    if local and backend == "mailpit":
        msg["From"] = env["SMTP_FROM"]
        with smtplib.SMTP(env["SMTP_HOST"], int(env["SMTP_PORT"]), timeout=5) as smtp:
            smtp.send_message(msg)
        return
    if not local and backend == "gmail":
        credentials = gmail_credentials()
        if credentials is None:
            raise RuntimeError("gmail configuration")
        sender, password = credentials
        msg["From"] = f"FortuneBite <{sender}>"
        with smtplib.SMTP_SSL(
            "smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=6
        ) as smtp:
            smtp.login(sender, password)
            smtp.send_message(msg, from_addr=sender, to_addrs=[email])
        return
    raise RuntimeError("mail backend")
