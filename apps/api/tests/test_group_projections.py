"""Public table data must satisfy its projection before reaching HTTP serialization."""

from datetime import UTC, datetime
from unittest.mock import Mock
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from data.projections import ProjectionError
from data.repositories.groups import PostgresGroupRepository
from data.repositories.memberships import PostgresMembershipRepository


def test_table_validates_the_nested_occasion_and_excludes_private_data() -> None:
    db = Mock(spec_set=Session)
    group, event, user = uuid4(), uuid4(), uuid4()
    started = datetime(2026, 12, 24, 15, 30, tzinfo=UTC)
    occasion = {
        "id": str(event),
        "title": "Празник",
        "starts_at": started.isoformat(),
        "status": "open",
        "total": 1,
        "remaining": 1,
        "_recordings": None,
    }
    row = {
        "id": group,
        "name": "Празник",
        "kind": "family",
        "default_voice_id": "lora",
        "role": "owner",
        "role_label": "Чорбаджийка",
        "event_id": event,
        "occasion_status": "open",
        "has_legacy": False,
        "nearest_event": occasion,
    }
    db.execute.return_value.mappings.return_value.one_or_none.return_value = row
    repo = PostgresGroupRepository(db)
    result = repo.group(group, user)
    assert result and result["nearest_event"] == {
        "id": event,
        "title": "Празник",
        "starts_at": started,
        "status": "open",
        "total": 1,
        "remaining": 1,
        "pending": 0,
        "failed": 0,
    }
    for change in (
        {"starts_at": "bad-date"},
        {"id": None},
        {"status": "draft"},
        {"display_text": "private text"},
    ):
        row["nearest_event"] = {**occasion, **change}
        with pytest.raises(ProjectionError):
            repo.group(group, user)


def test_member_projection_rejects_leaked_missing_and_incorrect_columns() -> None:
    db = Mock(spec_set=Session)
    repo = PostgresMembershipRepository(db)
    member = {
        "id": uuid4(),
        "first_name": "Ива",
        "last_name": "Иванова",
        "username": "ivi0001",
        "avatar_id": 1,
        "role": "member",
        "role_label": "Гостенка",
    }
    for invalid in (
        {**member, "email": "private@example.test"},
        {k: v for k, v in member.items() if k != "role_label"},
        {**member, "avatar_id": "1"},
    ):
        db.execute.return_value.mappings.return_value.all.return_value = [
            member,
            invalid,
        ]
        with pytest.raises(ProjectionError) as error:
            repo.members(uuid4())
        assert "private@example.test" not in str(error.value)
