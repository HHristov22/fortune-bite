"""Render only the content intended for the given audience."""

import smtplib
from datetime import datetime
from html import escape
from zoneinfo import ZoneInfo

import httpx

from data.mail import delivery as mail_delivery
from data.mail.templates import Letter
from data.models.feedback import ClaimedDelivery
from domain.entities.feedback import FeedbackKind
from domain.interfaces.feedback import OwnerPayload
from domain.policies.delivery import DeliveryState

RATINGS = (
    "Загоря баницата!",
    "Нещо ми липсваше",
    "Горе-долу",
    "Хареса ми!",
    "Искам още едно парче!",
)
AREAS = {
    "login": "Вход или регистрация",
    "table": "Създаване на трапеза",
    "invite": "Покани и кодове",
    "add": "Добавяне на късмет",
    "draw": "Теглене на късмет",
    "voice": "Четене на глас",
    "profile": "Моят профил",
    "other": "Друго",
}
TITLES = {"opinion": "Ново мнение", "idea": "Нова идея", "problem": "Сигнал за проблем"}
OPENINGS = {
    "opinion": "Получихме отзива ти за баницата!",
    "idea": "Получихме идеята ти за подобрение!",
    "problem": "Получихме сигнала ти за проблем!",
}
ALERT = "#ac152b"


def letter(
    subject: str, title: str, plain: str, body: str, ref: str, *, problem: bool = False
) -> Letter:
    ink = ALERT if problem else "#143f36"
    footer = f"Номер на отзива · {ref}"
    html = f"""<!doctype html><html lang="bg"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1"></head>
    <body style="margin:0;padding:16px 8px;background:#f4efe4;color:#143f36">
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" align="center"
    style="max-width:540px;margin:auto;background:#fffaf0;border:1px solid #e8c78b;border-radius:20px;font:16px/1.55 Arial,sans-serif;color:#143f36">
    <tr><td style="padding:18px 23px;background:#0b483c;color:#fff4d8;border-radius:19px 19px 0 0;font:bold 27px Georgia,serif">Fortune<span style="color:#ffbc20">Bite</span></td></tr>
    <tr><td style="padding:22px 23px;overflow-wrap:anywhere;word-break:break-word">
    <h1 style="color:{ink};font:bold 25px/1.29 Georgia,serif;margin:0 0 18px">{escape(title)}</h1>{body}</td></tr>
    <tr><td style="padding:0 23px 20px"><div style="border-top:1px solid #e7dfcb;padding-top:14px;color:#506960;font-size:13px">{escape(footer)}</div></td></tr>
    </table></body></html>"""
    return Letter(subject, f"{title}\n\n{plain}\n\n{footer}", html, {})


def confirmation(ref: str, kind: FeedbackKind | None = None) -> Letter:
    # Older queued confirmations have no category.
    opening = OPENINGS[kind] if kind is not None else "Получихме обратната ти връзка!"
    thanks = "Благодарим ти от сърце, че отдели време да споделиш"
    emphasis = "впечатленията си с нас"
    wish = "А баницата може да свърши, но късметът ти никога!"
    team = "Екипът на FortuneBite"
    lines = [
        "Здравей!",
        opening,
        f"{thanks} {emphasis}!",
        "Всяко споделено мнение ни помага да направим FortuneBite още по-забавно и приятно място за теб и твоите близки.",
        "Пожелаваме ти много усмивки, споделени моменти и сбъднати късмети!",
        f"{wish} 🥧",
        f"С усмивка,\n{team}",
    ]
    body = "".join(
        f'<p style="margin:0 0 16px">{escape(line)}</p>' for line in lines
    ).replace("\n", "<br>")
    for phrase in (emphasis, wish, team):
        body = body.replace(phrase, f"<strong>{phrase}</strong>")
    return letter(
        "Благодарим ти, че си част от FortuneBite! 💛",
        "Благодарим ти за мнението! 🥧",
        "\n\n".join(lines),
        body,
        ref,
    )


def owner_notice(data: OwnerPayload, ref: str, created: datetime) -> Letter:
    problem = data["kind"] == "problem"
    title = TITLES[data["kind"]]
    subject = f"[FortuneBite] {title}"
    fields = {
        "Дата": created.astimezone(ZoneInfo("Europe/Sofia")).strftime(
            "%d.%m.%Y г., %H:%M"
        )
    }
    if rating := data.get("rating"):
        fields["Оценка"] = f"{rating}/5 · {RATINGS[rating - 1]}"
        subject += f" · {rating}/5"
    if problem:
        fields["Категория"] = AREAS[data["area"]] if "area" in data else "Не е посочена"
    plain = "\n".join(f"{k} · {v}" for k, v in fields.items())
    body = "".join(
        f'<p style="margin:0 0 6px"><strong>{k}</strong> · {escape(v)}</p>'
        for k, v in fields.items()
    )
    if message := data.get("message"):
        plain += "\n\n" + message
        emphasis = (
            f"background:#fff0f1;border-left:4px solid {ALERT};color:{ALERT};font-weight:bold;font-size:18px;"
            if problem
            else "background:#fbf0d7;border-left:3px solid #e7ae42;color:#143f36;"
        )
        body += (
            f'<div style="{emphasis}border-radius:13px;padding:14px 16px;margin:12px 0 4px;white-space:pre-wrap">'
            + escape(message).replace("\n", "<br>")
            + "</div>"
        )
    return letter(subject + " · " + ref, title, plain, body, ref, problem=problem)


def deliver_feedback(job: ClaimedDelivery, *, local: bool) -> DeliveryState:
    ref = job["reference"]
    letter = (
        owner_notice(job["payload"], ref, job["created_at"])
        if job["audience"] == "owner"
        else confirmation(ref, job["payload"].get("kind"))
    )
    try:
        mail_delivery.deliver(
            job["recipient"],
            letter,
            local=local,
            delivery_key=f"{ref}-{job['audience']}",
        )
    except mail_delivery.DeliveryUnknown:
        return "unknown"
    except smtplib.SMTPRecipientsRefused as exc:
        return (
            "pending"
            if all(400 <= v[0] < 500 for v in exc.recipients.values())
            else "failed"
        )
    except smtplib.SMTPResponseException as exc:
        return "pending" if 400 <= exc.smtp_code < 500 else "failed"
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        return "pending" if code in (408, 409, 429) or code >= 500 else "failed"
    except (OSError, httpx.TransportError):
        return "pending"
    except Exception:
        return "failed"
    return "sent"
