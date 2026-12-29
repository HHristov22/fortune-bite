"""The event rules must also work with ordinary values outside SQLAlchemy."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest.mock import create_autospec
from uuid import uuid4

import pytest

from domain.entities.events import EventState, Fill, Revise, Write
from domain.errors import DomainError, ErrorKind
from domain.interfaces.events import (
    CatalogSubmission,
    EventReader,
    FortuneEditor,
    FortuneRemoval,
    ManualSubmission,
    ProposalApproval,
    ProposalRejection,
    ProposalWithdrawal,
)
from domain.services import events, fortunes


def command_repo(port, *, role="guest"):
    repo = create_autospec(port, instance=True, spec_set=True)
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
    repo.membership.return_value = role
    repo.now.return_value = now
    repo.advance.return_value = repo.lock.return_value.id
    repo.summary.return_value = {"version": 2}
    return repo


@pytest.fixture
def repo():
    repo = command_repo(ManualSubmission)
    repo.fortune_count.return_value = 0
    repo.proposal_count.return_value = 0
    repo.duplicate.return_value = None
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
    assert not hasattr(repo, "save_catalog") and not hasattr(repo, "delete_proposal")


def test_direct_manual_submission_opens_and_queues_recording(repo):
    repo.membership.return_value = "owner"
    event = replace(repo.lock.return_value, audio_mode="required")
    repo.lock.return_value = event
    author = uuid4()
    fortunes.add_fortune(repo, event.id, author, Write(display_text="Здраве"))
    assert repo.admit.call_args.args[2] == author
    repo.propose.assert_not_called()
    repo.open_event.assert_called_once_with(event)
    repo.enqueue_new.assert_called_once_with(event.id)


@pytest.mark.parametrize("role", ["guest", "owner"])
def test_catalog_submission_can_only_submit_selected_entries(role):
    repo = command_repo(CatalogSubmission, role=role)
    event, user = repo.lock.return_value, uuid4()
    ids = uuid4(), uuid4()
    entries = [{"id": uid} for uid in ids]
    repo.lock_catalog.return_value = entries
    repo.fortune_count.return_value = 0
    repo.proposal_count.return_value = 0
    result = fortunes.fill(
        repo, event.id, user, Fill(expected_version=1, builtin_ids=ids)
    )
    repo.lock_catalog.assert_called_once_with(event, ids)
    repo.save_catalog.assert_called_once_with(
        event, entries, user if role == "guest" else None
    )
    assert (result["added"], result["proposed"]) == (
        (0, 2) if role == "guest" else (2, 0)
    )
    assert not hasattr(repo, "admit") and not hasattr(repo, "propose")


@pytest.mark.parametrize("catalog", [False, True])
def test_approval_preserves_source_and_does_not_resubmit(catalog):
    repo = command_repo(ProposalApproval, role="owner")
    event, owner, author, proposal = repo.lock.return_value, uuid4(), uuid4(), uuid4()
    entry = {"display_text": "Здраве", "spoken_text": "Здраве"}
    builtin_id = uuid4() if catalog else None
    repo.proposal.return_value = {**entry, "user_id": author, "builtin_id": builtin_id}
    repo.delete_proposal.return_value = proposal
    repo.fortune_count.return_value = 0
    repo.duplicate.return_value = None
    repo.lock_catalog.return_value = [entry]
    fortunes.approve(repo, event.id, owner, proposal)
    repo.delete_proposal.assert_called_once_with(event.id, proposal)
    repo.open_event.assert_called_once_with(event)
    if catalog:
        repo.lock_catalog.assert_called_once_with(event, (builtin_id,))
        repo.save_catalog.assert_called_once_with(event, [entry], None)
        repo.admit.assert_not_called()
    else:
        assert repo.admit.call_args.args[2] == author
        repo.save_catalog.assert_not_called()
    assert not hasattr(repo, "propose") and not hasattr(repo, "withdraw")


def test_rejection_requires_owner_and_audit_without_admission():
    repo = command_repo(ProposalRejection, role="owner")
    event, owner, proposal = repo.lock.return_value, uuid4(), uuid4()
    repo.delete_proposal.return_value = proposal
    fortunes.reject(repo, event.id, owner, proposal)
    repo.membership.assert_called_once_with(event.group_id, owner, host=True)
    repo.delete_proposal.assert_called_once_with(event.id, proposal)
    repo.audit.assert_called_once_with(
        event.group_id, owner, "fortune.reject", event.id
    )
    assert not hasattr(repo, "admit") and not hasattr(repo, "save_catalog")


def test_withdrawal_only_allows_the_users_own_proposal():
    repo = command_repo(ProposalWithdrawal)
    event, user, proposal = repo.lock.return_value, uuid4(), uuid4()
    repo.withdraw.return_value = proposal
    fortunes.withdraw(repo, event.id, user, proposal)
    repo.withdraw.assert_called_once_with(event.id, proposal, user)
    assert not hasattr(repo, "delete_proposal") and not hasattr(repo, "audit")


def test_author_can_revise_text_and_discard_old_audio_without_removal():
    repo = command_repo(FortuneEditor, role="owner")
    event, author, fortune = repo.lock.return_value, uuid4(), uuid4()
    repo.fortune.return_value = {"author_id": author, "content_version": 2}
    repo.drawn.return_value = False
    repo.duplicate.return_value = None
    data = Revise(display_text="Здраве", content_version=2)
    fortunes.update_fortune(repo, event.id, author, fortune, data)
    assert repo.update.call_args.args[2]["display"] == data.display_text
    repo.discard_assets.assert_called_once_with(event.id, fortune)
    assert not hasattr(repo, "remove")


def test_owner_can_remove_last_piece_and_reset_without_editing():
    repo = command_repo(FortuneRemoval, role="owner")
    event, owner, fortune = repo.lock.return_value, uuid4(), uuid4()
    repo.fortune.return_value = {"author_id": uuid4(), "content_version": 2}
    repo.drawn.return_value = False
    repo.has_fortunes.return_value = False
    fortunes.remove_fortune(repo, event.id, owner, fortune, 2)
    repo.membership.assert_called_once_with(event.group_id, owner, host=True)
    repo.remove.assert_called_once_with(event.id, fortune)
    repo.reset.assert_called_once_with(event.id)
    repo.audit.assert_called_once_with(
        event.group_id, owner, "fortune.remove", event.id
    )
    assert not hasattr(repo, "update") and not hasattr(repo, "enqueue_new")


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
