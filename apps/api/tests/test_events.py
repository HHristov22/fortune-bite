"""Transactional event invariants, visibility and calendar deadlines on PostgreSQL."""

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import pytest
from event_clock import set_historical_event
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from test_groups import household, race

from data.database import runtime as core
from data.inbox_stream import subscribe
from data.projections import ProjectionError
from data.repositories import events as event_sql
from data.repositories.catalog import import_catalog
from domain.entities.event_views import EventView
from presentation.inbox import inbox_events
from presentation.routers import draws, events


@pytest.fixture(scope="module", autouse=True)
def loaded():
    assert core.local
    with core.engine.begin() as conn:
        assert import_catalog(conn) == import_catalog(conn) == 10
        assert conn.execute(
            text("""SELECT count(*),count(DISTINCT normalized_key)
            FROM builtin_fortunes WHERE active""")
        ).one() == (10, 10)


def draft_group(host, name):
    """Recreate a pre-existing, undated draft without a second creation endpoint."""
    group = check(host.post("/groups", json={"name": name}), 201)
    with core.engine.begin() as conn:
        set_historical_event(
            conn,
            text("UPDATE events SET status='draft',ends_at=NULL WHERE id=:e"),
            {"e": group["event_id"]},
        )
    return group


@pytest.fixture
def party():
    with household(events.router, draws.router) as (clients, users):
        host = clients["maria"]
        group = draft_group(host, "Христови")
        for actor in ["hristo", "yana", "guest", "outsider"]:
            assert (
                clients[actor]
                .post("/groups/join", json={"code": group["code"]})
                .is_success
            )
        path = "/groups/" + group["id"]
        yield (
            clients,
            {name: str(row["id"]) for name, row in users.items()},
            path,
            "/events/" + group["event_id"],
        )


def check(response, status=200):
    assert response.status_code == status, response.text
    return response.json()


def version(host, path):
    return check(host.get(path + "/manage"))["version"]


def action(host, path, step, **kwargs):
    if step == "fill-builtin" and "builtin_ids" not in kwargs:
        catalog = host.get(path + "/catalog")
        count = kwargs.pop("count", 1)
        kwargs["builtin_ids"] = (
            [item["id"] for item in catalog.json() if not item["added"]][:count]
            if catalog.is_success
            else [str(uuid4())]
        )
    return host.post(
        path + "/" + step, json={"expected_version": version(host, path), **kwargs}
    )


def start(party, **options):
    clients, _, _, path = party
    host = clients["maria"]
    data = {
        "expected_version": 1,
        "audio_mode": "text_only",
        "ends_on": (datetime.now(UTC) + timedelta(days=2)).date().isoformat(),
        **options,
    }
    assert check(host.patch(path, json=data))["status"] == "collecting"
    return host


def write(client, path, value):
    return client.post(path + "/fortunes", json={"display_text": value})


def remove_member(party, actor):
    clients, users, group, _ = party
    result = clients["maria"].patch(
        group + "/members/" + users[actor], json={"action": "remove"}
    )
    assert result.status_code == 204


@pytest.mark.parametrize("removed", [True, False])
def test_rename_after_departure_stays_private_even_after_deletion(party, removed):
    clients, _, group, path = party
    host, former = start(party), clients["guest"]
    check(write(host, path, "Успех!"), 201)
    draw = check(former.post(path + "/draw", json={}), 201)
    if removed:
        remove_member(party, "guest")
    else:
        assert former.delete(group + "/membership").status_code == 204
    check(host.patch(group, json={"name": "Новото име"}))

    def assert_private():
        [result] = check(former.get("/history"))
        assert result["title"] == result["group_name"] == "Трапеза"
        assert not result["accessible"] and result["audio_url"] is None
        assert result["draw_id"] == draw["draw_id"]
        assert result["display_text"] == draw["display_text"]
        assert result["author_name"] == draw["author_name"]

    assert_private()
    assert host.delete(group).status_code == 204
    assert_private()


@pytest.mark.parametrize("catalog", [False, True])
def test_saving_draft_deadline_enables_adding_without_publication(party, catalog):
    clients, _, group, path = party
    host, guest = clients["maria"], clients["guest"]
    [details] = check(guest.get(group + "/events"))
    assert not details["can_write"]
    assert not check(guest.get(path + "/contributions/me"))["can_add"]
    assert write(host, path, "Още няма дата").status_code == 409
    assert action(host, path, "fill-builtin").status_code == 409
    start(party)
    details = check(host.get(path + "/manage"))
    assert details["can_write"] and details["version"] == 2
    assert check(guest.get(path + "/contributions/me"))["can_add"]
    if catalog:
        opened = check(action(host, path, "fill-builtin"))
    else:
        opened = check(write(host, path, "Събираме се!"), 201)
    assert opened["status"] == "open" and opened["remaining"] == 1


def test_legacy_collect_after_saving_deadline_is_idempotent(party):
    _, _, _, path = party
    host = start(party)
    result = check(action(host, path, "collect"))
    assert result["version"] == 2 and result["status"] == "collecting"
    assert action(host, path, "collect", draft=True).status_code == 409


def test_mixed_and_visibility(party):
    clients, ids, group, path = party
    host, member, friend = clients["maria"], clients["hristo"], clients["yana"]
    assert host.patch(group, json={"default_voice_id": "yavor"}).status_code == 422
    details = check(host.get(path + "/manage"))
    assert details["target_count"] == 0 and details["voice_id"] == "lora"
    assert details["member_count"] == 5 and details["drawn_count"] == 0
    assert "participant_ids" not in details and "is_participant" not in details
    assert check(member.get(group + "/events"))[0]["status"] == "draft"
    assert not check(member.get(path + "/contributions/me"))["can_manage"]
    assert member.get(path + "/me").status_code == 404
    assert member.post(path + "/draw", json={}).status_code == 404
    counts = check(member.get(group + "/counts?event_id=" + details["id"]))
    assert [row["draw_count"] for row in counts] == [0] * 5
    # Outdated clients cannot restore a restrictive draw list.
    assert (
        host.patch(
            path, json={"expected_version": 1, "participant_ids": [ids["maria"]]}
        ).status_code
        == 422
    )
    start(party)
    assert host.post(path + "/collect", json={"expected_version": 1}).status_code == 409
    assert (
        member.post(
            path + "/fortunes", json={"display_text": "Тест", "author_id": ids["maria"]}
        ).status_code
        == 422
    )
    assert (
        member.post(
            path + "/fill-builtin",
            json={
                "expected_version": version(host, path),
                "builtin_ids": [str(uuid4())],
            },
        ).status_code
        == 409
    )
    assert not check(member.get(path + "/manage"))["is_owner"]
    check(writers(host, path, "all"))
    check(write(member, path, "Прекрасна година!"), 201)
    assert write(friend, path, " ПРЕКРАСНА  година! ").status_code == 409
    check(write(friend, path, "Лято в планината!"), 201)
    guest = clients["guest"]
    member_view = check(host.get(path + "/contributions/me"))
    assert (
        member_view["can_add"]
        and member_view["can_manage"]
        and not member_view["fortunes"]
    )
    mine = check(member.get(path + "/contributions/me"))
    assert mine["count"] == 2 and len(mine["fortunes"]) == 1
    assert mine["fortunes"][0]["author_id"] == ids["hristo"]
    url = path + "/fortunes/" + mine["fortunes"][0]["id"]
    data = {"display_text": "Щастлива година!", "content_version": 1}
    assert host.patch(url, json=data).status_code == 403
    assert guest.delete(url, headers={"If-Match": "1"}).status_code == 403
    check(writers(host, path, "review"))
    assert member.patch(url, json=data).status_code == 403
    check(writers(host, path, "all"))
    check(member.patch(url, json=data))
    assert member.patch(url, json=data).status_code == 409
    assert host.delete(url, headers={"If-Match": "1"}).status_code == 409
    assert check(host.delete(url, headers={"If-Match": '"2"'}))["count"] == 1
    check(write(member, path, "Пътуване до Нова Зеландия!"), 201)
    check(write(member, path, "Дълга ваканция!"), 201)
    assert action(host, path, "publish", mode="now").status_code == 409
    extra = check(member.get(path + "/contributions/me"))["fortunes"][0]["id"]
    target = path + "/fortunes/" + extra
    for mode in ("review", "all"):
        check(writers(host, path, mode))
        assert member.delete(target, headers={"If-Match": "1"}).status_code == 403
    check(host.delete(target, headers={"If-Match": "1"}))
    assert check(action(host, path, "fill-builtin", count=2))["added"] == 2
    fortunes = check(host.get(path + "/manage"))["fortunes"]
    assert (
        sum(
            f["source"] == "builtin" and f["author_id"] == ids["maria"]
            for f in fortunes
        )
        == 2
    )
    assert {f["author_id"] for f in fortunes if f["source"] == "manual"} == {
        ids["hristo"],
        ids["yana"],
    }

    assert check(host.get(path + "/manage"))["status"] == "open"
    assert check(member.get("/groups"))[0]["nearest_event"]["status"] == "open"
    assert check(guest.get("/groups"))[0]["nearest_event"]["status"] == "open"
    assert check(guest.get(path + "/manage"))["fortunes"] == []
    assert friend.patch(url, json=data).status_code == 404
    assert action(host, path, "collect", confirm=True).status_code == 409
    guest_view = check(guest.get(path + "/contributions/me"))
    assert guest_view["can_add"] and guest_view["fortunes"] == []
    assert check(action(host, path, "close"))["status"] == "closed"


def writers(host, path, mode):
    return host.put(
        path + "/writers",
        json={
            "writer_mode": mode,
            "expected_version": version(host, path),
        },
    )


@pytest.mark.parametrize("change", ["all", "review", "new_owner"])
def test_manual_submission_checks_confirmed_action_under_lock(party, change):
    clients, _, group, path = party
    before = "all" if change == "review" else "review"
    host = start(party, audio_mode="required", writers={"writer_mode": before})
    client = clients["guest"]
    if change == "new_owner":
        assert host.delete(group + "/membership").status_code == 204
        client = next(
            c
            for c in clients.values()
            if c != host and check(c.get(path + "/manage"))["is_owner"]
        )
    else:
        check(writers(host, path, change))
    data = {"display_text": "Пази мечтите си!", "expected_approval": before == "review"}
    current_version = version(client, path)
    result = check(client.post(path + "/fortunes", json=data), 409)
    assert result["detail"]["code"] == "approval_changed"
    details = check(client.get(path + "/manage"))
    assert details["version"] == current_version
    assert not details["proposals"] and details["count"] == 0
    with core.engine.connect() as conn:
        assert not conn.scalar(
            text("SELECT 1 FROM audio_assets WHERE event_id=:e"), {"e": details["id"]}
        )
    data["expected_approval"] = not data["expected_approval"]
    check(client.post(path + "/fortunes", json=data), 201)
    saved = check(client.get(path + "/manage"))
    assert bool(saved["proposals"]) == data["expected_approval"]
    assert saved["pending"] == (0 if data["expected_approval"] else 1)


def test_catalog_requires_new_confirmation_on_inheriting_table(party):
    clients, _, group, path = party
    host, guest = start(party), clients["guest"]
    for other in ("hristo", "yana", "outsider"):
        remove_member(party, other)
    route = path + "/fill-builtin"
    data = {
        "expected_version": version(guest, path),
        "expected_approval": True,
        "builtin_ids": [check(guest.get(path + "/catalog"))[0]["id"]],
    }
    assert host.delete(group + "/membership").status_code == 204
    assert version(guest, path) == data["expected_version"]
    error = check(guest.post(route, json=data), 409)
    assert error["detail"]["code"] == "approval_changed"
    data["expected_approval"] = False
    submitted = check(guest.post(route, json=data))
    assert submitted["added"] == 1 and submitted["proposed"] == 0


def test_source_mode_follows_actual_texts_and_audit_is_selective(party):
    _, _, group, path = party
    host = start(party, writers={"writer_mode": "all"})
    details = check(host.get(path + "/manage"))
    assert "writing_host_id" not in details
    assert details["source_mode"] == "mixed" and details["count"] == 0
    check(writers(host, path, "review"))
    check(writers(host, path, "review"))
    assert check(write(host, path, "Здраве!"), 201)["source_mode"] == "manual"
    manual = check(host.get(path + "/manage"))["fortunes"][0]
    assert check(action(host, path, "fill-builtin"))["source_mode"] == "mixed"
    remaining = check(
        host.delete(path + "/fortunes/" + manual["id"], headers={"If-Match": "1"})
    )
    assert remaining["source_mode"] == "builtin" and remaining["count"] == 1
    assert check(host.get(group + "/events"))[0]["source_mode"] == "builtin"

    assert check(host.get(path + "/manage"))["status"] == "open"
    check(action(host, path, "close"))
    with core.engine.connect() as conn:
        actions = conn.scalars(
            text("SELECT action FROM audit_log WHERE event_id=:event ORDER BY id"),
            {"event": details["id"]},
        ).all()
    assert actions == [
        "event.writers",
        "event.writers",
        "fortune.remove",
        "event.close",
    ]


def test_review_follows_active_owner_not_legacy_creator(party):
    clients, ids, _, path = party
    host = start(party)
    event = check(host.get(path + "/manage"))
    with core.engine.begin() as conn:
        conn.execute(
            text("UPDATE events SET created_by=:former_admin WHERE id=:event"),
            {"event": event["id"], "former_admin": ids["hristo"]},
        )
    assert (
        check(write(clients["hristo"], path, "Бивш администратор"), 201)["count"] == 0
    )
    check(write(host, path, "Само Чорбаджията"), 201)


def test_last_slot(party):
    clients, _, _, path = party
    host = start(party, writers={"writer_mode": "all"})
    check(write(host, path, "Първо парче"), 201)
    with core.engine.begin() as conn:
        conn.execute(
            text("""INSERT INTO fortunes(event_id,group_id,author_id,display_text,spoken_text,normalized_key)
          SELECT e.id,e.group_id,e.created_by,'Текст '||i,'Текст '||i,encode(sha256(convert_to('текст '||i,'UTF8')),'hex')
          FROM events e CROSS JOIN generate_series(1,198) i WHERE e.id=:event"""),
            {"event": path.split("/")[-1]},
        )
    assert action(host, path, "fill-builtin", count=2).status_code == 409
    statuses = race(
        lambda: write(clients["yana"], path, "Пътешествие!"),
        lambda: write(clients["hristo"], path, "Здраве!"),
    )
    assert statuses == [201, 409]
    assert check(host.get(path + "/manage"))["count"] == 200


def test_moderation_and_open_access(party):
    clients, ids, _, path = party
    host = start(party)
    user = clients["hristo"]
    other = clients["guest"]
    initial = check(user.get(path + "/contributions/me"))
    assert (
        initial["writer_mode"] == "review"
        and initial["can_add"]
        and not initial["can_manage"]
    )
    assert writers(user, path, "all").status_code == 403
    assert writers(host, path, "selected").status_code == 422
    assert check(write(user, path, "Здраве!"), 201)["count"] == 0
    assert write(other, path, "  ЗДРАВЕ! ").status_code == 409
    assert check(other.get(path + "/manage"))["proposals"] == []
    assert action(other, path, "prepare").status_code == 403
    pending = check(host.get(path + "/manage"))["proposals"]
    assert len(pending) == 1 and pending[0]["display_text"] == "Здраве!"
    assert check(user.get(path + "/contributions/me"))["proposals"] == pending
    post = path + "/proposals/" + pending[0]["id"]
    assert user.post(post + "/approve").status_code == 403
    assert other.post(post + "/reject").status_code == 403
    assert other.delete(post).status_code == 404
    assert race(
        lambda: host.post(post + "/approve"), lambda: host.post(post + "/approve")
    ) == [200, 404]
    mine = check(user.get(path + "/manage"))
    assert (
        not mine["proposals"]
        and mine["count"] == 1
        and mine["fortunes"][0]["author_id"] == ids["hristo"]
    )
    piece = path + "/fortunes/" + mine["fortunes"][0]["id"]
    assert (
        user.patch(
            piece, json={"display_text": "Подменено", "content_version": 1}
        ).status_code
        == 403
    )
    selection = check(action(user, path, "fill-builtin"))
    assert selection["added"] == 0 and selection["proposed"] == 1
    proposal = check(user.get(path + "/manage"))["proposals"][0]
    check(user.delete(path + "/proposals/" + proposal["id"]))

    assert check(host.get(path + "/manage"))["status"] == "open"
    assert check(other.post(path + "/draw", json={}), 201)["display_text"] == "Здраве!"
    check(write(user, path, "Ново предложение"), 201)
    proposal = check(host.get(path + "/manage"))["proposals"][0]
    assert check(other.get(path + "/manage"))["remaining"] == 0
    assert (
        check(host.post(path + "/proposals/" + proposal["id"] + "/approve"))[
            "remaining"
        ]
        == 1
    )
    assert (
        check(user.post(path + "/draw", json={}), 201)["display_text"]
        == "Ново предложение"
    )
    check(write(user, path, "Няма да влезе"), 201)
    proposal = check(host.get(path + "/manage"))["proposals"][0]
    assert (
        check(host.post(path + "/proposals/" + proposal["id"] + "/reject"))["remaining"]
        == 0
    )
    assert not check(user.get(path + "/manage"))["proposals"]
    check(write(user, path, "Оттеглям"), 201)
    proposal = check(user.get(path + "/manage"))["proposals"][0]
    check(user.delete(path + "/proposals/" + proposal["id"]))
    check(writers(host, path, "all"))
    assert check(write(user, path, "Свободно!"), 201)["remaining"] == 1
    assert check(action(other, path, "fill-builtin"))["remaining"] == 2
    assert [
        row["source"] for row in check(other.get(path + "/manage"))["fortunes"]
    ] == ["builtin"]
    assert action(user, path, "close").status_code == 403
    check(action(host, path, "close"))
    assert {
        f["display_text"]
        for f in check(host.get(path + "/archive"))
        if f["source"] == "manual"
    } == {"Здраве!", "Ново предложение", "Свободно!"}


def test_guest_cannot_override_review_and_pending_text_stays_private(party):
    clients, _, base, path = party
    user = clients["hristo"]
    host = clients["maria"]
    assert user.post(base + "/events", json={"title": "Празник"}).status_code == 405
    assert (
        user.patch(
            path, json={"expected_version": 1, "writers": {"writer_mode": "all"}}
        ).status_code
        == 403
    )
    check(
        host.patch(
            path,
            json={
                "expected_version": 1,
                "ends_on": (datetime.now(UTC) + timedelta(days=2)).date().isoformat(),
                "audio_mode": "text_only",
            },
        )
    )
    check(action(host, path, "collect"))
    check(write(user, path, "Скрито"), 201)
    proposal = check(host.get(path + "/manage"))["proposals"][0]
    check(action(host, path, "collect", confirm=True, draft=True))
    assert (
        host.patch(
            path,
            json={"expected_version": version(user, path), "audio_mode": "required"},
        ).status_code
        == 409
    )
    check(action(host, path, "collect"))
    check(writers(host, path, "all"))
    assert check(host.get(path + "/manage"))["count"] == 0
    remove_member(party, "hristo")
    assert (
        host.post(path + "/proposals/" + proposal["id"] + "/approve").status_code == 404
    )


def test_proposals_enter_speech_queue_only_after_approval(party):
    clients, _, _, path = party
    host = start(party, audio_mode="required")
    check(
        clients["hristo"].post(
            path + "/fortunes",
            json={"display_text": "12 месеца!"},
        ),
        201,
    )
    proposal = check(host.get(path + "/manage"))["proposals"][0]
    assert proposal["display_text"] == "12 месеца!"
    assert "spoken_text" not in proposal
    assert action(host, path, "prepare").status_code == 409
    check(host.post(path + "/proposals/" + proposal["id"] + "/approve"))
    assert check(host.get(path + "/manage"))["pending"] == 1


def test_text_fallback(party):
    _, _, _, path = party
    host = start(party, audio_mode="required")
    assert action(host, path, "prepare").status_code == 409
    check(write(host, path, "Подарък!"), 201)

    fallback = check(action(host, path, "text-only"))
    assert fallback["audio_mode"] == "text_only" and fallback["status"] == "open"
    assert check(host.get(path + "/manage"))["status"] == "open"
    assert check(host.post(path + "/draw", json={}), 201)["audio_url"] is None


def test_requires_calendar_date_and_publishes_immediately(party):
    clients, _, _, path = party
    host = clients["maria"]
    assert action(host, path, "collect").status_code == 409
    for invalid in (
        {"starts_at": "2032-03-28T03:30:00+02:00"},
        {"ends_at": "2032-03-28T03:30:00+02:00"},
        {"timezone": "Europe/Sofia"},
        {"ends_on": "2032-03-28T00:00:00Z"},
        {"ends_on": "2032-02-31"},
        {"ends_on": "2020-01-01"},
        {"ends_on": "9999-12-31"},
        {"ends_on": None},
        {"ends_on": 2000000000},
    ):
        assert (
            host.patch(path, json={"expected_version": 1, **invalid}).status_code == 422
        )
    start(party)
    assert check(action(host, path, "fill-builtin", count=4))["added"] == 4

    assert action(host, path, "publish", mode="scheduled").status_code == 422
    published = check(host.get(path + "/manage"))
    assert published["status"] == "open"
    assert check(action(host, path, "fill-builtin", count=2))["remaining"] == 6
    expanded = check(write(host, path, "Допълнение!"), 201)
    assert expanded["source_mode"] == "mixed" and expanded["target_count"] == 7
    assert expanded["status"] == "open"


@pytest.mark.parametrize(("month", "utc_hour"), [(3, 21), (10, 22)])
def test_end_is_next_midnight_sofia_on_dst_transition(party, month, utc_hour):
    clients, _, _, path = party
    host = clients["maria"]
    last = datetime(datetime.now(UTC).year + 2, month, 31, tzinfo=UTC)
    transition = last - timedelta(days=(last.weekday() + 1) % 7)
    data = {"expected_version": 1, "ends_on": transition.date().isoformat()}
    event = check(host.patch(path, json=data))
    assert event["starts_at"] is None and event["timezone"] == "Europe/Sofia"
    assert datetime.fromisoformat(event["ends_at"]) == transition.replace(hour=utc_hour)


def test_removed_author_does_not_block_drawing(party):
    clients, ids, group, path = party
    host = start(party, writers={"writer_mode": "all"})
    check(write(clients["hristo"], path, "Късмет!"), 201)

    assert host.patch(
        group + "/members/" + ids["hristo"], json={"action": "remove"}
    ).is_success
    assert check(host.get(path + "/manage"))["member_count"] == 4
    assert action(host, path, "collect").status_code == 409

    assert check(host.get(path + "/manage"))["status"] == "open"
    assert clients["hristo"].post(path + "/draw", json={}).status_code == 404
    assert (
        check(clients["guest"].post(path + "/draw", json={}), 201)["display_text"]
        == "Късмет!"
    )
    assert (
        check(host.get(path + "/manage"))["fortunes"][0]["author_id"] == ids["hristo"]
    )


def test_required_audio_tracks_pending_and_edit_invalidates_audio(party):
    clients, _, _, path = party
    host = start(party, audio_mode="required")
    assert write(host, path, "［］").status_code == 422
    check(write(host, path, "［Здраве!］"), 201)
    assert (
        check(host.get(path + "/manage"))["fortunes"][0]["display_text"]
        == "［Здраве!］"
    )
    assert check(host.get(path + "/manage"))["status"] == "open"
    participant = check(clients["hristo"].get(path + "/contributions/me"))
    assert participant["status"] == "open" and participant["can_add"]
    assert participant["fortunes"] == []
    assert check(clients["yana"].get(path + "/contributions/me")) == participant
    assert action(host, path, "publish", mode="now").status_code == 409
    assert host.post(path + "/draw", json={}).status_code == 409
    piece = check(host.get(path + "/manage"))["fortunes"][0]
    check(
        host.patch(
            path + "/fortunes/" + piece["id"],
            json={"display_text": "Друг текст!", "content_version": 1},
        )
    )
    with core.engine.connect() as conn:
        assert conn.execute(
            text("""SELECT j.status,a.status FROM jobs j JOIN audio_assets a ON j.asset_id=a.id
            WHERE event_id=:e"""),
            {"e": path.split("/")[-1]},
        ).one() == ("queued", "pending")


def test_builtin_result_and_expiry(party):
    clients, _, group, path = party
    host = start(party)
    check(action(host, path, "fill-builtin"))

    assert check(host.get(path + "/manage"))["status"] == "open"
    assert check(clients["guest"].get(path + "/me"))["can_draw"]
    result = check(host.post(path + "/draw", json={}), 201)
    assert result["source"] == "builtin" and result["author_name"] == "Тест Потребител"
    assert check(host.get(path + "/me"))["result"] == result
    assert not check(clients["guest"].get("/history"))
    check(action(host, path, "close"))
    assert check(clients["guest"].get(path + "/archive")) == [
        {
            "display_text": result["display_text"],
            "author_name": "Тест Потребител",
            "recipient_name": None,
            "source": "builtin",
            "audio_url": None,
        }
    ]
    with core.engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE events SET closed_at=now()-interval '91 days',purge_after=now()-interval '1 day' WHERE id=:e"
            ),
            {"e": path.split("/")[-1]},
        )
    assert host.get(path + "/manage").status_code == 404
    assert host.get(path + "/archive").status_code == 404
    assert not check(host.get(group + "/events"))
    assert len(check(host.get("/history"))) == 1


def test_counts_isolate_occasions_and_tables_even_with_identical_names(party):
    clients, users, table, first = party
    host = clients["maria"]
    other = draft_group(host, "Христови")
    second_table = "/groups/" + other["id"]
    check(clients["hristo"].post("/groups/join", json={"code": other["code"]}))

    # Historical multi-occasion tables remain readable after migration.
    with core.engine.begin() as conn:
        legacy = conn.scalar(
            text("""INSERT INTO events(group_id,created_by,title,target_count,voice_id,model_revision,legacy_extra)
            SELECT group_id,created_by,title,target_count,voice_id,model_revision,true
            FROM events WHERE id=:e RETURNING id"""),
            {"e": first.split("/")[-1]},
        )

    def serve(base, path, pieces):
        start((clients, users, base, path))
        check(action(host, path, "fill-builtin", count=pieces))

        assert check(host.get(path + "/manage"))["status"] == "open"
        for _ in range(pieces):
            check(
                clients["hristo"].post(
                    path + "/draw", json={"request_id": str(uuid4())}
                ),
                201,
            )

    def counts(base, path=None):
        suffix = "?event_id=" + path.split("/")[-1] if path else ""
        return clients["hristo"].get(base + "/counts" + suffix)

    second = "/events/" + str(legacy)
    serve(table, second, 1)
    assert [row["draw_count"] for row in check(counts(table, first))] == [0] * 5
    serve(table, first, 2)
    # The older draft was served last. All three views must agree.
    assert check(host.get(table))["nearest_event"]["id"] == first.split("/")[-1]
    assert check(host.get(table + "/events"))[0]["id"] == first.split("/")[-1]
    assert sum(row["draw_count"] for row in check(counts(table))) == 2
    check(action(host, first, "close"))
    third = "/events/" + other["event_id"]
    serve(second_table, third, 3)
    for base, path, expected in [
        (table, first, 2),
        (table, second, 1),
        (table, None, 1),
        (second_table, None, 3),
    ]:
        assert sum(row["draw_count"] for row in check(counts(base, path))) == expected
    assert (
        counts(table, third).status_code
        == counts(second_table, first).status_code
        == 404
    )


def test_replenishment_and_group_privacy(party):
    clients, _, group, path = party
    host = start(party)
    member = clients["hristo"]
    check(action(host, path, "fill-builtin", count=2))

    assert check(host.get(path + "/manage"))["status"] == "open"
    assert check(write(member, path, "Изчаква"), 201)["count"] == 2
    initial = check(member.get(group))["nearest_event"]
    assert initial["total"] == initial["remaining"] == 2
    for pending in [1, 0]:
        check(member.post(path + "/draw", json={"request_id": str(uuid4())}), 201)
        nearest = check(member.get(group))["nearest_event"]
        assert nearest["remaining"] == pending and nearest["total"] == 2
        assert check(member.get(group + "/events"))[0]["remaining"] == pending
    assert check(host.get(path + "/manage"))["drawn_count"] == 1
    assert not check(host.get(path + "/me"))["results"]
    counts = check(member.get(group + "/counts"))
    assert check(clients["guest"].get(group + "/counts")) == counts
    assert len(counts) == 5
    assert all(
        set(item)
        == {
            "username",
            "first_name",
            "last_name",
            "avatar_id",
            "role",
            "role_label",
            "draw_count",
        }
        for item in counts
    )
    assert sorted(item["draw_count"] for item in counts) == [0, 0, 0, 0, 2]
    another = check(host.post("/groups", json={"name": "Друга"}), 201)
    assert check(host.get("/groups/" + another["id"] + "/counts"))[0]["draw_count"] == 0
    assert member.get("/groups/" + another["id"] + "/counts").status_code == 404
    assert check(host.get(path + "/contributions/me"))["can_add"]
    assert race(
        lambda: write(host, path, "Тайна изненада!"),
        lambda: write(host, path, "Тайна изненада!"),
    ) == [201, 409]
    refill = check(action(host, path, "fill-builtin", count=2))
    assert refill["remaining"] == 3 and refill["total"] == refill["target_count"] == 5
    assert check(member.get(path + "/me"))["can_draw"]
    assert len(check(member.get(path + "/me"))["results"]) == 2
    assert check(host.get(path + "/manage"))["count"] == 5
    remove_member(party, "hristo")
    assert member.get(group + "/counts").status_code == 404
    assert len(check(host.get(group + "/counts"))) == 4
    check(action(host, path, "close"))
    assert write(host, path, "Късна добавка").status_code == 409


def test_expired_tray_cannot_be_extended(party):
    clients, _, _, path = party
    guest = clients["guest"]
    host = start(party, writers={"writer_mode": "all"})
    check(write(host, path, "Пролет!"), 201)
    check(write(guest, path, "Зима!"), 201)

    assert check(host.get(path + "/manage"))["status"] == "open"
    check(host.post(path + "/draw", json={}), 201)
    assert guest.get(path + "/archive").status_code == 404
    with core.engine.begin() as conn:
        set_historical_event(
            conn,
            text("""UPDATE events SET starts_at=now()-interval '2 hours',
            ends_at=now()-interval '1 hour' WHERE id=:e"""),
            {"e": path.split("/")[-1]},
        )
    for actor in (host, guest):
        view = check(actor.get(path + "/contributions/me"))
        assert view["status"] == "closed" and view["read_only"]
        assert not view["can_manage"] and not view["can_add"] and not view["can_write"]
        assert write(actor, path, "Лято!").status_code == 409
        archive = check(actor.get(path + "/archive"))
        assert {f["display_text"] for f in archive} == {"Пролет!", "Зима!"}
        assert [f["recipient_name"] for f in archive] == ["Тест Потребител", None]
        for f in archive:
            assert set(f) == {
                "display_text",
                "author_name",
                "source",
                "audio_url",
                "recipient_name",
            }
            assert (
                f["source"] == "manual" and f["author_name"] and f["audio_url"] is None
            )
    assert action(host, path, "fill-builtin").status_code == 409
    assert action(host, path, "close").status_code == 409
    assert writers(host, path, "review").status_code == 409
    assert guest.post(path + "/draw", json={}).status_code == 409
    remove_member(party, "guest")
    assert guest.get(path + "/archive").status_code == 404


def test_expiry_never_publishes_unfinished_texts(party):
    clients, _, _, path = party
    host = start(party, writers={"writer_mode": "all"})
    check(write(host, path, "Чернова"), 201)
    with core.engine.begin() as conn:
        set_historical_event(
            conn,
            text(
                "UPDATE events SET status='collecting', starts_at=NULL, ends_at=now() WHERE id=:e"
            ),
            {"e": path.split("/")[-1]},
        )
    for actor in (host, clients["guest"]):
        assert actor.get(path + "/archive").status_code == 404
        assert write(actor, path, "Закъснял късмет").status_code == 409
    assert check(host.get(path + "/manage"))["read_only"]
    assert action(host, path, "prepare").status_code == 409
    assert action(host, path, "collect", confirm=True, draft=True).status_code == 409


def test_glaslab_input_limits(party):
    host = start(party, audio_mode="required")
    path = party[-1]
    for invalid in ("а" * 101, "你好", "[]"):
        assert write(host, path, invalid).status_code == 422
    assert write(host, path, "[тест]").is_success
    assert write(host, path, "а" * 100 + " здраве!").is_success
    assert (
        host.post(
            path + "/fortunes",
            json={"display_text": "Здраве!", "spoken_text": "Друго!"},
        ).status_code
        == 422
    )


def test_stock_only_counts_drawn_and_playable_portions(party):
    _, _, _, path = party
    host = start(party, audio_mode="required")
    check(action(host, path, "fill-builtin", count=3))
    assert all(
        "spoken_text" not in f for f in check(host.get(path + "/manage"))["fortunes"]
    )
    queued = check(host.get(path + "/manage"))
    assert queued["pending"] == queued["count"] == 3
    assert queued["total"] == queued["remaining"] == 0
    with core.engine.begin() as conn:
        assets = conn.scalars(
            text("SELECT id FROM audio_assets WHERE event_id=:e"),
            {"e": path.split("/")[-1]},
        ).all()
        conn.execute(
            text("UPDATE audio_assets SET status='failed' WHERE id=:id"),
            {"id": assets[0]},
        )
        conn.execute(
            text(
                "UPDATE audio_assets SET status='ready', duration_ms=1000, object_key=:key WHERE id=:id"
            ),
            {"id": assets[1], "key": str(uuid4()) + ".mp3"},
        )
    active = check(host.get(path + "/manage"))
    assert (
        active["total"],
        active["remaining"],
        active["pending"],
        active["failed"],
    ) == (1, 1, 1, 1)
    fallback = check(action(host, path, "text-only"))
    assert fallback["total"] == fallback["remaining"] == 3
    assert fallback["pending"] == fallback["failed"] == 0


def test_late_join_removal_and_return_preserve_allocations():
    with household(events.router, draws.router) as (clients, users):
        host, member = clients["maria"], clients["guest"]
        group = draft_group(host, "Съседи")
        base = "/groups/" + group["id"]
        path = "/events/" + group["event_id"]
        event = check(host.get(path + "/manage"))
        member_id = str(users["guest"]["id"])
        check(
            host.patch(
                path,
                json={
                    "expected_version": event["version"],
                    "audio_mode": "text_only",
                    "ends_on": (datetime.now(UTC) + timedelta(days=1))
                    .date()
                    .isoformat(),
                },
            )
        )
        check(action(host, path, "collect"))
        check(action(host, path, "fill-builtin", count=2))

        assert check(host.get(path + "/manage"))["status"] == "open"
        assert member.get(path + "/me").status_code == 404
        assert member.post(path + "/draw", json={}).status_code == 404
        assert check(host.get(path + "/manage"))["member_count"] == 1

        check(member.post("/groups/join", json={"code": group["code"]}))
        assert check(member.get(base))["nearest_event"]["id"] == event["id"]
        assert check(member.get(base + "/events"))[0]["id"] == event["id"]
        assert check(write(member, path, "Здраве"), 201)["remaining"] == 2
        key = {"request_id": str(uuid4())}
        first = check(member.post(path + "/draw", json=key), 201)
        assert check(member.get(path + "/manage"))["writer_mode"] == "review"
        assert check(member.get(path + "/contributions/me"))["can_add"]
        detail = check(host.get(path + "/manage"))
        assert (detail["member_count"], detail["drawn_count"], detail["remaining"]) == (
            2,
            1,
            1,
        )

        assert (
            host.patch(
                base + "/members/" + member_id, json={"action": "remove"}
            ).status_code
            == 204
        )
        assert member.post(path + "/draw", json=key).status_code == 404
        assert member.get(path + "/me").status_code == 404
        assert member.get(path + "/contributions/me").status_code == 404
        detail = check(host.get(path + "/manage"))
        assert (detail["member_count"], detail["drawn_count"], detail["remaining"]) == (
            1,
            0,
            1,
        )
        history = check(member.get("/history"))
        assert len(history) == 1 and history[0]["display_text"] == first["display_text"]
        assert not history[0]["accessible"]
        assert check(host.get("/history")) == []

        code = check(host.post(base + "/codes", json={}), 201)["code"]
        check(member.post("/groups/join", json={"code": code}))
        assert check(member.get("/history"))[0]["accessible"]
        assert not check(member.get(path + "/contributions/me"))["proposals"]
        assert check(write(member, path, "Ново предложение"), 201)["remaining"] == 1
        assert check(member.post(path + "/draw", json=key)) == first
        second = check(
            member.post(path + "/draw", json={"request_id": str(uuid4())}), 201
        )
        assert second["display_text"] != first["display_text"]
        detail = check(host.get(path + "/manage"))
        assert (detail["member_count"], detail["drawn_count"], detail["remaining"]) == (
            2,
            1,
            0,
        )
        assert len(check(member.get("/history"))) == 2


def test_text_only_submissions_do_not_become_speech(party):
    _, _, _, path = party
    host = start(party)
    url = path + "/fortunes"
    assert (
        host.post(
            url, json=dict(display_text="Здраве", spoken_text="Прочит")
        ).status_code
        == 422
    )
    assert (
        host.post(
            url, json=dict(display_text="Здраве", expected_audio_mode="required")
        ).status_code
        == 409
    )
    check(write(host, path, "Здраве!"), 201)

    response = host.patch(
        path, json=dict(expected_version=version(host, path), audio_mode="required")
    )
    assert response.status_code == 409
    assert check(host.get(path + "/manage"))["audio_mode"] == "text_only"


def test_disabled_reader_only_blocks_new_audio_selections(party):
    _, _, _, path = party
    host = start(party, audio_mode="required")
    check(write(host, path, "Здраве!"), 201)
    with core.engine.begin() as conn:
        conn.execute(text("UPDATE voices SET active=false WHERE id='lora'"))
    try:
        changed = check(writers(host, path, "all"))
        assert changed["voice_id"] == "lora" and changed["audio_mode"] == "required"
        data = {"name": "Нова трапеза", "audio_mode": "text_only"}
        new = check(host.post("/groups", json=data), 201)
        assert new["default_voice_id"] == "lora"
        for invalid in (
            {**data, "audio_mode": "required"},
            {**data, "default_voice_id": "missing"},
        ):
            error = check(host.post("/groups", json=invalid), 422)
            assert error["detail"]["code"] == "invalid_voice"
        target = "/events/" + new["event_id"]
        selected = {"expected_version": 1, "audio_mode": "required"}
        assert (
            check(host.patch(target, json=selected), 422)["detail"]["code"]
            == "invalid_voice"
        )
        assert (
            host.patch(
                target, json={"expected_version": 1, "voice_id": "missing"}
            ).status_code
            == 422
        )
        enabled = check(host.patch(target, json={**selected, "voice_id": "yavor"}))
        assert enabled["voice_id"] == "yavor"
        invalid = {"expected_version": enabled["version"], "voice_id": "lora"}
        assert (
            check(host.patch(target, json=invalid), 422)["detail"]["code"]
            == "invalid_voice"
        )
    finally:
        with core.engine.begin() as conn:
            conn.execute(text("UPDATE voices SET active=true WHERE id='lora'"))


def test_create_and_collect_is_atomic(party):
    clients, users, _, _ = party
    host = clients["maria"]
    data = {
        "name": "Имен ден",
        "audio_mode": "text_only",
        "writer_mode": "all",
        "default_voice_id": "yavor",
        "ends_on": "2000-01-01",
    }

    def totals():
        with core.engine.connect() as conn:
            return conn.execute(
                text("""SELECT
                  (SELECT count(*) FROM groups),
                  (SELECT count(*) FROM memberships WHERE user_id=:u),
                  (SELECT count(*) FROM events WHERE created_by=:u),
                  (SELECT count(*) FROM invites WHERE created_by=:u)"""),
                {"u": users["maria"]},
            ).one()

    before = totals()
    assert host.post("/groups", json=data).status_code == 422
    assert totals() == before
    last_day = (datetime.now(UTC) + timedelta(days=2)).date()
    data["ends_on"] = last_day.isoformat()
    created = check(host.post("/groups", json=data), 201)
    assert totals() == tuple(n + 1 for n in before)
    base = "/groups/" + created["id"]
    path = "/events/" + created["event_id"]
    [event] = check(host.get(base + "/events"))
    assert event["id"] == created["event_id"]
    assert event["group_id"] == created["id"]
    assert event["title"] == created["name"] == data["name"]
    assert event["status"] == "collecting" and event["version"] == 1
    assert event["starts_at"] is None
    assert datetime.fromisoformat(event["ends_at"]) == datetime.combine(
        last_day + timedelta(days=1), datetime.min.time(), ZoneInfo("Europe/Sofia")
    )
    assert event["audio_mode"] == "text_only"
    assert event["voice_id"] == "yavor"
    assert event["writer_mode"] == "all"
    assert host.post(base + "/events", json={"title": "Втори повод"}).status_code == 405
    guest = clients["yana"]
    assert guest.get(path + "/manage").status_code == 404
    assert guest.patch(base, json={"name": "Чужда трапеза"}).status_code == 404
    check(guest.post("/groups/join", json={"code": created["code"]}))
    assert check(write(guest, path, "Успех!"), 201)["count"] == 1
    assert writers(guest, path, "review").status_code == 403
    assert guest.patch(base, json={"name": "Семейна среща"}).status_code == 403
    renamed = check(host.patch(base, json={"name": "Семейна среща"}))
    assert (
        check(host.get(path + "/manage"))["title"] == renamed["name"] == "Семейна среща"
    )


def test_one_name_and_one_occasion_per_table(party):
    clients, _, base, path = party
    host = clients["maria"]
    assert (
        host.patch(path, json={"expected_version": 1, "title": "Друго име"}).status_code
        == 422
    )
    with pytest.raises(IntegrityError) as error, core.engine.begin() as conn:
        conn.execute(
            text("""INSERT INTO events(group_id,created_by,title,target_count,voice_id,model_revision)
            SELECT group_id,created_by,'Втори повод',target_count,voice_id,model_revision
            FROM events WHERE id=:e"""),
            {"e": path.split("/")[-1]},
        )
    assert error.value.orig.sqlstate == "23505"
    [event] = check(host.get(base + "/events"))
    assert event["title"] == check(host.get(base))["name"]


def test_name_alone_creates_a_writable_moderated_table(party):
    clients, _, _, _ = party
    host, guest = clients["maria"], clients["guest"]
    group = check(host.post("/groups", json={"name": "На гости"}), 201)
    path = "/events/" + group["event_id"]
    event = check(host.get(path + "/manage"))
    assert event["status"] == "collecting"
    sofia = ZoneInfo("Europe/Sofia")
    deadline = datetime.fromisoformat(event["ends_at"]).astimezone(sofia)
    assert deadline.date() == datetime.now(sofia).date() + timedelta(days=8)
    assert deadline.time() == datetime.min.time()
    assert event["writer_mode"] == "review"
    assert event["audio_mode"] == "required"
    check(guest.post("/groups/join", json={"code": group["code"]}))
    check(write(guest, path, "Радост!"), 201)
    details = check(host.get(path + "/manage"))
    assert details["count"] == 0
    assert details["proposals"][0]["display_text"] == "Радост!"


def test_expired_draft_report_measures_without_deleting(party, monkeypatch, tmp_path):
    from data.audio import storage as audio_store
    from data.jobs import maintenance as housekeeping

    monkeypatch.setenv("AUDIO_DIR", str(tmp_path))
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    assert audio_store.local()
    path = party[-1]
    host = start(party)
    check(write(host, path, "Успех!"), 201)
    check(write(party[0]["hristo"], path, "Идея!"), 201)
    keys = [str(uuid4()) for _ in range(3)]
    audio_store.put(keys[0], b"private-test")
    # Second object is absent and the third cannot be inspected.
    original_size = audio_store.size

    def size(key):
        if key == keys[2]:
            raise PermissionError
        return original_size(key)

    monkeypatch.setattr(audio_store, "size", size)
    before = housekeeping.measure_drafts()
    with core.engine.begin() as conn:
        conn.execute(
            text("""INSERT INTO audio_assets(event_id,fortune_id,fingerprint,status,object_key,duration_ms)
          SELECT event_id,id,:fingerprint,'obsolete',:key,100 FROM fortunes WHERE event_id=:e"""),
            [
                {"e": path.split("/")[-1], "fingerprint": key, "key": key}
                for key in keys
            ],
        )
        set_historical_event(
            conn,
            text(
                "UPDATE events SET status='collecting', starts_at=NULL, ends_at=now()+interval '100 milliseconds' WHERE id=:e"
            ),
            {"e": path.split("/")[-1]},
        )
        conn.execute(text("SELECT pg_sleep(0.12)"))
    measured = housekeeping.measure_drafts()
    assert {k: v - before[k] for k, v in measured.items()} == {
        "drafts": 1,
        "fortunes": 1,
        "text_bytes": len("Успех!".encode()),
        "proposals": 1,
        "proposal_bytes": len("Идея!".encode()),
        "undated_drafts": 0,
        "undated_text_bytes": 0,
        "oldest_undated_days": 0,
        "recordings": 3,
        "measured_audio_bytes": 12,
        "missing": 1,
        "unavailable": 1,
    }
    assert housekeeping.report()["expired_unpublished"] == measured["drafts"]
    assert check(host.get(path + "/manage"))["fortunes"][0]["display_text"] == "Успех!"
    assert audio_store.size(keys[0]) == 12


def test_only_owner_can_discard_undated_draft(party):
    clients, _, _, path = party
    host = clients["maria"]
    headers = {"If-Match": "1"}
    assert clients["guest"].delete(path + "/draft", headers=headers).status_code == 403
    assert host.delete(path + "/draft", headers={"If-Match": "2"}).status_code == 409
    assert host.delete(path + "/draft", headers=headers).status_code == 204
    assert host.get(path + "/manage").status_code == 404


def test_expired_review_and_discard(party):
    clients, _, _, path = party
    host = start(party, writers={"writer_mode": "review"})
    check(write(host, path, "Късмет!"), 201)
    check(write(clients["guest"], path, "Предложение!"), 201)
    headers = {"If-Match": str(version(host, path))}
    assert host.delete(path + "/draft", headers=headers).status_code == 409
    with core.engine.begin() as conn:
        set_historical_event(
            conn,
            text(
                "UPDATE events SET status='collecting', starts_at=NULL, ends_at=now() WHERE id=:e"
            ),
            {"e": path.split("/")[-1]},
        )
    assert (
        check(host.get(path + "/manage"))["proposals"][0]["display_text"]
        == "Предложение!"
    )
    assert not check(clients["yana"].get(path + "/manage"))["proposals"]
    assert host.delete(path + "/draft", headers=headers).status_code == 204


def test_published_event_cannot_be_discarded_and_close_is_audited(party):
    clients, users, group, path = party
    host = start(party)
    check(write(host, path, "Усмивки!"), 201)

    assert check(host.get(path + "/manage"))["status"] == "open"
    assert action(clients["guest"], path, "close").status_code == 403
    check(action(host, path, "close"))
    assert (
        host.post(group + "/events", json={"title": "Втори повод"}).status_code == 405
    )
    assert (
        host.delete(
            path + "/draft", headers={"If-Match": str(version(host, path))}
        ).status_code
        == 409
    )
    with core.engine.connect() as conn:
        assert (
            str(
                conn.scalar(
                    text(
                        "SELECT actor_id FROM audit_log WHERE event_id=:e AND action='event.close'"
                    ),
                    {"e": path.split("/")[-1]},
                )
            )
            == users["maria"]
        )


def test_new_table_starts_empty_and_accepts_manual_and_catalog_fortunes(party):
    clients, users, _, _ = party
    owner = clients["maria"]
    group = check(owner.post("/groups", json={"name": "Имен ден"}), 201)
    path = "/events/" + group["event_id"]
    details = check(owner.get(path + "/manage"))
    assert details["count"] == details["target_count"] == 0
    assert details["version"] == 1
    assert details["fortunes"] == details["proposals"] == []
    assert action(owner, path, "prepare").status_code == 409
    assert check(write(owner, path, "12 пътешествия!"), 201)["count"] == 1
    assert write(owner, path, "12 ПЪТЕШЕСТВИЯ!").status_code == 409
    assert check(action(owner, path, "fill-builtin"))["count"] == 2
    details = check(owner.get(path + "/manage"))
    assert details["source_mode"] == "mixed"
    assert details["target_count"] == 2
    pieces = {f["source"]: f for f in details["fortunes"]}
    assert pieces["manual"]["author_id"] == users["maria"]
    assert pieces["manual"]["display_text"] == "12 пътешествия!"
    assert "spoken_text" not in pieces["manual"]
    assert pieces["builtin"]["author_id"] == users["maria"]


def test_table_creation_rejects_embedded_fortunes(party):
    clients, _, _, _ = party
    owner = clients["maria"]
    before = check(owner.get("/groups"))
    for entries in ([], [{"display_text": "Здраве!"}], [{"builtin_id": str(uuid4())}]):
        response = owner.post("/groups", json={"name": "Имен ден", "fortunes": entries})
        assert response.status_code == 422
    assert check(owner.get("/groups")) == before
    assert owner.post("/catalog/suggestion", json={}).status_code == 404


def test_changed_database_text_requires_a_new_selection(party):
    clients, _, _, path = party
    owner = start(party)
    with core.engine.begin() as conn:
        key = str(
            conn.scalar(
                text(
                    "INSERT INTO builtin_fortunes(display_text) VALUES ('Първи вариант') RETURNING id"
                )
            )
        )

    def choice():
        return next(
            item for item in check(owner.get(path + "/catalog")) if item["id"] == key
        )

    try:
        prior = choice()
        initial = version(owner, path)
        with core.engine.begin() as conn:
            conn.execute(
                text(
                    "UPDATE builtin_fortunes SET display_text='Нов вариант' WHERE id=:key"
                ),
                {"key": key},
            )
        current = choice()
        assert current["content_version"] == prior["content_version"] + 1
        data = {
            "expected_version": initial,
            "builtin_ids": [key],
            "builtin_versions": {key: prior["content_version"]},
        }
        for actor in (owner, clients["guest"]):
            result = check(actor.post(path + "/fill-builtin", json=data), 409)
            assert result["detail"]["code"] == "catalog_changed"
        assert version(owner, path) == initial
        data["builtin_versions"][key] = current["content_version"]
        assert check(owner.post(path + "/fill-builtin", json=data))["added"] == 1
        with core.engine.begin() as conn:
            conn.execute(
                text(
                    "UPDATE builtin_fortunes SET display_text='Следващ вариант' WHERE id=:key"
                ),
                {"key": key},
            )
        assert (
            check(owner.post(path + "/draw", json={}), 201)["display_text"]
            == current["display_text"]
        )
    finally:
        with core.engine.begin() as conn:
            conn.execute(
                text("UPDATE builtin_fortunes SET active=false WHERE id=:key"),
                {"key": key},
            )


def test_catalog_requires_explicit_atomic_selection(party):
    clients, _, _, path = party
    owner = start(party)
    guest = clients["hristo"]
    rows = check(owner.get(path + "/catalog"))
    assert check(guest.get(path + "/catalog")) == rows
    assert len(rows) == 10 and not any(item["added"] for item in rows)
    first, second = rows[6], rows[3]

    def choose(*ids):
        return action(owner, path, "fill-builtin", builtin_ids=ids)

    initial = version(owner, path)
    assert (
        owner.post(
            path + "/fill-builtin", json={"count": 1, "expected_version": initial}
        ).status_code
        == 422
    )
    assert choose().status_code == 422
    assert choose(first["id"], first["id"]).status_code == 422
    assert choose(first["id"], str(uuid4())).status_code == 409
    assert version(owner, path) == initial
    result = check(choose(second["id"]))
    assert result["status"] == "open" and result["remaining"] == 1
    assert choose(first["id"], second["id"]).status_code == 409
    assert (
        owner.post(
            path + "/fill-builtin",
            json={"builtin_ids": [first["id"]], "expected_version": initial},
        ).status_code
        == 409
    )
    updated = check(owner.get(path + "/catalog"))
    assert [row["id"] for row in updated if row["added"]] == [second["id"]]
    result = check(guest.post(path + "/draw", json={}), 201)
    assert result["display_text"] == second["display_text"]
    item = check(owner.get(path + "/manage"))["fortunes"][0]
    assert item["drawn"]
    assert (
        owner.delete(
            path + "/fortunes/" + item["id"], headers={"If-Match": "1"}
        ).status_code
        == 409
    )
    assert check(choose(first["id"]))["remaining"] == 1


def test_last_piece_removal_and_draw_protection(party):
    owner = start(party)
    path = party[-1]

    def add_piece():
        assert check(write(owner, path, "Здраве!"), 201)["status"] == "open"
        piece = check(owner.get(path + "/manage"))["fortunes"][0]
        assert piece["author_name"] == "Тест Потребител"
        return path + "/fortunes/" + piece["id"]

    empty = check(owner.delete(add_piece(), headers={"If-Match": "1"}))
    assert empty["count"] == 0 and empty["status"] == "collecting"
    clients, _, group, _ = party
    counts_url = group + "/counts?event_id=" + empty["id"]
    for viewer in (owner, clients["hristo"]):
        assert [row["draw_count"] for row in check(viewer.get(counts_url))] == [0] * 5
    url = add_piece()
    assert (
        check(owner.post(path + "/draw", json={}), 201)["author_name"]
        == "Тест Потребител"
    )
    assert (
        owner.patch(
            url, json={"display_text": "Друг текст", "content_version": 1}
        ).status_code
        == 409
    )
    assert owner.delete(url, headers={"If-Match": "1"}).status_code == 409


def test_catalog_seed_respects_database_changes_and_prior_tables(party):
    owner = start(party)
    path = party[-1]
    with core.engine.begin() as conn:
        old, unused = conn.scalars(
            text("""INSERT INTO builtin_fortunes(display_text,spoken_text,normalized_key)
          SELECT 'Минал текст '||i,'Минал текст '||i,repeat(i::text,64) FROM generate_series(1,2) i RETURNING id""")
        ).all()
    try:
        check(action(owner, path, "fill-builtin", builtin_ids=[str(old)]))
        with core.engine.begin() as conn:
            conn.execute(
                text("UPDATE builtin_fortunes SET active=false WHERE id=ANY(:ids)"),
                {"ids": [old, unused]},
            )
            assert import_catalog(conn) == 10
            assert (
                conn.scalar(
                    text(
                        "select count(*) from builtin_fortunes where id=ANY(:ids) and not active"
                    ),
                    {"ids": [old, unused]},
                )
                == 2
            )
        assert len(check(owner.get(path + "/catalog"))) == 10
        assert check(owner.post(path + "/draw", json={}), 201)[
            "display_text"
        ].startswith("Минал текст")
    finally:
        with core.engine.begin() as conn:
            conn.execute(
                text(
                    "delete from builtin_fortunes where id=:id and not exists(select from fortunes where builtin_id=:id)"
                ),
                {"id": unused},
            )


def test_guest_catalog_proposals_are_private_and_atomic(party):
    clients, _, _, path = party
    owner = start(party)
    guest, other = clients["hristo"], clients["guest"]
    choices = check(guest.get(path + "/catalog"))
    first, second, third = [item["id"] for item in choices[:3]]
    data = {"expected_version": version(owner, path), "builtin_ids": [first, second]}
    url = path + "/fill-builtin"
    assert (
        guest.post(url, json={**data, "display_text": "Друг текст"}).status_code == 422
    )
    assert (
        guest.post(url, json={**data, "builtin_ids": [first, str(uuid4())]}).status_code
        == 409
    )
    assert not check(owner.get(path + "/manage"))["proposals"]
    assert race(
        lambda: guest.post(url, json=data), lambda: guest.post(url, json=data)
    ) == [200, 409]
    current = check(owner.get(path + "/manage"))
    assert current["count"] == current["remaining"] == current["pending"] == 0
    assert (
        current["status"] == "collecting"
        and current["version"] == data["expected_version"] + 1
    )
    assert check(guest.get(path + "/manage"))["proposals"] == current["proposals"]
    assert not check(other.get(path + "/manage"))["proposals"]
    assert check(other.get(path + "/catalog")) == choices
    for actor in (owner, guest):
        assert {
            item["id"] for item in check(actor.get(path + "/catalog")) if item["added"]
        } == {first, second}
    assert (
        action(other, path, "fill-builtin", builtin_ids=[second, third]).status_code
        == 409
    )
    assert write(owner, path, choices[0]["display_text"]).status_code == 409
    assert check(owner.get(path + "/manage"))["proposals"] == current["proposals"]
    assert all(
        row["source"] == "builtin" and row["author_name"] == "Тест Потребител"
        for row in current["proposals"]
    )
    proposed = {
        row["display_text"]: path + "/proposals/" + row["id"]
        for row in current["proposals"]
    }
    approve = proposed[choices[0]["display_text"]] + "/approve"
    assert guest.post(approve).status_code == 403
    check(writers(owner, path, "all"))
    assert check(other.get(path + "/catalog")) == choices
    assert race(lambda: owner.post(approve), lambda: owner.post(approve)) == [200, 404]
    check(owner.post(proposed[choices[1]["display_text"]] + "/reject"))
    drawn = check(other.post(path + "/draw", json={}), 201)
    assert drawn["source"] == "builtin" and drawn["author_name"] == "Тест Потребител"
    assert drawn["display_text"] == choices[0]["display_text"]
    direct = check(action(other, path, "fill-builtin", builtin_ids=[second]))
    assert direct["proposed"] == 0 and direct["added"] == 1 and direct["remaining"] == 1
    items = {
        f["display_text"]: f for f in check(owner.get(path + "/manage"))["fortunes"]
    }
    assert items[choices[0]["display_text"]]["author_id"] == party[1]["hristo"]
    direct_piece = items[choices[1]["display_text"]]
    assert direct_piece["author_id"] == party[1]["guest"]
    assert check(other.get("/history"))[0]["author_name"] == "Тест Потребител"
    assert (
        other.patch(
            path + "/fortunes/" + direct_piece["id"],
            json={"display_text": "Променен", "content_version": 1},
        ).status_code
        == 403
    )
    assert (
        other.delete(
            path + "/fortunes/" + direct_piece["id"], headers={"If-Match": "1"}
        ).status_code
        == 403
    )


def test_catalog_approval_uses_original_voice_source(party):
    clients, _, _, path = party
    host = start(party, audio_mode="required", voice_id="yavor")
    guest = clients["guest"]
    row = check(guest.get(path + "/catalog"))[0]
    proposal = check(action(guest, path, "fill-builtin", builtin_ids=[row["id"]]))
    assert proposal["proposed"] == 1 and proposal["added"] == proposal["pending"] == 0
    with core.engine.connect() as conn:
        assert not conn.scalar(
            text("select count(*) from audio_assets where event_id=:e"),
            {"e": path.split("/")[-1]},
        )
    item = check(host.get(path + "/manage"))["proposals"][0]
    approved = check(host.post(path + "/proposals/" + item["id"] + "/approve"))
    assert approved["count"] == approved["pending"] == 1
    with core.engine.connect() as conn:
        result = conn.execute(
            text("""select f.builtin_id,f.author_id,e.voice_id,a.status from fortunes f
            join events e on e.id=f.event_id join audio_assets a on a.fortune_id=f.id
            where e.id=:e"""),
            {"e": path.split("/")[-1]},
        ).one()
        assert (
            str(result.builtin_id) == row["id"]
            and str(result.author_id) == party[1]["guest"]
        )
        assert result.voice_id == "yavor" and result.status == "pending"


def test_pending_catalog_proposal_survives_catalog_refresh(party):
    clients, _, _, path = party
    owner = start(party)
    with core.engine.begin() as conn:
        key = conn.scalar(
            text("""INSERT INTO builtin_fortunes(display_text,spoken_text,normalized_key)
          VALUES('По-стар късмет','По-стар късмет',repeat('c',64)) RETURNING id""")
        )
    try:
        check(action(clients["guest"], path, "fill-builtin", builtin_ids=[str(key)]))
        item = check(owner.get(path + "/manage"))["proposals"][0]
        decision = path + "/proposals/" + item["id"]
        with core.engine.begin() as conn:
            conn.execute(
                text(
                    "update builtin_fortunes set display_text='Подменен текст' where id=:key"
                ),
                {"key": key},
            )
        assert owner.post(decision + "/approve").status_code == 409
        with core.engine.begin() as conn:
            assert import_catalog(conn) == 11
            conn.execute(
                text("update builtin_fortunes set active=false where id=:key"),
                {"key": key},
            )
            assert import_catalog(conn) == 10
            assert (
                conn.scalar(
                    text("select active from builtin_fortunes where id=:key"),
                    {"key": key},
                )
                is False
            )
        assert owner.post(decision + "/approve").status_code == 409
        assert check(owner.get(path + "/manage"))["proposals"] == [item]
        check(owner.post(decision + "/reject"))
    finally:
        with core.engine.begin() as conn:
            conn.execute(
                text("delete from fortune_proposals where builtin_id=:key"),
                {"key": key},
            )
            conn.execute(
                text("delete from builtin_fortunes where id=:key"), {"key": key}
            )


@pytest.mark.parametrize("status", ["open", "scheduled"])
def test_close_legacy_event_without_deadline_keeps_deadline_unset(party, status):
    clients, _, group, path = party
    with core.engine.begin() as conn:
        legacy = conn.scalar(
            text("""
            INSERT INTO events(group_id,created_by,title,target_count,voice_id,model_revision,
                               status,starts_at,ends_at,legacy_extra,audio_mode)
            SELECT group_id,created_by,'Стар празник',1,voice_id,'unprepared',:status,
                   CASE WHEN :status='open' THEN now()-interval '1 hour' ELSE now()+interval '1 day' END,
                   NULL,true,'text_only'
            FROM events WHERE id=:primary_id RETURNING id
            """),
            {"status": status, "primary_id": path.rsplit("/", 1)[1]},
        )
        before = conn.scalar(text("SELECT clock_timestamp()"))
    url = f"/events/{legacy}/close"
    owner = clients["maria"]
    visible = check(owner.get(group + "/events?view=current"))
    assert str(legacy) in {event["id"] for event in visible}
    details = check(owner.get(f"/events/{legacy}/manage"))
    assert details["is_owner"] and not details["read_only"]
    assert not details["can_write"] and details["ends_at"] is None
    check(owner.post(f"/events/{legacy}/draw", json={}), 409)
    check(write(owner, f"/events/{legacy}", "Не може"), 409)
    check(clients["guest"].post(url, json={"expected_version": 1}), 403)
    check(owner.post(url, json={"expected_version": 2}), 409)
    closed = check(owner.post(url, json={"expected_version": 1}))
    assert closed["status"] == "closed" and closed["version"] == 2
    assert closed["ends_at"] is None
    with core.engine.connect() as conn:
        row = conn.execute(
            text("""SELECT ends_at,closed_at,purge_after,clock_timestamp() AS checked_at
                    FROM events WHERE id=:e"""),
            {"e": legacy},
        ).one()
    assert row.ends_at is None and before <= row.closed_at <= row.checked_at
    assert row.purge_after - row.closed_at == timedelta(hours=2160)
    check(owner.post(url, json={"expected_version": 2}), 409)


def test_catalog_refuses_former_member_and_closed_event(party):
    owner = start(party)
    clients, _, _, path = party
    remove_member(party, "guest")
    check(clients["guest"].get(path + "/catalog"), 404)
    check(write(owner, path, "Успех!"), 201)
    check(action(owner, path, "close"))
    assert check(owner.get(path + "/catalog"), 409)["detail"]["code"] == "invalid_state"


def test_deadline_is_fixed_from_creation_including_early_close(party):
    clients, _, _, _ = party
    owner = clients["maria"]
    day = datetime.now(ZoneInfo("Europe/Sofia")).date() + timedelta(days=4)
    table = check(
        owner.post(
            "/groups",
            json={
                "name": "Постоянен срок",
                "audio_mode": "text_only",
                "ends_on": day.isoformat(),
            },
        ),
        201,
    )
    path = "/events/" + table["event_id"]
    initial = check(owner.get(path + "/manage"))
    for offset in (-1, 1):
        refused = check(
            owner.patch(
                path,
                json={
                    "expected_version": 1,
                    "ends_on": (day + timedelta(days=offset)).isoformat(),
                    "audio_mode": "required",
                    "writers": {"writer_mode": "all"},
                },
            ),
            409,
        )
        assert refused["detail"]["code"] == "deadline_fixed"
    assert check(owner.get(path + "/manage")) == initial
    for new_value in ("NULL", "ends_at+interval '1 day'"):
        with pytest.raises(IntegrityError) as db_error, core.engine.begin() as conn:
            conn.execute(
                text(f"UPDATE events SET ends_at={new_value} WHERE id=:e"),
                {"e": table["event_id"]},
            )
        assert db_error.value.orig.diag.constraint_name == "event_deadline_fixed"
    check(write(owner, path, "Успех!"), 201)
    check(
        owner.patch(
            path,
            json={
                "expected_version": version(owner, path),
                "ends_on": (day + timedelta(days=5)).isoformat(),
            },
        ),
        409,
    )
    changed = check(writers(owner, path, "all"))
    assert changed["writer_mode"] == "all" and changed["ends_at"] == initial["ends_at"]
    closed = check(action(owner, path, "close"))
    assert closed["status"] == "closed" and closed["ends_at"] == initial["ends_at"]
    with core.engine.connect() as conn:
        assert conn.scalar(
            text("SELECT closed_at < ends_at FROM events WHERE id=:e"),
            {"e": table["event_id"]},
        )


def test_only_one_initial_deadline_wins_for_legacy_draft(party):
    clients, _, _, path = party
    owner = clients["maria"]
    day = datetime.now(ZoneInfo("Europe/Sofia")).date() + timedelta(days=4)

    def save(offset, expected=1):
        return owner.patch(
            path,
            json={
                "expected_version": expected,
                "ends_on": (day + timedelta(days=offset)).isoformat(),
            },
        )

    assert race(lambda: save(0), lambda: save(1)) == [200, 409]
    current = check(owner.get(path + "/manage"))
    assert current["status"] == "collecting" and current["version"] == 2
    assert check(save(2, 2), 409)["detail"]["code"] == "deadline_fixed"
    assert check(owner.get(path + "/manage")) == current


def test_dated_legacy_draft_can_resume_without_editing_the_date(party):
    host = start(party)
    path = party[-1]
    initial = check(host.get(path + "/manage"))
    draft = check(action(host, path, "collect", confirm=True, draft=True))
    assert draft["status"] == "draft" and draft["ends_at"] == initial["ends_at"]
    resumed = check(action(host, path, "collect", confirm=False, draft=False))
    assert (
        resumed["status"] == "collecting" and resumed["ends_at"] == initial["ends_at"]
    )
    check(write(host, path, "Начало!"), 201)


@pytest.mark.parametrize(
    "selection",
    [
        "f.id,display_text AS renamed_column,",
        "f.id,display_text,spoken_text,",
        "f.id,42 AS display_text,",
    ],
)
def test_fortune_projection_rejects_sql_drift_before_http_serialization(
    party, monkeypatch, selection
):
    """Missing, private extra or mistyped columns fail in Data, before Pydantic's HTTP filter."""
    owner = start(party)
    _, users, _, path = party
    check(write(owner, path, "Успех!"), 201)
    monkeypatch.setattr(
        event_sql,
        "FORTUNES",
        event_sql.FORTUNES.replace("f.id,display_text,", selection),
    )
    with Session(core.engine) as session:
        repo = event_sql.PostgresEventRepository(session)
        with pytest.raises(ProjectionError, match="FortuneView"):
            repo.fortunes(UUID(path.split("/")[-1]), UUID(users["maria"]), True)


def test_archive_query_metadata_stays_in_the_repository(party):
    owner = start(party)
    _, users, group, path = party
    check(write(owner, path, "Успех!"), 201)
    check(action(owner, path, "close"))
    with Session(core.engine) as session:
        repo = event_sql.PostgresEventRepository(session)
        page = repo.list_events(
            UUID(group.split("/")[-1]), UUID(users["maria"]), "past", None
        )
        assert isinstance(page, dict) and page["next_before"] is None
        [item] = page["items"]
        assert item.keys() == EventView.__required_keys__
        assert "has_more" not in item and "_recordings" not in item


def test_closed_author_identifier_stays_internal(party):
    owner = start(party, writers={"writer_mode": "all"})
    clients, users, _, path = party
    check(write(clients["guest"], path, "На добър час!"), 201)
    [active] = check(owner.get(path + "/manage"))["fortunes"]
    assert active["author_id"] == users["guest"] and active["author_name"]
    with core.engine.begin() as conn:
        conn.execute(
            text("UPDATE users SET disabled_at=now() WHERE id=:u"),
            {"u": users["guest"]},
        )
    [hidden] = check(owner.get(path + "/manage"))["fortunes"]
    assert hidden["author_id"] is None and hidden["author_name"] is None
    assert (
        hidden["display_text"] == active["display_text"]
        and hidden["source"] == "manual"
    )
    with core.engine.connect() as conn:
        assert (
            str(
                conn.scalar(
                    text("SELECT author_id FROM fortunes WHERE id=:f"),
                    {"f": hidden["id"]},
                )
            )
            == users["guest"]
        )


def test_table_overview_matches_authorized_reads_and_counts_only_one_statement():
    from sqlalchemy import event

    with household(events.router, draws.router) as (clients, _):
        host, guest, other = (clients[k] for k in ("maria", "hristo", "yana"))
        table = check(
            host.post("/groups", json={"name": "Празник", "audio_mode": "text_only"}),
            201,
        )
        group, occasion = "/groups/" + table["id"], "/events/" + table["event_id"]
        url = group + "/overview"
        assert guest.get(url).status_code == 404
        for client in (guest, other):
            check(client.post("/groups/join", json={"code": table["code"]}))

        def compare(client):
            queries = []

            def capture(*_):
                queries.append(1)

            event.listen(core.engine, "before_cursor_execute", capture)
            try:
                view = check(client.get(url))
            finally:
                event.remove(core.engine, "before_cursor_execute", capture)
            assert len(queries) == 1  # household injects identity
            header = check(client.get(group))
            assert view["group"] == {
                k: header[k]
                for k in ("id", "name", "role", "role_label", "kind", "has_legacy")
            }
            assert view["event"] == check(client.get(occasion + "/manage"))
            assert view["counts"] == check(
                client.get(group + "/counts?event_id=" + table["event_id"])
            )
            assert view["can_draw"] == check(client.get(occasion + "/me"))["can_draw"]
            assert not {
                "request_id",
                "draw_id",
                "object_key",
                "middle_name",
                "csrf_digest",
                "email",
            } & set(key for row in view["counts"] for key in row)
            return view

        assert not compare(guest)["can_draw"]
        check(
            host.post(occasion + "/fortunes", json={"display_text": "Изненада!"}), 201
        )
        check(
            guest.post(occasion + "/fortunes", json={"display_text": "Предложение!"}),
            201,
        )
        assert len(compare(host)["event"]["proposals"]) == 1
        assert not compare(guest)["event"]["fortunes"]
        assert not compare(other)["event"]["proposals"]
        assert compare(guest)["can_draw"]
        check(guest.post(occasion + "/draw", json={"request_id": str(uuid4())}), 201)
        assert sum(row["draw_count"] for row in compare(other)["counts"]) == 1
        assert not compare(host)["can_draw"]
        check(action(host, occasion, "close"))
        assert compare(guest)["event"]["read_only"]
        assert guest.delete(group + "/membership").status_code == 204
        assert guest.get(url).status_code == 404
        assert host.delete(group).status_code == 204
        assert host.get(url).status_code == 404


def test_overview_keeps_unfinished_audio_off_the_plate_and_routes_legacy_tables():
    with household(events.router) as (clients, _):
        host = clients["maria"]
        table = check(host.post("/groups", json={"name": "С глас"}), 201)
        url = "/groups/" + table["id"] + "/overview"
        check(
            host.post(
                "/events/" + table["event_id"] + "/fortunes",
                json={"display_text": "Усмивки!"},
            ),
            201,
        )
        view = check(host.get(url))
        assert not view["can_draw"] and view["event"]["pending"] == 1
        assert "object_key" not in str(view) and "fingerprint" not in str(view)
        with core.engine.begin() as conn:
            conn.execute(
                text("UPDATE events SET legacy_extra=true WHERE id=:e"),
                {"e": table["event_id"]},
            )
        legacy = check(host.get(url))
        assert legacy["group"]["has_legacy"] and legacy["event"] is None
        assert not legacy["counts"] and not legacy["can_draw"]


def test_table_stream_signals_writing_draw_and_background_recording_without_content():
    with household(events.router, draws.router) as (clients, users):
        host, guest = clients["maria"], clients["hristo"]
        group = check(
            host.post("/groups", json={"name": "Обяд", "audio_mode": "text_only"}), 201
        )
        check(guest.post("/groups/join", json={"code": group["code"]}))
        path = "/events/" + group["event_id"]
        audio = check(host.post("/groups", json={"name": "Песни"}), 201)
        check(
            host.post(
                "/events/" + audio["event_id"] + "/fortunes",
                json={"display_text": "Вечеря!"},
            ),
            201,
        )

        async def verify():
            stream = inbox_events(str(users["maria"]["id"]), subscribe)
            try:
                assert "data: ready" in await asyncio.wait_for(anext(stream), 5)
                for client, suffix, values in [
                    (guest, "/fortunes", {"display_text": "Предложение!"}),
                    (host, "/fortunes", {"display_text": "Изненада!"}),
                    (guest, "/draw", {"request_id": str(uuid4())}),
                ]:
                    check(
                        await asyncio.to_thread(
                            client.post, path + suffix, json=values
                        ),
                        201,
                    )
                    assert (
                        await asyncio.wait_for(anext(stream), 3) == "data: tables\n\n"
                    )
                with core.engine.begin() as conn:
                    assert (
                        conn.execute(
                            text(
                                "UPDATE audio_assets SET status='failed' WHERE event_id=:e"
                            ),
                            {"e": audio["event_id"]},
                        ).rowcount
                        == 1
                    )
                assert await asyncio.wait_for(anext(stream), 3) == "data: tables\n\n"
            finally:
                await stream.aclose()

        asyncio.run(verify())
