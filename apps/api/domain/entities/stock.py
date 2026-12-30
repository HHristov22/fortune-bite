"""Counts shared by event, table and draw views."""

from typing import TypedDict


class Stock(TypedDict):
    total: int
    remaining: int
    pending: int
    failed: int
