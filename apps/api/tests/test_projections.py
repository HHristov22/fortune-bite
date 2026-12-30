"""Strict database results must fail closed without exposing any row data."""

from uuid import uuid4

import pytest

from data.projections import (
    ProjectionError,
    optional_scalar,
    project,
    project_many,
    project_optional,
    scalar,
)
from domain.entities.draw_views import ArchiveEntry
from domain.entities.event_views import PastEventPage
from domain.entities.stock import Stock

COUNTS = {"total": 3, "remaining": 1, "pending": 1, "failed": 0}


def test_scalar_nullability_and_exact_type():
    assert optional_scalar(int, None) is None
    assert optional_scalar(bool, False) is False
    assert scalar(int, 0) == 0
    with pytest.raises(ProjectionError):
        scalar(int, None)
    with pytest.raises(ProjectionError):
        optional_scalar(int, True)
    with pytest.raises(ProjectionError) as caught:
        scalar(bool, "private-value")
    assert "private-value" not in repr(caught.value)


@pytest.mark.parametrize(
    "change",
    [
        {"total": "3"},
        {"pending": False},
        {"failed": None},
        {"private-column": "private-value"},
    ],
)
def test_projection_rejects_coercion_and_unexpected_columns(change):
    with pytest.raises(ProjectionError) as caught:
        project(Stock, {**COUNTS, **change})
    assert "private" not in repr(caught.value)
    assert caught.value.__context__ is None


def test_optional_row_is_different_from_incomplete_row():
    assert project_optional(Stock, None) is None
    assert project_optional(Stock, COUNTS) == COUNTS
    with pytest.raises(ProjectionError, match="missing"):
        project_optional(Stock, {})


def test_one_private_column_invalidates_the_entire_archive_result():
    row = {
        "display_text": "private-text",
        "source": "manual",
        "author_name": None,
        "recipient_name": None,
        "audio_url": None,
    }
    assert project_many(ArchiveEntry, [row]) == [row]
    with pytest.raises(ProjectionError) as caught:
        project_many(ArchiveEntry, [row, {**row, "request_id": uuid4()}])
    assert "private-text" not in str(caught.value)


def test_even_nested_rows_must_have_the_declared_fields():
    assert project(PastEventPage, {"items": [], "next_before": None})["items"] == []
    with pytest.raises(ProjectionError) as caught:
        project(
            PastEventPage, {"items": [{"title": "private-title"}], "next_before": None}
        )
    assert "private-title" not in str(caught.value)
