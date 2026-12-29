"""Format and send account mail, reporting transport failures to the caller."""

import logging
import smtplib

import httpx

from config.settings import local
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
        return False
