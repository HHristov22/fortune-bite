"""Domain behavior at the transaction boundary without a server or database."""

from datetime import UTC, datetime, timedelta
from unittest.mock import Mock, call
from uuid import uuid4

import pytest

from domain.entities.groups import InvitationCode
from domain.errors import DomainError, ErrorKind
from domain.interfaces.draws import DrawEvent, DrawReader, DrawWriter
from domain.interfaces.groups import (
    GroupReader,
    GroupWriter,
    InvitationReader,
    InvitationRepository,
    MembershipReader,
    MembershipRepository,
)
from domain.interfaces.transactions import UnitOfWork
from domain.services.draws import DrawQueries, DrawService, draw_window
from domain.services.groups import GroupQueries, GroupService
from domain.services.invitations import InvitationQueries, InvitationService
from domain.services.memberships import MembershipQueries, MembershipService

START = datetime(2030, 1, 1, tzinfo=UTC)
END = START + timedelta(days=1)
EVENT = DrawEvent("scheduled", "Europe/Sofia", "Празник", START, END, None)


@pytest.mark.parametrize(
    ("now", "status", "can_draw"),
    [
        (START - timedelta(microseconds=1), "scheduled", False),
        (START, "open", True),
        (END - timedelta(microseconds=1), "open", True),
        (END, "closed", False),
    ],
)
def test_draw_window_includes_start_and_excludes_end(now, status, can_draw):
    window = draw_window(EVENT, now)
    assert window.status == status
    assert window.open_now is can_draw
    assert window.deadline == END + timedelta(days=90)


def test_retry_after_closure_never_selects_another_fortune():
    e, actor, request_id = uuid4(), uuid4(), uuid4()
    repo = Mock(spec_set=DrawWriter)
    work = Mock(spec_set=UnitOfWork)
    repo.event.return_value = EVENT
    repo.now.return_value = END
    repo.existing.return_value = {"id": uuid4(), "display_text": "Здраве"}
    choose = Mock()
    result, created = DrawService(repo, work, choose).draw(e, actor, request_id)
    assert not created and result == repo.existing.return_value
    repo.event.assert_called_once_with(e, actor, lock=True)
    repo.transition.assert_called_once_with(e, "closed")
    repo.existing.assert_called_once_with(e, actor, request_id)
    work.commit.assert_called_once()
    choose.assert_not_called()
    repo.allocate.assert_not_called()


def test_deadline_crossed_during_write_prevents_allocation():
    e, actor, request_id, piece = uuid4(), uuid4(), uuid4(), uuid4()
    repo = Mock(spec_set=DrawWriter)
    work = Mock(spec_set=UnitOfWork)
    repo.event.return_value = EVENT
    repo.now.return_value = END - timedelta(microseconds=1)
    repo.existing.return_value = None
    repo.hidden.return_value = False
    repo.available.return_value = [piece]
    repo.allocate.return_value = False
    with pytest.raises(DomainError) as error:
        DrawService(repo, work).draw(e, actor, request_id)
    assert error.value.detail["code"] == "not_open"
    repo.allocate.assert_called_once_with(e, actor, request_id, piece)
    work.commit.assert_not_called()


def test_ownership_rechecked_after_waiting_for_delete_lock():
    g, actor = uuid4(), uuid4()
    repo = Mock(spec_set=GroupWriter)
    repo.deletion_role.side_effect = ["owner", "member"]
    repo.lock_for_deletion.return_value = True
    with pytest.raises(DomainError) as error:
        GroupService(repo).delete(g, actor)
    assert error.value.kind is ErrorKind.FORBIDDEN
    assert repo.method_calls == [
        call.deletion_role(g, actor, lock=False),
        call.lock_for_deletion(g),
        call.deletion_role(g, actor, lock=True),
    ]


def test_departing_owner_must_have_a_successor_before_deactivation():
    g, actor = uuid4(), uuid4()
    repo = Mock(spec_set=MembershipRepository)
    repo.membership.return_value = "owner"
    repo.pass_ownership.side_effect = DomainError(
        ErrorKind.CONFLICT,
        {"code": "group_owner", "message": "На трапезата няма друг човек."},
    )
    with pytest.raises(DomainError) as error:
        MembershipService(repo).leave(g, actor)
    assert error.value.detail["code"] == "group_owner"
    repo.membership.assert_called_once_with(g, actor, lock=True)
    repo.deactivate.assert_not_called()
    repo.audit.assert_not_called()


def test_existing_member_can_retry_an_exhausted_legacy_code():
    g, actor = uuid4(), uuid4()
    repo = Mock(spec_set=InvitationRepository)
    repo.code_group.return_value = g
    repo.active_code.return_value = InvitationCode(uuid4(), max_uses=1, uses=1)
    repo.activate.return_value = False
    assert InvitationService(repo).join(actor, "Legacy") == g
    repo.active_code.assert_called_once_with(g, actor, "Legacy")
    repo.increment_uses.assert_not_called()
    repo.audit.assert_not_called()


def test_expired_lookup_requires_no_writable_repository():
    repo = Mock(spec_set=DrawReader)
    repo.event.return_value = EVENT
    repo.now.return_value = END + timedelta(days=91)
    e, actor = uuid4(), uuid4()
    with pytest.raises(DomainError, match="expired"):
        DrawQueries(repo).mine(e, actor)
    assert repo.method_calls == [call.event(e, actor, lock=False), call.now()]


def test_refused_draw_only_commits_a_real_transition():
    for status in ("open", "closed"):
        repo = Mock(spec_set=DrawWriter)
        work = Mock(spec_set=UnitOfWork)
        repo.event.return_value = DrawEvent(
            status, "Europe/Sofia", "Празник", START, END, None
        )
        repo.now.return_value = END + timedelta(days=91)
        with pytest.raises(DomainError, match="expired"):
            DrawService(repo, work).draw(uuid4(), uuid4(), uuid4())
        assert (
            work.commit.call_count
            == repo.transition.call_count
            == int(status == "open")
        )
        repo.allocate.assert_not_called()


def test_lists_accept_read_capabilities_only():
    g, actor = uuid4(), uuid4()
    groups = Mock(spec_set=GroupReader)
    groups.groups.return_value = []
    assert GroupQueries(groups).groups(actor) == []
    invitations = Mock(spec_set=InvitationReader)
    invitations.incoming.return_value = []
    assert InvitationQueries(invitations).incoming(actor) == []
    members = Mock(spec_set=MembershipReader)
    members.members.return_value = []
    assert MembershipQueries(members).members(g, actor) == []
    members.membership.assert_called_once_with(g, actor)


def test_repeat_releases_the_allocation_lock_before_response_validation():
    repo = Mock(spec_set=DrawWriter)
    repo.event.return_value = DrawEvent(
        "open", "Europe/Sofia", "Празник", START, END, None
    )
    repo.now.return_value = START
    repo.existing.return_value = {"id": uuid4()}
    work = Mock(spec_set=UnitOfWork)
    result, created = DrawService(repo, work).draw(uuid4(), uuid4(), uuid4())
    assert result == repo.existing.return_value and not created
    repo.transition.assert_not_called()
    repo.allocate.assert_not_called()
    work.commit.assert_called_once_with()
