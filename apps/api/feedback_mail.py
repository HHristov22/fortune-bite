"""Render only the content intended for the given audience."""

from html import escape
from zoneinfo import ZoneInfo

from mail_template import Letter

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
THANKS = {
    "opinion": (
        "мнението",
        "Получихме мнението ти за FortuneBite. То ни помага да разберем какво ти харесва и какво можем да подобрим.",
    ),
    "idea": (
        "идеята",
        "Получихме предложението ти за FortuneBite. Благодарим ти, че сподели как да направим празника още по-приятен.",
    ),
    "problem": (
        "сигнала",
        "Получихме сигнала ти за проблем във FortuneBite. Описанието ти ще ни помогне да проверим какво се е случило.",
    ),
}


def letter(subject, title, plain, body, ref):
    footer = f"Номер на отзива · {ref}"
    html = f"""<!doctype html><html lang="bg"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1"></head>
    <body style="margin:0;padding:16px 8px;background:#f4efe4;color:#143f36">
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" align="center"
    style="max-width:540px;margin:auto;background:#fffaf0;border:1px solid #e8c78b;border-radius:20px;font:16px/1.55 Arial,sans-serif;color:#143f36">
    <tr><td style="padding:18px 23px;background:#0b483c;color:#fff4d8;border-radius:19px 19px 0 0;font:bold 27px Georgia,serif">Fortune<span style="color:#ffbc20">Bite</span></td></tr>
    <tr><td style="padding:22px 23px;overflow-wrap:anywhere;word-break:break-word">
    <h1 style="font:bold 25px/1.29 Georgia,serif;margin:0 0 18px">{escape(title)}</h1>{body}</td></tr>
    <tr><td style="padding:0 23px 20px"><div style="border-top:1px solid #e7dfcb;padding-top:14px;color:#506960;font-size:13px">{escape(footer)}</div></td></tr>
    </table></body></html>"""
    return Letter(subject, f"{title}\n\n{plain}\n\n{footer}", html, {})


def confirmation(kind, ref):
    noun, paragraph = THANKS[kind]
    lines = [
        "Здравей!",
        paragraph,
        "Желаем ти весели моменти около трапезата и все хубави късмети!",
        "Екипът на FortuneBite",
    ]
    return letter(
        f"FortuneBite · Получихме {noun} ти",
        f"Благодарим ти за {noun}!",
        "\n\n".join(lines),
        "".join(f'<p style="margin:0 0 16px">{escape(s)}</p>' for s in lines),
        ref,
    )


def owner_notice(data, ref, created):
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
    if area := data.get("area"):
        fields["Къде"] = AREAS[area]
    plain = "\n".join(f"{k} · {v}" for k, v in fields.items())
    body = "".join(
        f'<p style="margin:0 0 6px"><strong>{k}</strong> · {escape(v)}</p>'
        for k, v in fields.items()
    )
    if message := data.get("message"):
        plain += "\n\n" + message
        body += (
            '<div style="background:#fbf0d7;border-radius:13px;border-left:3px solid #e7ae42;padding:14px 16px;margin:12px 0 4px;white-space:pre-wrap">'
            + escape(message).replace("\n", "<br>")
            + "</div>"
        )
    return letter(subject + " · " + ref, title, plain, body, ref)
