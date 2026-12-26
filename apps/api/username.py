"""Кратки идентификатори на FortuneBite. Знакът @ се добавя само в интерфейса."""

import secrets
import string
import unicodedata
from collections.abc import Callable

# За съчетания като zh, sht, yu и ya вземаме само първата буква.
_BG = dict(
    zip(
        "абвгдежзийклмнопрстуфхцчшщъьюяѝ",
        "a b v g d e zh z i y k l m n o p r s t u f h ts ch sh sht a y yu ya i".split(),
        strict=True,
    )
)
_LATIN = {
    "æ": "a",
    "œ": "o",
    "ø": "o",
    "ł": "l",
    "đ": "d",
    "ð": "d",
    "þ": "t",
    "ß": "s",
    "ı": "i",
    "ħ": "h",
    "ŋ": "n",
}
_SEPARATORS = " -'’‐‑"
_MAX_ATTEMPTS = 16


class UsernameUnavailable(RuntimeError):
    """Нито един от опитаните идентификатори не беше свободен."""


def _initial(letter: str) -> str:
    lower = letter.lower()
    if lower in _BG:
        return _BG[lower][0]
    if letter.isalpha() and unicodedata.name(letter, "").startswith("LATIN "):
        base = unicodedata.normalize("NFKD", lower)[0]
        if base in string.ascii_lowercase:
            return base
        if base in _LATIN:
            return _LATIN[base]
    raise ValueError("Използвай български или латински букви в имената.")


def normalize_name(value: str) -> str:
    """Запази изписването на името с NFC и единични интервали."""
    if not isinstance(value, str) or any(
        unicodedata.category(c) == "Cc" for c in value
    ):
        raise ValueError("Невалидно име.")
    name = " ".join(unicodedata.normalize("NFC", value).split())
    needs_letter = True
    for char in name:
        if char in _SEPARATORS:
            if needs_letter:
                raise ValueError("Разделителят трябва да бъде между букви.")
            needs_letter = True
        else:
            _initial(char)
            needs_letter = False
    if needs_letter:
        raise ValueError("Въведи име, което завършва с буква.")
    return name


def reserve_username(
    first_name: str,
    middle_name: str,
    last_name: str,
    try_insert: Callable[[str], bool],
    *,
    draw: Callable[[int], int] = secrets.randbelow,
) -> str:
    """Използвай след проверка на имейла, в транзакцията за създаване на профила.

    try_insert(candidate) изпълнява INSERT INTO users (...) VALUES (...)
    ON CONFLICT (username) DO NOTHING RETURNING id в PostgreSQL.
    Връща True при добавен ред и False само при конфликт за username.
    Всички други грешки, включително за повтарящ се email, се предават нагоре.
    Профилът се потвърждава с commit от извикващия код.
    """
    first = normalize_name(first_name)
    normalize_name(middle_name)  # Required, but never part of a public handle.
    last = normalize_name(last_name)
    letters = [c for c in first if c not in _SEPARATORS]
    second = letters[1] if len(letters) > 1 else letters[0]
    prefix = _initial(letters[0]) + _initial(second) + _initial(last[0])
    # Избери различни суфикси без пълен списък от 10 000 елемента.
    swaps: dict[int, int] = {}
    for attempt in range(_MAX_ATTEMPTS):
        remaining = 10_000 - attempt
        slot = draw(remaining)
        if not 0 <= slot < remaining:
            raise ValueError("Невалиден случаен индекс.")
        suffix = swaps.get(slot, slot)
        swaps[slot] = swaps.get(remaining - 1, remaining - 1)
        candidate = f"{prefix}{suffix:04d}"
        inserted = try_insert(candidate)
        if inserted is True:
            return candidate
        if inserted is not False:
            raise TypeError("try_insert трябва да връща bool.")
    raise UsernameUnavailable("Не успяхме да запазим потребителско име. Опитай пак.")
