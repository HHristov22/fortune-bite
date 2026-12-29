from collections.abc import Sequence
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Request, Response

from domain.entities.event_views import (
    CatalogChoice,
    ContributionsView,
    EventListing,
    EventView,
    FilledEvent,
    ManagementView,
)
from domain.interfaces import events as ports
from domain.services import events, fortunes
from presentation.dependencies import DB, User
from presentation.schemas.event_commands import (
    Action,
    Collect,
    Edit,
    Fill,
    Publish,
    Revise,
    SetWriters,
    Write,
)
from presentation.schemas.events import (
    ArchivePage,
    CatalogItem,
    Contributions,
    Event,
    Filled,
    Management,
)

router = APIRouter(tags=["events"])


def repository(request: Request, db: DB):
    return request.app.state.events(db)


EventList = Annotated[ports.EventList, Depends(repository)]
ManagementReader = Annotated[ports.ManagementReader, Depends(repository)]
ContributionsReader = Annotated[ports.ContributionsReader, Depends(repository)]
CatalogReader = Annotated[ports.CatalogReader, Depends(repository)]
WriterPolicy = Annotated[ports.WriterPolicy, Depends(repository)]
SettingsEditor = Annotated[ports.SettingsEditor, Depends(repository)]
EventCollection = Annotated[ports.EventCollection, Depends(repository)]
EventPreparation = Annotated[ports.EventPreparation, Depends(repository)]
TextOnlySwitch = Annotated[ports.TextOnlySwitch, Depends(repository)]
EventPublication = Annotated[ports.EventPublication, Depends(repository)]
EventClosure = Annotated[ports.EventClosure, Depends(repository)]
DraftDiscard = Annotated[ports.DraftDiscard, Depends(repository)]
ManualSubmission = Annotated[ports.ManualSubmission, Depends(repository)]
ProposalApproval = Annotated[ports.ProposalApproval, Depends(repository)]
ProposalRejection = Annotated[ports.ProposalRejection, Depends(repository)]
ProposalWithdrawal = Annotated[ports.ProposalWithdrawal, Depends(repository)]
FortuneEditor = Annotated[ports.FortuneEditor, Depends(repository)]
FortuneRemoval = Annotated[ports.FortuneRemoval, Depends(repository)]
CatalogSubmission = Annotated[ports.CatalogSubmission, Depends(repository)]


@router.get("/groups/{g}/events", response_model=list[Event] | ArchivePage)
def list_events(
    g: UUID,
    repo: EventList,
    user: User,
    view: Literal["current", "past"] | None = None,
    before: UUID | None = None,
) -> EventListing:
    return events.list_events(repo, g, user["id"], view, before)


@router.get("/events/{e}/manage", response_model=Management)
def management(e: UUID, repo: ManagementReader, user: User) -> ManagementView:
    return events.management(repo, e, user["id"])


@router.put("/events/{e}/writers", response_model=Event)
def change_writers(
    e: UUID, data: SetWriters, repo: WriterPolicy, user: User
) -> EventView:
    return events.change_writers(repo, e, user["id"], data.to_domain())


@router.patch("/events/{e}", response_model=Event)
def edit(e: UUID, data: Edit, repo: SettingsEditor, user: User) -> EventView:
    return events.edit(repo, e, user["id"], data.to_domain())


@router.post("/events/{e}/collect", response_model=Event)
def collect(e: UUID, data: Collect, repo: EventCollection, user: User) -> EventView:
    return events.collect(repo, e, user["id"], data.to_domain())


@router.get("/events/{e}/contributions/me", response_model=Contributions)
def contributions(e: UUID, repo: ContributionsReader, user: User) -> ContributionsView:
    return events.contributions(repo, e, user["id"])


@router.post("/events/{e}/fortunes", status_code=201, response_model=Event)
def add_fortune(e: UUID, data: Write, repo: ManualSubmission, user: User) -> EventView:
    return fortunes.add_fortune(repo, e, user["id"], data.to_domain())


@router.post("/events/{e}/proposals/{p}/approve", response_model=Event)
def approve(e: UUID, p: UUID, repo: ProposalApproval, user: User) -> EventView:
    return fortunes.approve(repo, e, user["id"], p)


@router.post("/events/{e}/proposals/{p}/reject", response_model=Event)
def reject(e: UUID, p: UUID, repo: ProposalRejection, user: User) -> EventView:
    return fortunes.reject(repo, e, user["id"], p)


@router.delete("/events/{e}/proposals/{p}", response_model=Event)
def withdraw(e: UUID, p: UUID, repo: ProposalWithdrawal, user: User) -> EventView:
    return fortunes.withdraw(repo, e, user["id"], p)


@router.patch("/events/{e}/fortunes/{f}", response_model=Event)
def update_fortune(
    e: UUID, f: UUID, data: Revise, repo: FortuneEditor, user: User
) -> EventView:
    return fortunes.update_fortune(repo, e, user["id"], f, data.to_domain())


@router.delete("/events/{e}/fortunes/{f}", response_model=Event)
def remove_fortune(
    e: UUID,
    f: UUID,
    repo: FortuneRemoval,
    user: User,
    if_match: Annotated[str, Header(pattern=r'^(?:[0-9]{1,19}|"[0-9]{1,19}")$')],
) -> EventView:
    return fortunes.remove_fortune(repo, e, user["id"], f, int(if_match.strip('"')))


@router.get("/events/{e}/catalog", response_model=list[CatalogItem])
def catalog(e: UUID, repo: CatalogReader, user: User) -> Sequence[CatalogChoice]:
    return events.catalog(repo, e, user["id"])


@router.post("/events/{e}/fill-builtin", response_model=Filled)
def fill(e: UUID, data: Fill, repo: CatalogSubmission, user: User) -> FilledEvent:
    return fortunes.fill(repo, e, user["id"], data.to_domain())


@router.post(
    "/events/{e}/prepare", response_model=Event, responses={202: {"model": Event}}
)
def prepare(
    e: UUID, data: Action, repo: EventPreparation, user: User, response: Response
) -> EventView:
    result = events.prepare(repo, e, user["id"], data.to_domain())
    if result["status"] == "preparing":
        response.status_code = 202
    return result


@router.post("/events/{e}/text-only", response_model=Event)
def text_only(e: UUID, data: Action, repo: TextOnlySwitch, user: User) -> EventView:
    return events.text_only(repo, e, user["id"], data.to_domain())


@router.post("/events/{e}/publish", response_model=Event)
def publish(e: UUID, data: Publish, repo: EventPublication, user: User) -> EventView:
    return events.publish(repo, e, user["id"], data.to_domain())


@router.post("/events/{e}/close", response_model=Event)
def close(
    e: UUID,
    data: Action,
    repo: EventClosure,
    user: User,
    background: BackgroundTasks,
    request: Request,
) -> EventView:
    result = events.close_event(repo, e, user["id"], data.to_domain())
    if result["audio_mode"] == "required":
        background.add_task(request.app.state.drain_after_close)
    return result


@router.delete("/events/{e}/draft", status_code=204)
def discard_draft(
    e: UUID,
    repo: DraftDiscard,
    user: User,
    if_match: Annotated[str, Header(pattern=r'^(?:[0-9]{1,19}|"[0-9]{1,19}")$')],
) -> None:
    events.discard_draft(repo, e, user["id"], int(if_match.strip('"')))
