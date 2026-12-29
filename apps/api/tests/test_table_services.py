"""Domain behavior at the transaction boundary without a server or database."""

from datetime import UTC, datetime, timedelta
from unittest.mock import Mock, call
from uuid import uuid4

import pytest

from domain.entities.groups import InvitationCode
from domain.errors import DomainError, ErrorKind
from domain.interfaces.draws import DrawEvent, DrawRepository
from domain.interfaces.groups import (
    GroupRepository,
    InvitationRepository,
    MembershipRepository,
)
from domain.services.draws import DrawService, draw_window
from domain.services.groups import GroupService
from domain.services.invitations import InvitationService
from domain.services.memberships import MembershipService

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
    repo = Mock(spec_set=DrawRepository)
    repo.event.return_value = EVENT
    repo.now.return_value = END
    repo.existing.return_value = {"id": uuid4(), "display_text": "Здраве"}
    choose = Mock()
    result, created = DrawService(repo, choose).draw(e, actor, request_id)
    assert not created and result == repo.existing.return_value
    repo.event.assert_called_once_with(e, actor, lock=True)
    repo.transition.assert_called_once_with(e, "closed")
    repo.existing.assert_called_once_with(e, actor, request_id)
    repo.commit.assert_called_once()
    choose.assert_not_called()
    repo.allocate.assert_not_called()


def test_deadline_crossed_during_write_prevents_allocation():
    e, actor, request_id, piece = uuid4(), uuid4(), uuid4(), uuid4()
    repo = Mock(spec_set=DrawRepository)
    repo.event.return_value = EVENT
    repo.now.return_value = END - timedelta(microseconds=1)
    repo.existing.return_value = None
    repo.hidden.return_value = False
    repo.available.return_value = [piece]
    repo.allocate.return_value = False
    with pytest.raises(DomainError) as error:
        DrawService(repo).draw(e, actor, request_id)
    assert error.value.detail["code"] == "not_open"
    repo.allocate.assert_called_once_with(e, actor, request_id, piece)
    repo.commit.assert_not_called()


def test_ownership_rechecked_after_waiting_for_delete_lock():
    g, actor = uuid4(), uuid4()
    repo = Mock(spec_set=GroupRepository)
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
        ErrorKind.CONFLICT, {"code": "group_owner"}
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
