"""A caller may use all declared names, omit defaults and pass positional arguments."""

import asyncio
import inspect
from collections.abc import Mapping
from dataclasses import is_dataclass
from types import ModuleType
from typing import (
    TYPE_CHECKING,
    Any,
    Literal,
    TypeAliasType,
    get_args,
    get_origin,
    get_type_hints,
    is_typeddict,
)
from unittest.mock import Mock
from uuid import uuid4

import pytest
from sqlalchemy.engine import RowMapping
from sqlalchemy.orm import Session

from data import auth_credentials
from data.audio import playback
from data.database import runtime
from data.database.auth import AuthTransactions
from data.repositories.accounts import AccountRepository
from data.repositories.audio import PostgresAudioRepository
from data.repositories.auth_codes import ChallengeRepository
from data.repositories.auth_sessions import SessionRepository
from data.repositories.draws import PostgresDrawRepository
from data.repositories.events import PostgresEventRepository
from data.repositories.feedback import PostgresFeedbackOutbox
from data.repositories.groups import PostgresGroupRepository
from data.repositories.invitations import PostgresInvitationRepository
from data.repositories.memberships import PostgresMembershipRepository
from domain.interfaces import audio, auth, draws, events, feedback, groups
from domain.interfaces.transactions import UnitOfWork
from domain.services.audio import AudioService
from domain.services.invitations import InvitationService

if TYPE_CHECKING:
    from datetime import datetime
    from typing import assert_type
    from uuid import UUID

    from domain.entities.events import EventState
    from domain.services.event_access import locked

    def _check_event_lock(repo: events.EventLock, event: UUID, user: UUID) -> None:
        snapshot, role = locked(repo, event, user, {"open"})
        assert_type(snapshot, EventState)
        assert_type(snapshot.ends_at, datetime | None)
        assert_type(role, str)

    def _check_results(
        events_repo: events.EventSummary,
        audio_repo: audio.AudioRepository,
        reader: draws.DrawReader,
        e: UUID,
        u: UUID,
    ) -> None:
        assert_type(events_repo.summary(e, u)["ends_at"], datetime | None)
        assert_type(events_repo.summary(e, u)["remaining"], int)
        assert_type(audio_repo.versions(e)[0]["asset_id"], UUID | None)
        assert_type(reader.results(e, u)[0]["request_id"], UUID)
        assert_type(reader.archive(e)[0]["audio_url"], None)

    # FastAPI resolves the dependency at runtime. Check each declared port in mypy too.
    _challenges: type[auth.ChallengeAccounts] = AccountRepository
    _credentials: type[auth.CredentialStore] = AccountRepository
    _profiles: type[auth.ProfileStore] = AccountRepository
    _registration: type[auth.RegistrationStore] = AccountRepository
    _lookup: type[auth.UsernameLookup] = AuthTransactions
    _sessions: type[auth.SessionStore] = SessionRepository
    _codes: type[auth.ChallengeStore] = ChallengeRepository
    _passwords: auth.Passwords = auth_credentials
    _signatures: auth.Signatures = auth_credentials
    _audio: type[audio.AudioRepository] = PostgresAudioRepository
    _playback: audio.RecordingReader = playback
    _read_draws: type[draws.DrawReader] = PostgresDrawRepository
    _write_draws: type[draws.DrawWriter] = PostgresDrawRepository
    _read_groups: type[groups.GroupReader] = PostgresGroupRepository
    _write_groups: type[groups.GroupWriter] = PostgresGroupRepository
    _issuer: type[groups.InvitationIssuer] = InvitationService
    _read_invites: type[groups.InvitationReader] = PostgresInvitationRepository
    _write_invites: type[groups.InvitationRepository] = PostgresInvitationRepository
    _read_members: type[groups.MembershipReader] = PostgresMembershipRepository
    _write_members: type[groups.MembershipRepository] = PostgresMembershipRepository
    _outbox: type[feedback.FeedbackOutbox] = PostgresFeedbackOutbox
    _transaction: type[UnitOfWork] = Session

    _list_events: type[events.EventList] = PostgresEventRepository
    _management: type[events.ManagementReader] = PostgresEventRepository
    _contributions: type[events.ContributionsReader] = PostgresEventRepository
    _catalog_reader: type[events.CatalogReader] = PostgresEventRepository
    _change_writers: type[events.WriterPolicy] = PostgresEventRepository
    _edit: type[events.SettingsEditor] = PostgresEventRepository
    _collect: type[events.EventCollection] = PostgresEventRepository
    _prepare: type[events.EventPreparation] = PostgresEventRepository
    _text_only: type[events.TextOnlySwitch] = PostgresEventRepository
    _publish: type[events.EventPublication] = PostgresEventRepository
    _close: type[events.EventClosure] = PostgresEventRepository
    _discard_draft: type[events.DraftDiscard] = PostgresEventRepository
    _manual: type[events.ManualSubmission] = PostgresEventRepository
    _catalog: type[events.CatalogSubmission] = PostgresEventRepository
    _approval: type[events.ProposalApproval] = PostgresEventRepository
    _rejection: type[events.ProposalRejection] = PostgresEventRepository
    _withdrawal: type[events.ProposalWithdrawal] = PostgresEventRepository
    _editor: type[events.FortuneEditor] = PostgresEventRepository
    _removal: type[events.FortuneRemoval] = PostgresEventRepository

ADAPTERS: dict[type, type | ModuleType] = {
    auth.ChallengeAccounts: AccountRepository,
    auth.CredentialStore: AccountRepository,
    auth.ProfileStore: AccountRepository,
    auth.RegistrationStore: AccountRepository,
    auth.UsernameLookup: AuthTransactions,
    auth.SessionStore: SessionRepository,
    auth.ChallengeStore: ChallengeRepository,
    auth.Passwords: auth_credentials,
    auth.Signatures: auth_credentials,
    audio.AudioRepository: PostgresAudioRepository,
    audio.RecordingReader: playback,
    draws.DrawReader: PostgresDrawRepository,
    draws.DrawWriter: PostgresDrawRepository,
    groups.GroupReader: PostgresGroupRepository,
    groups.GroupWriter: PostgresGroupRepository,
    groups.InvitationIssuer: InvitationService,
    groups.InvitationReader: PostgresInvitationRepository,
    groups.InvitationRepository: PostgresInvitationRepository,
    groups.MembershipReader: PostgresMembershipRepository,
    groups.MembershipRepository: PostgresMembershipRepository,
    events.EventList: PostgresEventRepository,
    events.ManagementReader: PostgresEventRepository,
    events.ContributionsReader: PostgresEventRepository,
    events.CatalogReader: PostgresEventRepository,
    events.WriterPolicy: PostgresEventRepository,
    events.SettingsEditor: PostgresEventRepository,
    events.EventCollection: PostgresEventRepository,
    events.EventPreparation: PostgresEventRepository,
    events.TextOnlySwitch: PostgresEventRepository,
    events.EventPublication: PostgresEventRepository,
    events.EventClosure: PostgresEventRepository,
    events.DraftDiscard: PostgresEventRepository,
    events.ManualSubmission: PostgresEventRepository,
    events.CatalogSubmission: PostgresEventRepository,
    events.ProposalApproval: PostgresEventRepository,
    events.ProposalRejection: PostgresEventRepository,
    events.ProposalWithdrawal: PostgresEventRepository,
    events.FortuneEditor: PostgresEventRepository,
    events.FortuneRemoval: PostgresEventRepository,
    feedback.FeedbackOutbox: PostgresFeedbackOutbox,
    UnitOfWork: Session,
}


def _check_contract(hint: object, location: str) -> None:
    """Catch open-ended rows even inside pages, sequences and nullable aliases."""
    if isinstance(hint, TypeAliasType):
        _check_contract(hint.__value__, location)
    elif is_typeddict(hint) or is_dataclass(hint):
        for name, field in get_type_hints(hint).items():
            _check_contract(field, f"{location}.{name}")
    elif get_origin(hint) is not Literal:
        assert (get_origin(hint) or hint) not in (
            Any,
            object,
            Mapping,
            dict,
            RowMapping,
        ), location
        for arg in get_args(hint):
            _check_contract(arg, location)


@pytest.mark.parametrize("port", list(ADAPTERS), ids=lambda port: port.__name__)
def test_adapter_accepts_protocol_calls(port):
    adapter = ADAPTERS[port]
    for name, method in inspect.getmembers(port, inspect.isfunction):
        if name.startswith("_"):
            continue
        implementation = getattr(adapter, name)
        for func in (method, implementation):
            for field, hint in get_type_hints(func).items():
                _check_contract(hint, f"{func.__qualname__}.{field}")
        target = inspect.signature(implementation)
        assert target.return_annotation is not inspect.Signature.empty, name
        assert all(
            param.annotation is not inspect.Parameter.empty
            for param in target.parameters.values()
            if param.name != "self"
        ), name
        params = list(inspect.signature(method).parameters.values())[1:]
        for named, omit_defaults in [(True, False), (True, True), (False, False)]:
            args = [None] if inspect.isclass(adapter) else []
            kwargs: dict[str, None] = {}
            for p in params:
                if omit_defaults and p.default is not inspect.Parameter.empty:
                    continue
                if p.kind == p.KEYWORD_ONLY or (named and p.kind != p.POSITIONAL_ONLY):
                    kwargs[p.name] = None
                else:
                    args.append(None)
            try:
                target.bind(*args, **kwargs)
            except TypeError as error:
                pytest.fail(
                    f"{port.__name__}.{name} -> {adapter.__name__}{target}: {error}"
                )


@pytest.mark.parametrize("scheduled", [False, True])
def test_playback_repair_commits_only_a_new_job(scheduled):
    repo = Mock(spec_set=audio.AudioRepository)
    repo.repair.return_value = scheduled
    work = Mock(spec_set=UnitOfWork)
    service = AudioService(repo, playback, work, lambda row: True)
    event, row = uuid4(), {"asset_id": uuid4(), "object_key": "missing.mp3"}
    fortune = uuid4()
    row.update(status="ready", fortune_id=fortune)
    repo.versions.return_value = [row]
    repo.available.return_value = True
    key, missing = service.playback(event, fortune)
    assert key == row["object_key"]
    work.commit.assert_not_called()
    missing()
    repo.repair.assert_called_once_with(event, row)
    assert work.commit.call_count == int(scheduled)


@pytest.mark.parametrize(
    "read_only, active, commits", [(True, True, 0), (False, False, 0), (False, True, 1)]
)
def test_request_scope_only_commits_an_active_write(
    monkeypatch, read_only, active, commits
):
    db = Mock(spec_set=Session)
    db.in_transaction.return_value = active
    monkeypatch.setattr(runtime, "Session", lambda engine: db)

    async def request():
        async with runtime.get_db(read_only=read_only) as session:
            assert session is db

    asyncio.run(request())
    assert db.commit.call_count == commits
    db.close.assert_called_once_with()
