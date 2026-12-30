"""The event rules must also work with ordinary values outside SQLAlchemy."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest.mock import create_autospec
from uuid import uuid4

import pytest

from domain.catalog import canonical
from domain.entities.events import (
    Action,
    Edit,
    EventState,
    Fill,
    Revise,
    SetWriters,
    Write,
)
from domain.errors import DomainError, ErrorKind
from domain.interfaces.events import (
    CatalogEvent,
    CatalogReader,
    CatalogSubmission,
    DraftDiscard,
    EventClosure,
    FortuneEditor,
    FortuneRemoval,
    ManagementReader,
    ManualSubmission,
    ProposalApproval,
    ProposalRejection,
    ProposalWithdrawal,
    SettingsEditor,
    WriterPolicy,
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
    repo.duplicate.return_value = False
    return repo


def test_read_only_guest_can_use_a_reader_without_write_operations():
    repo = create_autospec(ManagementReader, instance=True, spec_set=True)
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


@pytest.mark.parametrize("role", ["member", "owner"])
def test_catalog_reader_has_no_access_to_proposals_or_stock(role):
    repo = create_autospec(CatalogReader, instance=True, spec_set=True)
    event, group, user = uuid4(), uuid4(), uuid4()
    now = datetime(2026, 12, 29, tzinfo=UTC)
    repo.catalog_event.return_value = CatalogEvent(
        group, "open", now + timedelta(hours=1)
    )
    repo.now.return_value = now
    repo.membership.return_value = role
    repo.catalog.return_value = [{"id": uuid4(), "added": False}]
    assert events.catalog(repo, event, user) == repo.catalog.return_value
    repo.membership.assert_called_once_with(group, user)
    repo.catalog.assert_called_once_with(event, user, role == "owner")
    assert not hasattr(repo, "proposals") and not hasattr(repo, "summary")


def test_catalog_checks_deadline_after_waiting_for_membership():
    repo = create_autospec(CatalogReader, instance=True, spec_set=True)
    deadline = datetime(2026, 12, 29, tzinfo=UTC)
    repo.catalog_event.return_value = CatalogEvent(uuid4(), "open", deadline)
    repo.now.return_value = deadline - timedelta(seconds=1)

    def reached_deadline(group, actor):
        repo.now.return_value = deadline
        return "member"

    repo.membership.side_effect = reached_deadline
    with pytest.raises(DomainError, match="invalid_state"):
        events.catalog(repo, uuid4(), uuid4())
    repo.catalog.assert_not_called()


@pytest.mark.parametrize(
    "port,operation,command",
    [
        (WriterPolicy, events.change_writers, SetWriters),
        (SettingsEditor, events.edit, Edit),
    ],
)
def test_writer_changes_hold_owner_membership_once(port, operation, command):
    repo = command_repo(port, role="owner")
    event = repo.lock.return_value
    owner = uuid4()
    operation(repo, event.id, owner, command(expected_version=1, writer_mode="all"))
    repo.membership.assert_called_once_with(event.group_id, owner, host=True)
    repo.write_mode.assert_called_once_with(event, "all")
    repo.audit.assert_called_once_with(event.group_id, owner, "event.writers", event.id)


def test_discard_needs_only_lock_membership_clock_audit_and_discard():
    repo = create_autospec(DraftDiscard, instance=True, spec_set=True)
    user = uuid4()
    event = EventState(uuid4(), uuid4(), 1, None, "draft", "required", "lora", "all")
    repo.lock.return_value = event
    events.discard_draft(repo, event.id, user, 1)
    repo.membership.assert_called_once_with(event.group_id, user, host=True)
    repo.audit.assert_called_once_with(event.group_id, user, "draft.discard", event.id)
    repo.discard.assert_called_once_with(event.id)
    assert not hasattr(repo, "summary") and not hasattr(repo, "enqueue")


@pytest.mark.parametrize("status", ["open", "scheduled"])
def test_legacy_close_uses_repository_clock_without_assigning_a_deadline(status):
    repo = command_repo(EventClosure, role="owner")
    event = replace(repo.lock.return_value, status=status, ends_at=None)
    repo.lock.return_value = event
    owner = uuid4()
    result = events.close_event(repo, event.id, owner, Action(expected_version=1))
    repo.close.assert_called_once_with(event.id, repo.now.return_value)
    repo.audit.assert_called_once_with(event.group_id, owner, "event.close", event.id)
    assert result == {"version": 2}
    assert not hasattr(repo, "discard") and not hasattr(repo, "save_settings")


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
        event, entries, user, review=role == "guest"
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
    repo.duplicate.return_value = False
    repo.lock_catalog.return_value = [entry]
    fortunes.approve(repo, event.id, owner, proposal)
    repo.delete_proposal.assert_called_once_with(event.id, proposal)
    repo.open_event.assert_called_once_with(event)
    if catalog:
        repo.lock_catalog.assert_called_once_with(event, (builtin_id,))
        repo.save_catalog.assert_called_once_with(event, [entry], author, review=False)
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
    repo.fortune.return_value = {
        "author_id": author,
        "content_version": 2,
        "source": "manual",
    }
    repo.drawn.return_value = False
    repo.duplicate.return_value = False
    data = Revise(display_text="Здраве", content_version=2)
    fortunes.update_fortune(repo, event.id, author, fortune, data)
    repo.duplicate.assert_called_once_with(event, canonical(data.display_text), fortune)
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
