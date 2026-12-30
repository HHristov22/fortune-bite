"""Authenticated table, member and invitation HTTP endpoints."""

from collections.abc import Sequence
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from domain.entities import group_views as views
from domain.entities.groups import TableSettings
from domain.services.groups import GroupQueries, GroupService
from domain.services.invitations import InvitationQueries, InvitationService
from domain.services.memberships import MembershipQueries, MembershipService
from presentation.dependencies import DB, User
from presentation.inbox import inbox_events
from presentation.schemas.groups import (
    ArchivedGroup,
    AudioOverview,
    CodeInfo,
    DrawCount,
    EditSettings,
    Group,
    Incoming,
    Issued,
    Join,
    Joined,
    Member,
    NewCode,
    NewGroup,
    NewTable,
    Outgoing,
    Recipient,
    Removal,
    TableOverview,
)

router = APIRouter(tags=["groups"])


def get_group_queries(request: Request, db: DB) -> GroupQueries:
    return request.app.state.group_queries(db)


TableViews = Annotated[GroupQueries, Depends(get_group_queries)]


def get_invitations(request: Request, db: DB) -> InvitationService:
    return request.app.state.invitations(db)


Invitations = Annotated[InvitationService, Depends(get_invitations)]


def get_invitation_queries(request: Request, db: DB) -> InvitationQueries:
    return request.app.state.invitation_queries(db)


InvitationViews = Annotated[InvitationQueries, Depends(get_invitation_queries)]


def get_memberships(request: Request, db: DB) -> MembershipService:
    return request.app.state.memberships(db)


Memberships = Annotated[MembershipService, Depends(get_memberships)]


def get_membership_queries(request: Request, db: DB) -> MembershipQueries:
    return request.app.state.membership_queries(db)


MembershipViews = Annotated[MembershipQueries, Depends(get_membership_queries)]


def get_groups(request: Request, db: DB) -> GroupService:
    return request.app.state.groups(db)


Groups = Annotated[GroupService, Depends(get_groups)]


@router.get("/groups", response_model=list[Group])
def list_groups(service: TableViews, user: User) -> Sequence[views.Group]:
    return service.groups(user["id"])


@router.get("/groups/archived", response_model=list[ArchivedGroup])
def archived_groups(service: TableViews, user: User) -> Sequence[views.ArchivedGroup]:
    return service.archived(user["id"])


@router.delete("/groups/{g}", status_code=204)
def delete_group(g: UUID, service: Groups, user: User) -> None:
    service.delete(g, user["id"])


@router.get("/groups/{g}", response_model=Group)
def get_group(g: UUID, service: TableViews, user: User) -> views.Group:
    return service.get(g, user["id"])


@router.get("/groups/{g}/overview", response_model=TableOverview)
def overview(g: UUID, service: TableViews, user: User) -> views.TableOverview:
    return service.overview(g, user["id"])


@router.get("/groups/{g}/counts", response_model=list[DrawCount])
def draw_counts(
    g: UUID, service: TableViews, user: User, event_id: UUID | None = None
) -> Sequence[views.DrawCount]:
    return service.counts(g, user["id"], event_id)


@router.post("/groups", status_code=201, response_model=NewGroup)
def create_group(
    data: NewTable, service: Groups, invitations: Invitations, user: User
) -> views.CreatedGroup:
    settings = TableSettings(
        name=data.name,
        kind=data.kind,
        default_voice_id=data.default_voice_id,
        ends_on=data.ends_on,
        audio_mode=data.audio_mode,
        writer_mode=data.writer_mode,
    )
    return service.create(user["id"], settings, invitations)


@router.patch("/groups/{g}", response_model=Group)
def update_group(
    g: UUID, data: EditSettings, service: Groups, user: User
) -> views.Group:
    return service.rename(g, user["id"], data.name)


@router.post("/groups/{g}/codes", status_code=201, response_model=Issued)
def create_code(
    g: UUID, service: Invitations, user: User, data: NewCode | None = None
) -> views.IssuedCode:
    return service.create_code(g, user["id"])


@router.get("/groups/{g}/codes", response_model=list[CodeInfo])
def list_codes(
    g: UUID, service: InvitationViews, user: User
) -> Sequence[views.ActiveCode]:
    return service.codes(g, user["id"])


@router.delete("/groups/{g}/codes/{i}", status_code=204)
def revoke_code(g: UUID, i: UUID, service: Invitations, user: User) -> None:
    service.revoke_code(g, i, user["id"])


@router.post("/groups/join")
def join(data: Join, service: Invitations, user: User) -> Joined:
    return Joined(group_id=service.join(user["id"], data.code))


@router.get("/groups/{g}/members", response_model=list[Member])
def members(g: UUID, service: MembershipViews, user: User) -> Sequence[views.Member]:
    return service.members(g, user["id"])


@router.delete("/groups/{g}/membership", status_code=204)
def leave_group(g: UUID, service: Memberships, user: User) -> None:
    service.leave(g, user["id"])


@router.patch("/groups/{g}/members/{u}", status_code=204)
def remove_member(
    g: UUID, u: UUID, data: Removal, service: Memberships, user: User
) -> None:
    service.remove(g, user["id"], u)


@router.post("/groups/{g}/invitations", status_code=201, response_model=Outgoing)
def invite(
    g: UUID, data: Recipient, service: Invitations, user: User
) -> views.OutgoingInvitation:
    return service.invite(g, user["id"], data.username)


@router.get("/invitations", response_model=list[Incoming])
def inbox(service: InvitationViews, user: User) -> Sequence[views.IncomingInvitation]:
    return service.incoming(user["id"])


@router.get(
    "/invitations/stream",
    response_class=StreamingResponse,
    responses={
        200: {
            "description": "Private SSE hints. Refresh inbox on sync and tables on ready, tables or access.",
            "content": {"text/event-stream": {"schema": {"type": "string"}}},
        }
    },
)
async def invitation_stream(user: User, request: Request) -> StreamingResponse:
    return StreamingResponse(
        inbox_events(str(user["id"]), request.app.state.inbox_subscription),
        media_type="text/event-stream",
        headers={"X-Accel-Buffering": "no", "Cache-Control": "private, no-store"},
    )


@router.get("/groups/{g}/invitations", response_model=list[Outgoing])
def sent(
    g: UUID, service: InvitationViews, user: User
) -> Sequence[views.OutgoingInvitation]:
    return service.outgoing(g, user["id"])


@router.delete("/groups/{g}/invitations/{i}", status_code=204)
def revoke_invitation(g: UUID, i: UUID, service: Invitations, user: User) -> None:
    service.revoke(g, i, user["id"])


@router.post("/invitations/{i}/accept")
def accept_invitation(i: UUID, service: Invitations, user: User) -> Joined:
    return Joined(group_id=service.respond(i, user["id"], accept=True))


@router.post("/invitations/{i}/decline", status_code=204)
def decline_invitation(i: UUID, service: Invitations, user: User) -> None:
    service.respond(i, user["id"], accept=False)


@router.get("/groups/{g}/audio-status", response_model=AudioOverview)
def audio_overview(g: UUID, service: TableViews, user: User) -> views.AudioOverview:
    return service.audio_overview(g, user["id"])
