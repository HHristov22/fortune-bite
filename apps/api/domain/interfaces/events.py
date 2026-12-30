"""Transaction-scoped capabilities used by event queries and commands."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from domain.entities.event_views import (
    CatalogChoice,
    CatalogEntry,
    EventListing,
    EventView,
    FortuneVersion,
    FortuneView,
    MemberCounts,
    ProposalForApproval,
    ProposalView,
    ReadableEvent,
    SettingsUpdate,
)
from domain.entities.events import EventState
from domain.inputs import ManualValues
from domain.occasion import AudioMode, WriterMode


class EventMembership(Protocol):
    def membership(self, g: UUID, u: UUID, *, host: bool = False) -> str: ...


class EventList(EventMembership, Protocol):
    def list_events(
        self, g: UUID, u: UUID, view: str | None, before: UUID | None
    ) -> EventListing: ...


class EventSummary(Protocol):
    def summary(self, e: UUID, u: UUID) -> EventView: ...


class EventDetails(EventMembership, EventSummary, Protocol):
    def readable(self, e: UUID) -> ReadableEvent | None: ...
    def proposals(self, e: UUID, u: UUID, owner: bool) -> Sequence[ProposalView]: ...


class ManagementReader(EventDetails, Protocol):
    def member_counts(self, e: UUID, group_id: UUID) -> MemberCounts: ...
    def fortunes(self, e: UUID, u: UUID, owner: bool) -> Sequence[FortuneView]: ...


class ContributionsReader(EventDetails, Protocol):
    def by_author(self, e: UUID, u: UUID) -> Sequence[FortuneView]: ...


@dataclass(frozen=True, slots=True)
class CatalogEvent:
    group_id: UUID
    status: str
    ends_at: datetime | None


class CatalogReader(EventMembership, Protocol):
    def catalog_event(self, e: UUID) -> CatalogEvent | None: ...
    def now(self) -> datetime: ...
    def catalog(self, e: UUID, u: UUID, owner: bool) -> Sequence[CatalogChoice]: ...


class EventLock(EventMembership, Protocol):
    def lock(self, e: UUID) -> EventState | None: ...
    def now(self) -> datetime: ...


class EventChange(EventSummary, Protocol):
    def advance(self, event: EventState, status: str | None) -> UUID | None: ...


class EventAccess(EventLock, EventChange, Protocol):
    """Lock a versioned event, apply the change and return its new summary."""


class EventAudit(Protocol):
    def audit(self, g: UUID, u: UUID, action: str, e: UUID) -> None: ...


class AuditedEvent(EventAccess, EventAudit, Protocol):
    pass


class EventValidation(Protocol):
    def has_fortunes(self, e: UUID) -> bool: ...
    def now(self) -> datetime: ...


class EventStock(AuditedEvent, EventValidation, Protocol):
    def sync_size(self, event: EventState) -> None: ...


class WriterChange(EventAudit, Protocol):
    def write_mode(self, event: EventState, mode: WriterMode) -> None: ...


class WriterPolicy(EventAccess, WriterChange, Protocol):
    pass


class SettingsEditor(WriterPolicy, EventValidation, Protocol):
    def has_private_text(self, e: UUID) -> int | None: ...
    def save_settings(self, e: UUID, values: SettingsUpdate) -> None: ...
    def check_voice(self, voice: str, mode: AudioMode) -> None: ...


class EventCollection(EventAccess, Protocol):
    def invalidate(self, e: UUID) -> None: ...


class TextOnlySwitch(EventCollection, Protocol):
    def text_only(self, e: UUID) -> None: ...


class EventPreparation(EventAccess, EventValidation, Protocol):
    def check_voice(self, voice: str, mode: AudioMode) -> None: ...
    def spoken(self, event: EventState) -> Iterable[str]: ...
    def sync_size(self, event: EventState) -> None: ...
    def prepare(self, e: UUID) -> None: ...
    def enqueue(self, e: UUID) -> bool: ...


class EventPublication(EventAccess, EventValidation, Protocol):
    def ready(self, e: UUID) -> bool: ...
    def start(self, e: UUID, now: datetime) -> None: ...


class EventClosure(AuditedEvent, Protocol):
    def close(self, e: UUID, when: datetime) -> None: ...


class DraftDiscard(EventLock, EventAudit, Protocol):
    def discard(self, e: UUID) -> None: ...


class FortuneText(Protocol):
    def duplicate(self, event: EventState, key: str, exclude: UUID | None) -> bool: ...


class FortuneCapacity(Protocol):
    def now(self) -> datetime: ...
    def fortune_count(self, event: EventState) -> int: ...


class FortunePublication(EventAccess, Protocol):
    """Keep opening, size and recording work in the same versioned write."""

    def sync_size(self, event: EventState) -> None: ...
    def open_event(self, event: EventState) -> None: ...
    def enqueue_new(self, e: UUID) -> None: ...


class ManualAdmission(FortunePublication, Protocol):
    def admit(self, event: EventState, values: ManualValues, author: UUID) -> None: ...


class CatalogSelection(Protocol):
    def lock_catalog(
        self, event: EventState, ids: Sequence[UUID]
    ) -> Sequence[CatalogEntry]: ...
    def save_catalog(
        self,
        event: EventState,
        selected: Sequence[CatalogEntry],
        contributor: UUID,
        *,
        review: bool,
    ) -> None: ...


class SubmissionCapacity(FortuneCapacity, Protocol):
    def proposal_count(self, e: UUID) -> int: ...


class ManualSubmission(SubmissionCapacity, ManualAdmission, FortuneText, Protocol):
    def propose(self, event: EventState, values: ManualValues, u: UUID) -> None: ...


class CatalogSubmission(
    SubmissionCapacity, FortunePublication, CatalogSelection, Protocol
):
    pass


class ProposalDecision(Protocol):
    def delete_proposal(self, e: UUID, p: UUID) -> UUID | None: ...


class ProposalApproval(
    ProposalDecision,
    FortuneCapacity,
    ManualAdmission,
    FortuneText,
    CatalogSelection,
    Protocol,
):
    """Either source may be approved, but no new suggestion can be proposed."""

    def proposal(self, e: UUID, p: UUID) -> ProposalForApproval | None: ...


class ProposalRejection(AuditedEvent, ProposalDecision, Protocol):
    pass


class ProposalWithdrawal(EventAccess, Protocol):
    def withdraw(self, e: UUID, p: UUID, u: UUID) -> UUID | None: ...


class FortuneLookup(Protocol):
    def fortune(self, e: UUID, f: UUID) -> FortuneVersion | None: ...
    def drawn(self, e: UUID, f: UUID) -> bool: ...


class FortuneEditor(FortunePublication, FortuneLookup, FortuneText, Protocol):
    def update(self, e: UUID, f: UUID, values: ManualValues) -> None: ...
    def discard_assets(self, e: UUID, f: UUID) -> None: ...


class FortuneRemoval(EventStock, FortuneLookup, Protocol):
    def remove(self, e: UUID, f: UUID) -> None: ...
    def reset(self, e: UUID) -> None: ...
