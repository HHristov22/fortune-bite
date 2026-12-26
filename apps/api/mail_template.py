"""Bulgarian verification emails with a selectable code and embedded artwork."""

from dataclasses import dataclass
from email.utils import make_msgid
from functools import lru_cache
from html import escape
from pathlib import Path
from string import Template

ASSETS = Path(__file__).with_name("mail_assets")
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


def code_letter(code: str, purpose: str, recipient: Recipient) -> Letter:
    name = recipient.first_name
    if purpose == "register":
        subject = "Потвърди имейла си във FortuneBite"
        heading = f"{name}, пазим ти парче!"
        instruction = (
            "За да завършиш регистрацията си, въведи този код във FortuneBite."
        )
        notice = "Ако заявката не е от теб, можеш спокойно да пренебрегнеш писмото."
    elif purpose == "login":
        subject = "Код за вход във FortuneBite"
        heading = f"{name}, отново заедно!"
        instruction = "За да влезеш в профила си, въведи този код във FortuneBite."
        notice = "Ако друг се опитва да влезе в профила ти, смени паролата си във FortuneBite."
    elif purpose == "reset":
        subject = "Код за смяна на паролата във FortuneBite"
        heading = "Смяна на паролата"
        instruction = f"{name}, въведи кода във FortuneBite, за да избереш нова парола за профила си."
        notice = "Ако заявката не е от теб, пренебрегни писмото. Паролата ти ще остане същата."
    else:
        raise ValueError("Unsupported code purpose")

    text = f"{heading}\n\n{instruction}\n\n{code}\n\nКодът важи 10 минути.\n\n{notice}"
    assets = {
        "winter": "winter",
        "stitch": "stitch",
        "portrait": f"avatar-{recipient.avatar_id:02}",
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
