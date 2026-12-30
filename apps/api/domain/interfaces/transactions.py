"""Explicit boundary for operations that must commit before returning or raising."""

from typing import Protocol


class UnitOfWork(Protocol):
    def commit(self) -> None: ...
