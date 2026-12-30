"""Bulgarian reading preparation. Never write the result back to a fortune."""

import re
from unicodedata import normalize

_UNITS = (
    "нула",
    "едно",
    "две",
    "три",
    "четири",
    "пет",
    "шест",
    "седем",
    "осем",
    "девет",
    "десет",
    "единадесет",
    "дванадесет",
    "тринадесет",
    "четиринадесет",
    "петнадесет",
    "шестнадесет",
    "седемнадесет",
    "осемнадесет",
    "деветнадесет",
)
_TENS = (
    "",
    "",
    "двадесет",
    "тридесет",
    "четиридесет",
    "петдесет",
    "шестдесет",
    "седемдесет",
    "осемдесет",
    "деветдесет",
)
# Leave dates, decimals, codes, ordinal suffixes and larger numbers to GlasLab.
_NUMBER = re.compile(
    r"(?<![\w/+:–-])(?<!\d[.,])(?P<number>100|[1-9][0-9]?|0)"
    r"(?![\w/:–-]|[.,]\d)(?P<percent>\s*%)?"
)
_FORMS = {
    "един": {"ден", "месец", "час", "подарък", "повод", "шанс", "късмет", "лев"},
    "една": {"година", "седмица", "усмивка", "мечта", "среща", "победа"},
    "едно": {"пътуване", "пътешествие", "желание", "приключение", "евро"},
    "два": {
        "дни",
        "дена",
        "месеца",
        "часа",
        "подаръка",
        "повода",
        "шанса",
        "късмета",
        "лева",
    },
    "две": {
        "години",
        "седмици",
        "усмивки",
        "мечти",
        "срещи",
        "победи",
        "пътувания",
        "пътешествия",
        "желания",
        "приключения",
        "евро",
    },
}


def _number(match: re.Match[str]) -> str:
    n = int(match["number"])
    percent = match["percent"]
    if n == 100:
        result = "сто"
    elif n in range(10, 20):
        result = _UNITS[n]
    else:
        tens, unit = divmod(n, 10)
        last = _UNITS[unit]
        if unit in (1, 2):
            # Gender depends on the noun. Do not guess for unfamiliar phrases.
            following = re.match(r"\s+(\w+)", match.string[match.end() :])
            if percent:
                last = "един" if unit == 1 else "два"
            elif following:
                noun = following[1].lower()
                choices = ("един", "една", "едно") if unit == 1 else ("два", "две")
                last = next((w for w in choices if noun in _FORMS[w]), "")
                if not last:
                    return match[0]
        result = _TENS[tens] if tens else last
        if tens and unit:
            result += " и " + last
    if percent:
        result += " процент" if n == 1 else " процента"
    return result


def prepare_speech_v1(value: str) -> str:
    """Frozen reading for stored v1 recordings. New rules need a new version."""
    # Square brackets are control characters for the speech service.
    text = normalize("NFC", value).translate(str.maketrans("[]［］", "()()"))
    text = " ".join(text.split())
    return _NUMBER.sub(_number, text)


# Validation follows the current reading. Stored recordings import their own version.
prepare_speech = prepare_speech_v1
