"""Group, membership and invitation contracts."""

from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from domain.occasion import AudioMode, WriterMode, default_last_day
from presentation.schemas.events import Management
from presentation.schemas.inputs import Input, Voice, calendar_day

Kind = Literal["family", "friends", "community"]
Role = Literal["owner", "member"]
RoleLabel = Literal["Чорбаджия", "Чорбаджийка", "Гост", "Гостенка"]
Name = Annotated[str, Field(min_length=1, max_length=100)]


class Settings(Input):
    name: Name
    kind: Kind = "family"
    default_voice_id: Voice = "lora"


class NewTable(Settings):
    ends_on: date = Field(default_factory=default_last_day)
    audio_mode: AudioMode = "required"
    writer_mode: WriterMode = "review"

    validate_day = field_validator("ends_on", mode="before")(calendar_day)


class EditSettings(Input):
    name: Name


class NearestEvent(BaseModel):
    id: UUID
    title: str
    starts_at: datetime
    status: Literal["open", "scheduled"]
    total: int
    remaining: int
    pending: int
    failed: int


class GroupIdentity(BaseModel):
    role: Role
    role_label: RoleLabel
    username: str
    first_name: str
    last_name: str
    avatar_id: int = Field(ge=1, le=20)


class DrawCount(GroupIdentity):
    draw_count: int


class Group(Settings):
    event_id: UUID | None
    occasion_status: str | None
    has_legacy: bool
    nearest_event: NearestEvent | None
    id: UUID
    role: Role
    role_label: RoleLabel


class ArchivedGroup(BaseModel):
    id: UUID
    name: str
    archived_at: datetime


class NewGroup(Group):
    event_id: UUID
    code: str


class Join(Input):
    code: str = Field(min_length=1, max_length=128)


class Joined(BaseModel):
    group_id: UUID
    status: Literal["active"] = "active"


class NewCode(Input):
    pass


class Issued(BaseModel):
    id: UUID
    code: str


class CodeInfo(BaseModel):
    id: UUID
    created_by: str
    expires_at: datetime


class Member(GroupIdentity):
    id: UUID


class Removal(Input):
    action: Literal["remove"]


class Recipient(Input):
    username: str = Field(pattern=r"^@?[A-Za-z]{3}[0-9]{4}$")


class Outgoing(BaseModel):
    id: UUID
    username: str
    expires_at: datetime


class Incoming(BaseModel):
    id: UUID
    group_id: UUID
    group_name: str
    invited_by: str = Field(description="First and last name of the sender")
    expires_at: datetime


class AudioOverview(BaseModel):
    ready: int
    pending: int
    failed: int
    voices: int
    synced: datetime | None


class TableHeader(BaseModel):
    id: UUID
    name: str
    kind: Kind
    role: Role
    role_label: RoleLabel
    has_legacy: bool


class TableOverview(BaseModel):
    group: TableHeader
    event: Management | None
    counts: list[DrawCount]
    can_draw: bool
