"""The event rules must also work with ordinary values outside SQLAlchemy."""

from datetime import UTC, datetime, timedelta
from unittest.mock import create_autospec
from uuid import uuid4

import pytest

from domain.entities.events import EventState, Write
from domain.errors import DomainError, ErrorKind
from domain.interfaces.events import EventReader, FortuneRepository
from domain.services import events, fortunes


@pytest.fixture
def repo():
    repo = create_autospec(FortuneRepository, instance=True, spec_set=True)
    now = datetime(2026, 12, 29, tzinfo=UTC)
    repo.lock.return_value = EventState(
        uuid4(),
        uuid4(),
        1,
        now + timedelta(days=1),
        "collecting",
        "text_only",
        "lora",
        "review",
    )
    repo.membership.return_value = "guest"
    repo.now.return_value = now
    repo.fortune_count.return_value = 0
    repo.proposal_count.return_value = 0
    repo.duplicate.return_value = None
    repo.advance.return_value = repo.lock.return_value.id
    repo.summary.return_value = {"version": 2}
    return repo


def test_read_only_guest_can_use_a_reader_without_write_operations():
    repo = create_autospec(EventReader, instance=True, spec_set=True)
    event, group, user = uuid4(), uuid4(), uuid4()
    repo.readable.return_value = {"group_id": group, "has_legacy": False}
    repo.summary.return_value = {
        "group_id": group,
        "is_owner": False,
        "read_only": True,
    }
    repo.member_counts.return_value = {"member_count": 2, "drawn_count": 1}
    repo.fortunes.return_value = []
    view = events.management(repo, event, user)
    assert not view["can_manage"] and view["proposals"] == []
    repo.membership.assert_called_once_with(group, user)
    repo.proposals.assert_not_called()
    repo.fortunes.assert_called_once_with(event, user, False)


def test_review_does_not_consume_a_piece_or_start_audio(repo):
    event = repo.lock.return_value
    user = uuid4()
    assert fortunes.add_fortune(repo, event.id, user, Write(display_text="Здраве")) == {
        "version": 2
    }
    assert repo.propose.call_args.args[2] == user
    repo.admit.assert_not_called()
    repo.open_event.assert_not_called()
    repo.enqueue_new.assert_not_called()


def test_deadline_crossed_during_write_rejects_even_a_valid_proposal(repo):
    repo.advance.return_value = None
    with pytest.raises(DomainError) as error:
        fortunes.add_fortune(
            repo, repo.lock.return_value.id, uuid4(), Write(display_text="Здраве")
        )
    assert error.value.kind is ErrorKind.CONFLICT
    repo.propose.assert_called_once()
    repo.summary.assert_not_called()


def test_recheck_approval_when_actor_inherits_table(repo):
    repo.membership.return_value = "owner"
    with pytest.raises(DomainError) as error:
        fortunes.add_fortune(
            repo,
            repo.lock.return_value.id,
            uuid4(),
            Write(display_text="Здраве", expected_approval=True),
        )
    assert error.value.detail["code"] == "approval_changed"
    repo.admit.assert_not_called()
    repo.propose.assert_not_called()
