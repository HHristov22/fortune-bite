"""Bulgarian verification emails with a selectable code and embedded artwork."""

from dataclasses import dataclass
from email.utils import make_msgid
from functools import lru_cache
from html import escape
from pathlib import Path
from string import Template
from typing import Literal

ASSETS = Path(__file__).parents[2] / "mail_assets"
TEMPLATE = Template((ASSETS / "code.html").read_text(encoding="utf-8"))


@dataclass(frozen=True)
class Recipient:
    first_name: str
    avatar_id: int


@dataclass(frozen=True)
class Letter:
    subject: str
    text: str
    html: str
    images: dict[str, bytes]


@lru_cache(maxsize=22)
def artwork(name: str) -> bytes:
    return (ASSETS / f"{name}.png").read_bytes()


@lru_cache(maxsize=1)
def artwork_ready() -> bool:
    names = ["winter", "stitch", *(f"avatar-{n:02}" for n in range(1, 21))]
    return all((ASSETS / f"{name}.png").is_file() for name in names)


def code_letter(
    code: str,
    recipient: Recipient | None,
    *,
    purpose: Literal["reset", "confirm", "release", "register"] = "reset",
) -> Letter:
    name = recipient.first_name if recipient else ""
    subject = "Код за смяна на паролата във FortuneBite"
    heading = "Смяна на паролата"
    instruction = (
        f"{name}, въведи кода във FortuneBite, за да избереш нова парола за профила си."
        if recipient
        else "Въведи кода във FortuneBite и избери нова парола."
    )
    notice = (
        "Ако заявката не е от теб, пренебрегни писмото. Паролата ти ще остане същата."
    )

    if purpose == "register":
        subject = "Код за регистрация във FortuneBite"
        heading = "Потвърди имейла си"
        instruction = (
            f"{name}, въведи този код във FortuneBite, за да завършиш регистрацията си."
        )
        notice = "Ако не си поискал този код, пренебрегни писмото. Без кода няма да създадем профил."
    elif purpose == "release":
        # A mailbox may belong to a different person. Never send profile data.
        subject = "Освобождаване на имейл във FortuneBite"
        heading = "Освободи имейла си"
        instruction = "Въведи кода само в прозореца, от който го поиска. Адресът ще се отдели от профила, в който е въведен без потвърждение."
        notice = "Това действие не дава достъп до профила. Ако не си поискал освобождаване, пренебрегни писмото."
    elif purpose == "confirm":
        subject = "Потвърди имейла си във FortuneBite"
        heading = "Потвърждаване на имейл"
        instruction = (
            f"{name}, въведи този код в „Моят профил“, за да потвърдиш имейла си."
        )
        notice = "Ако не си поискал този код, можеш да пренебрегнеш писмото."

    text = f"{heading}\n\n{instruction}\n\n{code}\n\nКодът важи 10 минути.\n\n{notice}"
    assets = {
        "winter": "winter",
        "stitch": "stitch",
        "portrait": f"avatar-{recipient.avatar_id:02}" if recipient else "avatar-05",
    }
    ids = {key: make_msgid(domain="fortunebite.invalid")[1:-1] for key in assets}
    html = TEMPLATE.substitute(
        subject=escape(subject),
        heading=escape(heading),
        instruction=escape(instruction),
        security=escape(notice),
        code=escape(code),
        **ids,
    )
    return Letter(subject, text, html, {ids[k]: artwork(v) for k, v in assets.items()})
