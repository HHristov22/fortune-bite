from collections.abc import Sequence
from uuid import UUID

from domain.entities.event_views import EventView, FilledEvent, ProposalForApproval
from domain.entities.events import EventState, Fill, Revise, Write
from domain.errors import ErrorKind, conflict, fail, stale
from domain.inputs import ManualValues, manual_values
from domain.interfaces.events import (
    CatalogSelection,
    CatalogSubmission,
    FortuneCapacity,
    FortuneEditor,
    FortuneLookup,
    FortunePublication,
    FortuneRemoval,
    FortuneText,
    ManualAdmission,
    ManualSubmission,
    ProposalApproval,
    ProposalRejection,
    ProposalWithdrawal,
)
from domain.policies.contributions import (
    ADDING,
    MAX_FORTUNES,
    MAX_PROPOSALS,
    requires_approval,
)
from domain.policies.group_access import forbidden, missing
from domain.services.event_access import changed, locked


def fortune_fields(
    repo: FortuneText,
    event: EventState,
    data: Write | Revise,
    exclude: UUID | None = None,
) -> ManualValues:
    if data.expected_audio_mode and data.expected_audio_mode != event.audio_mode:
        conflict(
            "Настройката за звук е променена. Провери я и опитай отново.",
            "changed_audio_mode",
        )
    values = manual_values(data, event.audio_mode)
    if repo.duplicate(event, values["key"], exclude):
        conflict("Такъв късмет вече е добавен.", "duplicate")
    return values


def reserve(repo: FortuneCapacity, event: EventState, size: int) -> None:
    """The event lock serializes additions and publication."""
    if not event.ends_at or event.ends_at <= repo.now():
        conflict("Баницата вече е прибрана.")
    count = repo.fortune_count(event)
    if count + size > MAX_FORTUNES:
        conflict(f"Една баница побира до {MAX_FORTUNES} късмета.", "capacity_full")


def finish_addition(repo: FortunePublication, event: EventState, u: UUID) -> EventView:
    repo.sync_size(event)
    # Admission and opening are atomic. Stock excludes unfinished audio only.
    if event.status not in {"open", "scheduled"}:
        repo.open_event(event)
    if event.audio_mode == "required":
        repo.enqueue_new(event.id)
    return changed(repo, event, u)


def reserve_proposals(pending: int, size: int) -> None:
    if pending + size > MAX_PROPOSALS:
        conflict("Изчакай прегледа на изпратените предложения.", "proposals_full")


def checked_approval(event: EventState, role: str, data: Write | Fill) -> bool:
    review = requires_approval(event.writer_mode, role)
    if data.expected_approval is not None and data.expected_approval != review:
        conflict(
            "Начинът на добавяне е променен. Провери го и опитай отново.",
            "approval_changed",
        )
    return review


def add_fortune(repo: ManualSubmission, e: UUID, u: UUID, data: Write) -> EventView:
    event, role = locked(repo, e, u, ADDING)
    review = checked_approval(event, role, data)
    reserve(repo, event, 1)
    values = fortune_fields(repo, event, data)
    if review:
        reserve_proposals(repo.proposal_count(e), 1)
        repo.propose(event, values, u)
        return changed(repo, event, u)
    return admit(repo, event, values, author=u, actor=u)


def admit(
    repo: ManualAdmission,
    event: EventState,
    values: ManualValues,
    *,
    author: UUID,
    actor: UUID,
) -> EventView:
    repo.admit(event, values, author)
    return finish_addition(repo, event, actor)


def approve(repo: ProposalApproval, e: UUID, u: UUID, p: UUID) -> EventView:
    event, _ = locked(repo, e, u, ADDING, owner=True)
    proposal = repo.proposal(e, p)
    if not proposal:
        missing()
    repo.membership(event.group_id, proposal["user_id"])
    reserve(repo, event, 1)
    # Revalidate against current settings; rollback restores the proposal on failure.
    if not repo.delete_proposal(e, p):
        missing()
    if proposal["builtin_id"] is not None:
        insert_catalog(
            repo,
            event,
            (proposal["builtin_id"],),
            contributor=proposal["user_id"],
            approved=proposal,
        )
        return finish_addition(repo, event, u)
    values = fortune_fields(
        repo,
        event,
        Write(display_text=proposal["display_text"]),
    )
    return admit(repo, event, values, author=proposal["user_id"], actor=u)


def reject(repo: ProposalRejection, e: UUID, u: UUID, p: UUID) -> EventView:
    event, _ = locked(repo, e, u, ADDING, owner=True)
    if not repo.delete_proposal(e, p):
        missing()
    repo.audit(event.group_id, u, "fortune.reject", e)
    return changed(repo, event, u)


def withdraw(repo: ProposalWithdrawal, e: UUID, u: UUID, p: UUID) -> EventView:
    event, _ = locked(repo, e, u, ADDING | {"draft"})
    if not repo.withdraw(e, p, u):
        missing()
    return changed(repo, event, u)


def check_undrawn(
    repo: FortuneLookup, e: UUID, f: UUID, version: int, *, author: UUID | None = None
) -> None:
    fortune = repo.fortune(e, f)
    if not fortune:
        missing()
    if author is not None and (
        fortune["source"] != "manual" or fortune["author_id"] != author
    ):
        forbidden()
    if repo.drawn(e, f):
        conflict("Това парче вече е изтеглено.", "already_drawn")
    if version != fortune["content_version"]:
        stale(fortune["content_version"])


def update_fortune(
    repo: FortuneEditor, e: UUID, u: UUID, f: UUID, data: Revise
) -> EventView:
    event, role = locked(repo, e, u, ADDING)
    if requires_approval(event.writer_mode, role):
        forbidden()
    check_undrawn(repo, e, f, data.content_version, author=u)
    values = fortune_fields(repo, event, data, f)
    repo.update(e, f, values)
    # Delete only the old version's assets. Object deletion is queued by PostgreSQL.
    repo.discard_assets(e, f)
    return finish_addition(repo, event, u)


def remove_fortune(
    repo: FortuneRemoval, e: UUID, u: UUID, f: UUID, version: int
) -> EventView:
    event, _ = locked(repo, e, u, ADDING, owner=True)
    check_undrawn(repo, e, f, version)
    repo.remove(e, f)
    repo.sync_size(event)
    repo.audit(event.group_id, u, "fortune.remove", event.id)
    if not repo.has_fortunes(e):
        repo.reset(e)
    return changed(repo, event, u)


def insert_catalog(
    repo: CatalogSelection,
    event: EventState,
    ids: Sequence[UUID],
    *,
    contributor: UUID,
    review: bool = False,
    approved: ProposalForApproval | None = None,
    versions: tuple[tuple[UUID, int], ...] | None = None,
) -> None:
    selected = repo.lock_catalog(event, ids)
    if versions is not None and dict(versions) != {
        item["id"]: item["content_version"] for item in selected
    }:
        conflict("Каталогът се промени. Избери късметите отново.", "catalog_changed")
    if len(selected) != len(ids) or (
        approved is not None
        and (
            selected[0]["display_text"] != approved["display_text"]
            or selected[0]["spoken_text"] != approved["spoken_text"]
        )
    ):
        conflict(
            "Избран късмет вече е добавен или не е наличен. Обнови избора.",
            "catalog_changed",
        )
    repo.save_catalog(event, selected, contributor, review=review)


def fill(repo: CatalogSubmission, e: UUID, u: UUID, data: Fill) -> FilledEvent:
    event, role = locked(repo, e, u, ADDING, data)
    review = checked_approval(event, role, data)
    size = len(data.builtin_ids)
    if len(set(data.builtin_ids)) != size:
        fail(ErrorKind.INVALID_INPUT, "duplicate", "Избери всеки късмет само веднъж.")
    reserve(repo, event, size)
    if review:
        reserve_proposals(repo.proposal_count(e), size)
    insert_catalog(
        repo,
        event,
        data.builtin_ids,
        contributor=u,
        review=review,
        versions=data.builtin_versions,
    )
    if review:
        return {**changed(repo, event, u), "added": 0, "proposed": size}
    return {**finish_addition(repo, event, u), "added": size, "proposed": 0}
