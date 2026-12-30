"""Read models shared by table, membership and invitation operations."""

from datetime import datetime
from typing import Literal, TypedDict
from uuid import UUID

from domain.entities.event_views import (
    EventStatus,
    EventView,
    FortuneView,
    ManagementView,
    ProposalView,
)
from domain.entities.stock import Stock
from domain.voice_selection import Voice


class NearestEvent(Stock):
    id: UUID
    title: str
    starts_at: datetime
    status: Literal["open", "scheduled"]


class TableRole(TypedDict):
    role: Literal["owner", "member"]
    role_label: Literal["Чорбаджия", "Чорбаджийка", "Гост", "Гостенка"]


class TableHeader(TableRole):
    id: UUID
    name: str
    kind: Literal["family", "friends", "community"]
    has_legacy: bool


class TableDetails(TableHeader):
    default_voice_id: Voice
    occasion_status: EventStatus | None
    nearest_event: NearestEvent | None


class Group(TableDetails):
    event_id: UUID | None


class CreatedGroup(TableDetails):
    event_id: UUID
    code: str


class ArchivedGroup(TypedDict):
    id: UUID
    name: str
    archived_at: datetime


class GroupIdentity(TableRole):
    username: str
    first_name: str
    last_name: str
    avatar_id: int


class Member(GroupIdentity):
    id: UUID


class DrawCount(GroupIdentity):
    draw_count: int


class AudioOverview(TypedDict):
    ready: int
    pending: int
    failed: int
    voices: int
    synced: datetime | None


class IssuedCode(TypedDict):
    id: UUID
    code: str


class InvitationReceipt(TypedDict):
    id: UUID
    expires_at: datetime


class ActiveCode(InvitationReceipt):
    created_by: str


class IncomingInvitation(InvitationReceipt):
    group_id: UUID
    group_name: str
    invited_by: str


class OutgoingInvitation(InvitationReceipt):
    username: str


class TableSnapshot(TypedDict):
    group: TableHeader
    event: EventView | None
    counts: list[DrawCount]
    fortunes: list[FortuneView]
    proposals: list[ProposalView]
    as_of: datetime


class TableOverview(TypedDict):
    group: TableHeader
    event: ManagementView | None
    counts: list[DrawCount]
    can_draw: bool
