"""Access checks shared by membership, invitations and event operations."""

from typing import NoReturn

from domain.errors import ErrorKind, fail


def missing() -> NoReturn:
    fail(
        ErrorKind.NOT_FOUND,
        "not_found",
        "Не намираме търсеното. Обнови страницата и опитай отново.",
    )


def forbidden() -> NoReturn:
    fail(ErrorKind.FORBIDDEN, "forbidden", "Нямаш права за това действие.")


def require_role(role: str | None, *, host: bool = False) -> str:
    if role is None:
        missing()
    if host and role != "owner":
        forbidden()
    return role


def check_succession(*, demoted: bool, assigned: bool, archived: bool) -> None:
    if not demoted:
        fail(
            ErrorKind.CONFLICT,
            "membership_changed",
            "Трапезата се промени. Опитай отново.",
        )
    if not assigned and not archived:
        fail(
            ErrorKind.CONFLICT,
            "group_owner",
            "На трапезата няма друг човек. Покани гост или изтрий трапезата.",
        )
