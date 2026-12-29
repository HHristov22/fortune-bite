"""Deliver a committed challenge, revoking it on failure in a new transaction."""

import logging
import smtplib

import httpx
from sqlalchemy import text

from config.settings import local
from data.database import runtime
from data.mail.delivery import deliver
from data.mail.templates import Recipient, code_letter
from domain.identity import CodeMail


def send_code(email, code, recipient: Recipient | None):
    deliver(email, code_letter(code, recipient), local=local)


def deliver_code(mail: CodeMail) -> bool:
    recipient = Recipient(*mail.recipient) if mail.recipient else None
    try:
        if mail.purpose == "reset":
            send_code(mail.email, mail.code, recipient)
        else:
            deliver(
                mail.email,
                code_letter(mail.code, recipient, purpose=mail.purpose),
                local=local,
            )
        return True
    except (OSError, smtplib.SMTPException, httpx.HTTPError, RuntimeError, KeyError):
        logging.getLogger("uvicorn.error").warning("code_delivery_failed")
        with runtime.engine.begin() as conn:
            conn.execute(
                text("UPDATE otp_challenges SET revoked_at=now() WHERE id=:cid"),
                {"cid": mail.challenge_id},
            )
        return False
