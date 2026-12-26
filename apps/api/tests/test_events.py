"""Transactional event invariants, visibility and calendar deadlines on PostgreSQL."""

from datetime import UTC, datetime, timedelta
from importlib.util import find_spec
from uuid import uuid4

import pytest
from sqlalchemy import text
from test_groups import household, race

import core
import draws
import events
from catalog import import_catalog


@pytest.fixture(scope="module", autouse=True)
def loaded():
    assert core.local
    with core.engine.begin() as conn:
        assert import_catalog(conn) == import_catalog(conn) == 210
        assert conn.execute(
            text("""SELECT count(*),count(DISTINCT normalized_key)
            FROM builtin_fortunes WHERE active""")
        ).one() == (210, 210)


@pytest.fixture
def party():
    with household(events.router, draws.router) as (clients, users):
        host = clients["maria"]
        group = host.post("/groups", json={"name": "Христови"}).json()
        for actor in ["hristo", "yana", "guest", "outsider"]:
            assert (
                clients[actor]
                .post("/groups/join", json={"code": group["code"]})
                .is_success
            )
        path = "/groups/" + group["id"]
        event = host.post(path + "/events", json={"title": "Нова година"}).json()
        yield (
            clients,
            {name: str(row["id"]) for name, row in users.items()},
            path,
            "/events/" + event["id"],
        )


def check(response, status=200):
    assert response.status_code == status, response.text
    return response.json()


def version(host, path):
    return check(host.get(path + "/manage"))["version"]


def action(host, path, step, **kwargs):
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
    check(host.patch(path, json=data))
    check(action(host, path, "collect"))
    return host


def write(client, path, value):
    return client.post(path + "/fortunes", json={"display_text": value})


def remove_member(party, actor):
    clients, users, group, _ = party
    result = clients["maria"].patch(
        group + "/members/" + users[actor], json={"action": "remove"}
    )
    assert result.status_code == 204


def test_mixed_and_visibility(party):
    clients, ids, group, path = party
    host, member, friend = clients["maria"], clients["hristo"], clients["yana"]
    check(host.patch(group, json={"default_voice_id": "yavor"}))
    details = check(host.get(path + "/manage"))
    assert details["target_count"] == 0 and details["voice_id"] == "lora"
    assert details["member_count"] == 5 and details["drawn_count"] == 0
    assert "participant_ids" not in details and "is_participant" not in details
    assert check(member.get(group + "/events")) == []
    assert member.get(path + "/contributions/me").status_code == 404
    assert member.get(path + "/me").status_code == 404
    assert member.post(path + "/draw", json={}).status_code == 404
    assert member.get(group + "/counts?event_id=" + details["id"]).status_code == 404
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
    assert write(member, path, "Прекрасна година!").status_code == 403
    assert (
        member.post(
            path + "/fill-builtin", json={"expected_version": version(host, path)}
        ).status_code
        == 403
    )
    assert member.get(path + "/manage").status_code == 403
    assert write(member, path, "Само създателят!").status_code == 403
    check(writers(host, path, "selected", [ids["hristo"], ids["yana"]]))
    check(write(member, path, "Прекрасна година!"), 201)
    assert write(friend, path, " ПРЕКРАСНА  година! ").status_code == 409
    check(write(friend, path, "Лято в планината!"), 201)
    guest = clients["guest"]
    member_view = check(host.get(path + "/contributions/me"))
    assert (
        not member_view["can_add"]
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
    check(writers(host, path, "self"))
    assert member.patch(url, json=data).status_code == 403
    assert member.delete(url, headers={"If-Match": "1"}).status_code == 403
    check(writers(host, path, "selected", [ids["maria"], ids["yana"], ids["hristo"]]))
    check(member.patch(url, json=data))
    assert member.patch(url, json=data).status_code == 409
    assert host.delete(url, headers={"If-Match": "1"}).status_code == 409
    assert check(host.delete(url, headers={"If-Match": '"2"'}))["count"] == 1
    check(write(member, path, "Пътуване до Нова Зеландия!"), 201)
    check(write(member, path, "Дълга ваканция!"), 201)
    assert action(host, path, "publish", mode="now").status_code == 409
    extra = check(member.get(path + "/contributions/me"))["fortunes"][0]["id"]
    check(member.delete(path + "/fortunes/" + extra, headers={"If-Match": "1"}))
    assert check(action(host, path, "fill-builtin", count=2))["added"] == 2
    fortunes = check(host.get(path + "/manage"))["fortunes"]
    assert (
        sum(f["source"] == "builtin" and f["author_username"] is None for f in fortunes)
        == 2
    )
    assert {f["author_id"] for f in fortunes if f["source"] == "manual"} == {
        ids["hristo"],
        ids["yana"],
    }
    assert check(action(host, path, "prepare"))["status"] == "ready"
    assert check(action(host, path, "publish", mode="now"))["status"] == "open"
    assert check(member.get("/groups"))[0]["nearest_event"]["status"] == "open"
    assert check(guest.get("/groups"))[0]["nearest_event"]["status"] == "open"
    assert write(guest, path, "Без права").status_code == 403
    assert friend.patch(url, json=data).status_code == 409
    assert action(host, path, "collect", confirm=True).status_code == 409
    guest_view = check(guest.get(path + "/contributions/me"))
    assert not guest_view["can_add"] and guest_view["fortunes"] == []
    assert check(action(host, path, "close"))["status"] == "closed"


def writers(host, path, mode, ids=None):
    return host.put(
        path + "/writers",
        json={
            "writer_mode": mode,
            "writer_ids": ids or [],
            "expected_version": version(host, path),
        },
    )


def test_source_mode_follows_actual_texts_and_audit_is_selective(party):
    _, ids, group, path = party
    host = start(party, writers={"writer_mode": "all"})
    details = check(host.get(path + "/manage"))
    assert "writing_host_id" not in details
    assert details["source_mode"] == "mixed" and details["count"] == 0
    selected = [ids["maria"], ids["hristo"]]
    check(writers(host, path, "selected", selected))
    check(writers(host, path, "selected", selected[::-1]))
    assert check(write(host, path, "Здраве!"), 201)["source_mode"] == "manual"
    manual = check(host.get(path + "/manage"))["fortunes"][0]
    assert check(action(host, path, "fill-builtin"))["source_mode"] == "mixed"
    remaining = check(
        host.delete(path + "/fortunes/" + manual["id"], headers={"If-Match": "1"})
    )
    assert remaining["source_mode"] == "builtin" and remaining["count"] == 1
    assert check(host.get(group + "/events"))[0]["source_mode"] == "builtin"
    check(action(host, path, "prepare"))
    check(action(host, path, "publish"))
    check(action(host, path, "close"))
    with core.engine.connect() as conn:
        actions = conn.scalars(
            text("SELECT action FROM audit_log WHERE event_id=:event ORDER BY id"),
            {"event": details["id"]},
        ).all()
    assert actions == ["event.writers", "event.writers", "fortune.remove"]


def test_self_writing_follows_active_owner_not_legacy_creator(party):
    clients, ids, _, path = party
    host = start(party)
    event = check(host.get(path + "/manage"))
    with core.engine.begin() as conn:
        conn.execute(
            text("UPDATE events SET created_by=:former_admin WHERE id=:event"),
            {"event": event["id"], "former_admin": ids["hristo"]},
        )
    assert write(clients["hristo"], path, "Бивш администратор").status_code == 403
    check(write(host, path, "Само Чорбаджията"), 201)


def test_last_slot(party):
    clients, _, _, path = party
    host = start(party, writers={"writer_mode": "all"})
    check(action(host, path, "fill-builtin", count=199))
    statuses = race(
        lambda: write(clients["yana"], path, "Пътешествие!"),
        lambda: write(clients["hristo"], path, "Здраве!"),
    )
    assert statuses == [201, 409]
    assert check(host.get(path + "/manage"))["count"] == 200


def test_writing_permissions_do_not_limit_draws(party):
    clients, ids, _, path = party
    host = start(party)
    user = clients["hristo"]
    other = clients["guest"]
    initial = check(user.get(path + "/contributions/me"))
    assert initial["status"] == "collecting" and not initial["can_add"]
    assert (
        user.put(
            path + "/writers", json={"writer_mode": "all", "expected_version": 2}
        ).status_code
        == 403
    )
    assert writers(host, path, "selected", []).status_code == 422
    assert writers(host, path, "selected", [str(uuid4())]).status_code == 409
    assert writers(host, path, "selected", [ids["hristo"]] * 2).status_code == 409
    check(writers(host, path, "all"))
    check(write(user, path, "Здраве"), 201)
    check(write(other, path, "Смелост"), 201)
    mine = check(user.get(path + "/contributions/me"))
    assert mine["can_add"] and not mine["can_manage"]
    assert [f["display_text"] for f in mine["fortunes"]] == ["Здраве"]
    f = mine["fortunes"][0]
    endpoint = path + "/fortunes/" + f["id"]
    assert other.delete(endpoint, headers={"If-Match": "1"}).status_code == 403
    assert (
        other.patch(
            endpoint, json={"content_version": 1, "display_text": "Друг"}
        ).status_code
        == 403
    )
    check(user.patch(endpoint, json={"content_version": 1, "display_text": "Щастие"}))
    check(writers(host, path, "selected", [ids["hristo"]]))
    assert write(other, path, "Не може").status_code == 403
    assert write(host, path, "Не може").status_code == 403
    check(action(host, path, "prepare"))
    check(write(user, path, "Късмет"), 201)
    check(action(host, path, "publish", mode="now"))
    for actor in (user, other, host):
        assert check(actor.get(path + "/me"))["can_draw"]
        check(actor.post(path + "/draw", json={}), 201)
    assert check(host.get(path + "/manage"))["drawn_count"] == 3
    check(
        user.post(
            path + "/fill-builtin",
            json={"expected_version": version(host, path), "count": 1},
        )
    )
    check(writers(host, path, "self"))
    assert write(user, path, "Без права").status_code == 403
    assert (
        user.post(
            path + "/fill-builtin", json={"expected_version": version(host, path)}
        ).status_code
        == 403
    )
    assert write(clients["yana"], path, "Без права").status_code == 403
    check(write(host, path, "Подарък!"), 201)


def test_text_fallback(party):
    _, _, _, path = party
    host = start(party, audio_mode="required")
    assert action(host, path, "prepare").status_code == 409
    check(write(host, path, "Подарък!"), 201)
    check(action(host, path, "prepare"), 202)
    fallback = check(action(host, path, "text-only"))
    assert fallback["audio_mode"] == "text_only" and fallback["status"] == "ready"
    check(action(host, path, "publish", mode="now"))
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
    check(action(host, path, "prepare"))
    assert action(host, path, "publish", mode="scheduled").status_code == 422
    published = check(action(host, path, "publish"))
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


def test_removed_author_does_not_block_publishing_or_reopening(party):
    clients, ids, group, path = party
    host = start(party, writers={"writer_mode": "all"})
    check(write(clients["hristo"], path, "Късмет!"), 201)
    check(action(host, path, "prepare"))
    assert host.patch(
        group + "/members/" + ids["hristo"], json={"action": "remove"}
    ).is_success
    assert check(host.get(path + "/manage"))["member_count"] == 4
    assert action(host, path, "collect").status_code == 409
    check(action(host, path, "collect", confirm=True, draft=True))
    check(action(host, path, "collect"))
    check(action(host, path, "prepare"))
    check(action(host, path, "publish", mode="now"))
    assert clients["hristo"].post(path + "/draw", json={}).status_code == 404
    assert (
        check(clients["guest"].post(path + "/draw", json={}), 201)["display_text"]
        == "Късмет!"
    )
    assert (
        check(host.get(path + "/manage"))["fortunes"][0]["author_id"] == ids["hristo"]
    )


@pytest.mark.skipif(find_spec("audio") is None, reason="Requires the M5 queue")
def test_required_audio_blocks_publication(party):
    clients, _, _, path = party
    host = start(party, audio_mode="required")
    assert write(host, path, "［забранено］").status_code == 422
    check(write(host, path, "Здраве!"), 201)
    assert check(action(host, path, "prepare"), 202)["status"] == "preparing"
    participant = check(clients["hristo"].get(path + "/contributions/me"))
    assert participant["status"] == "preparing" and not participant["can_add"]
    assert participant["fortunes"] == []
    assert check(clients["yana"].get(path + "/contributions/me")) == participant
    assert action(host, path, "publish", mode="now").status_code == 409
    check(action(host, path, "collect", confirm=True))
    with core.engine.connect() as conn:
        assert conn.execute(
            text("""SELECT j.status,a.status FROM jobs j JOIN audio_assets a ON j.asset_id=a.id
            WHERE event_id=:e"""),
            {"e": path.split("/")[-1]},
        ).one() == ("cancelled", "obsolete")


def test_builtin_result_and_expiry(party):
    clients, _, group, path = party
    host = start(party)
    check(action(host, path, "fill-builtin"))
    check(action(host, path, "prepare"))
    check(action(host, path, "publish", mode="now"))
    assert check(clients["guest"].get(path + "/me"))["can_draw"]
    result = check(host.post(path + "/draw", json={}), 201)
    assert result["source"] == "builtin" and result["author_username"] is None
    assert check(host.get(path + "/me"))["result"] == result
    assert not check(clients["guest"].get("/history"))
    check(action(host, path, "close"))
    assert check(clients["guest"].get(path + "/archive")) == [
        {
            "display_text": result["display_text"],
            "author_username": None,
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


def test_replenishment_and_group_privacy(party):
    clients, _, group, path = party
    host = start(party)
    member = clients["hristo"]
    check(action(host, path, "fill-builtin", count=2))
    check(action(host, path, "prepare"))
    check(action(host, path, "publish", mode="now"))
    assert write(member, path, "Само домакин").status_code == 403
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
        set(item) == {"username", "first_name", "last_name", "avatar_id", "draw_count"}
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
    assert action(host, path, "fill-builtin", count=196).status_code == 409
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
    check(action(host, path, "prepare"))
    check(action(host, path, "publish"))
    check(host.post(path + "/draw", json={}), 201)
    assert guest.get(path + "/archive").status_code == 404
    with core.engine.begin() as conn:
        conn.execute(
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
        for f in archive:
            assert set(f) == {"display_text", "author_username", "source", "audio_url"}
            assert (
                f["source"] == "manual"
                and f["author_username"]
                and f["audio_url"] is None
            )
    assert action(host, path, "fill-builtin").status_code == 409
    assert action(host, path, "close").status_code == 409
    assert writers(host, path, "self").status_code == 409
    assert guest.post(path + "/draw", json={}).status_code == 409
    remove_member(party, "guest")
    assert guest.get(path + "/archive").status_code == 404


def test_expiry_never_publishes_unfinished_texts(party):
    clients, _, _, path = party
    host = start(party, writers={"writer_mode": "all"})
    check(write(host, path, "Чернова"), 201)
    with core.engine.begin() as conn:
        conn.execute(
            text("UPDATE events SET ends_at=now() WHERE id=:e"),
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
    for invalid in ("а" * 101, "你好", "[тест]"):
        assert write(host, path, invalid).status_code == 422
    assert write(host, path, "а" * 100 + " здраве!").is_success


def test_stock_only_counts_drawn_and_playable_portions(party):
    _, _, _, path = party
    host = start(party, audio_mode="required")
    check(action(host, path, "fill-builtin", count=3))
    assert all(
        f["spoken_text"] == f["display_text"]
        for f in check(host.get(path + "/manage"))["fortunes"]
    )
    queued = check(action(host, path, "prepare"), 202)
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
        group = check(host.post("/groups", json={"name": "Съседи"}), 201)
        base = "/groups/" + group["id"]
        event = check(host.post(base + "/events", json={"title": "Коледа"}), 201)
        path = "/events/" + event["id"]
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
        check(action(host, path, "prepare"))
        check(action(host, path, "publish", mode="now"))
        assert member.get(path + "/me").status_code == 404
        assert member.post(path + "/draw", json={}).status_code == 404
        assert check(host.get(path + "/manage"))["member_count"] == 1

        check(member.post("/groups/join", json={"code": group["code"]}))
        assert check(member.get(base))["nearest_event"]["id"] == event["id"]
        assert check(member.get(base + "/events"))[0]["id"] == event["id"]
        assert write(member, path, "Здраве").status_code == 403
        key = {"request_id": str(uuid4())}
        first = check(member.post(path + "/draw", json=key), 201)
        check(writers(host, path, "selected", [member_id]))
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
        assert not check(member.get(path + "/contributions/me"))["can_add"]
        assert write(member, path, "Старата роля не се връща").status_code == 403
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
    check(action(host, path, "collect", confirm=True, draft=True))
    response = host.patch(
        path, json=dict(expected_version=version(host, path), audio_mode="required")
    )
    assert response.status_code == 409
    assert check(host.get(path + "/manage"))["audio_mode"] == "text_only"


def test_create_and_collect_is_atomic(party):
    clients, _, base, _ = party
    host = clients["maria"]
    path = base + "/events"
    before = len(check(host.get(path)))
    data = {
        "title": "Имен ден",
        "collect": True,
        "audio_mode": "text_only",
        "writers": {"writer_mode": "all"},
    }
    assert host.post(path, json=data).status_code == 409
    assert len(check(host.get(path))) == before
    data["ends_on"] = (datetime.now(UTC) + timedelta(days=2)).date().isoformat()
    created = check(host.post(path, json=data), 201)
    assert created["status"] == "collecting"
    assert created["starts_at"] is None
    assert created["audio_mode"] == "text_only"
    assert check(clients["yana"].get("/events/" + created["id"] + "/contributions/me"))[
        "can_add"
    ]


def test_expired_draft_report_measures_without_deleting(party, monkeypatch, tmp_path):
    import audio_store
    import housekeeping

    monkeypatch.setenv("AUDIO_DIR", str(tmp_path))
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    assert audio_store.local()
    path = party[-1]
    host = start(party)
    check(write(host, path, "Успех!"), 201)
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
        conn.execute(
            text("UPDATE events SET ends_at=now() WHERE id=:e"),
            {"e": path.split("/")[-1]},
        )
    measured = housekeeping.measure_drafts()
    assert {k: v - before[k] for k, v in measured.items()} == {
        "drafts": 1,
        "fortunes": 1,
        "text_bytes": len("Успех!".encode()),
        "recordings": 3,
        "measured_audio_bytes": 12,
        "missing": 1,
        "unavailable": 1,
    }
    assert housekeeping.report()["expired_unpublished"] == measured["drafts"]
    assert check(host.get(path + "/manage"))["fortunes"][0]["display_text"] == "Успех!"
    assert audio_store.size(keys[0]) == 12
