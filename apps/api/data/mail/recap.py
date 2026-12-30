"""One shared chronological recap. Recipient addresses never enter the template."""

from datetime import datetime, timedelta
from html import escape
from string import Template
from typing import TypedDict
from zoneinfo import ZoneInfo

from data.mail.templates import ASSETS, Letter, artwork

TEMPLATE = Template((ASSETS / "recap.html").read_text(encoding="utf-8"))
ROW = Template((ASSETS / "recap_row.html").read_text(encoding="utf-8"))
MONTHS = (
    "януари февруари март април май юни юли август септември октомври ноември декември"
).split()
EMPTY = "Този път никой не изтегли късмет."


class Draw(TypedDict):
    name: str | None
    avatar_id: int | None
    display_text: str
    author_name: str | None


def recap_letter(title: str, ends_at: datetime, draws: list[Draw]) -> Letter:
    day = ends_at.astimezone(ZoneInfo("Europe/Sofia")).date() - timedelta(days=1)
    date = f"{day.day} {MONTHS[day.month - 1]} {day.year} г."
    title = " ".join(title.splitlines())
    subject = f"Късметите от „{title}“ 🥧"
    images: dict[str, bytes] = {}

    def image(asset: str) -> str:
        cid = f"{asset}@fortunebite.invalid"
        images[cid] = artwork(asset)
        return cid

    plain = [f"{title} · {date}", "На кого какво се падна?"]
    rows = []
    # Keep long tables readable in mail clients that clip large HTML bodies.
    compact = len(draws) > 40
    for index, draw in enumerate(draws, 1):
        name = draw["name"] or "Бивш гост"
        avatar = draw["avatar_id"]
        fortune = draw["display_text"]
        author = "От " + (draw["author_name"] or "гост")
        plain.append(f"№ {index} · {name}\n{fortune}\n{author}")
        if compact or avatar is None:
            rows.append(
                f'<tr role="listitem"><td class="brief"><b>№ {index} · {escape(name)}</b>'
                f'<br>{escape(fortune)}<div align="right" class="signature">{escape(author)}</div></td></tr>'
            )
        else:
            rows.append(
                ROW.substitute(
                    avatar=image(f"avatar-{avatar:02}"),
                    divider="border-top:1px dashed #dcc9a3;" if index > 1 else "",
                    name=escape(name),
                    number=index,
                    fortune=escape(fortune),
                    author=escape(author),
                )
            )
    if not rows:
        plain.append(EMPTY)
        rows.append(f'<tr><td class="brief">{EMPTY}</td></tr>')
    plain.extend(["Да ви се сбъднат късметите!", "С усмивка от екипа на FortuneBite"])
    html = TEMPLATE.substitute(
        title=escape(title),
        date=date,
        rows="".join(rows),
        winter=image("winter"),
        stitch=image("stitch"),
    )
    return Letter(subject, "\n\n".join(plain), html, images)
