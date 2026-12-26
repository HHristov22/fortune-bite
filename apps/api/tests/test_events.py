"""Transactional event invariants, visibility and scheduling on PostgreSQL."""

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
        group = host.post(
            "/groups", json={"name": "Христови", "default_target_count": 4}
        ).json()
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
    clients, users, _, path = party
    host = clients["maria"]
    data = {
        "expected_version": 1,
        "participant_ids": [users["maria"]],
        "audio_mode": "text_only",
        "ends_at": (datetime.now(UTC) + timedelta(days=2)).isoformat(),
        **options,
    }
    check(host.patch(path, json=data))
    check(action(host, path, "collect"))
    return host


def write(client, path, value):
    return client.post(path + "/fortunes", json={"display_text": value})


def role(party, actor, action="promote"):
    clients, users, group, _ = party
    result = clients["maria"].patch(
        group + "/members/" + users[actor], json={"action": action}
    )
    assert result.status_code == 204


def test_mixed_and_visibility(party):
    clients, ids, group, path = party
    host, member, friend = clients["maria"], clients["hristo"], clients["yana"]
    check(
        host.patch(
            group, json={"default_target_count": 10, "default_voice_id": "yavor"}
        )
    )
    details = check(host.get(path + "/manage"))
    assert details["target_count"] == 4 and details["voice_id"] == "lora"
    assert member.get(path + "/contributions/me").status_code == 404
    assert (
        host.patch(
            path, json={"expected_version": 1, "participant_ids": list(ids.values())}
        ).status_code
        == 409
    )
    start(party, participant_ids=[ids[k] for k in ("maria", "hristo", "yana")])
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
    role(party, "hristo")
    role(party, "yana")
    check(write(member, path, "Прекрасна година!"), 201)
    assert write(friend, path, " ПРЕКРАСНА  година! ").status_code == 409
    check(write(friend, path, "Лято в планината!"), 201)
    guest = clients["guest"]
    member_view = check(guest.get(path + "/contributions/me"))
    assert (
        not member_view["can_add"]
        and not member_view["can_manage"]
        and not member_view["fortunes"]
    )
    mine = check(member.get(path + "/contributions/me"))
    assert mine["count"] == 2 and len(mine["fortunes"]) == 1
    assert mine["fortunes"][0]["author_id"] == ids["hristo"]
    url = path + "/fortunes/" + mine["fortunes"][0]["id"]
    data = {"display_text": "Щастлива година!", "content_version": 1}
    assert host.patch(url, json=data).status_code == 403
    assert guest.delete(url, headers={"If-Match": "1"}).status_code == 403
    role(party, "hristo", "demote")
    assert member.patch(url, json=data).status_code == 403
    assert member.delete(url, headers={"If-Match": "1"}).status_code == 403
    role(party, "hristo")
    check(member.patch(url, json=data))
    assert member.patch(url, json=data).status_code == 409
    assert host.delete(url, headers={"If-Match": "1"}).status_code == 409
    assert check(host.delete(url, headers={"If-Match": '"2"'}))["count"] == 1
    check(write(member, path, "Пътуване до Нова Зеландия!"), 201)
    check(write(member, path, "Дълга ваканция!"), 201)
    assert action(host, path, "prepare").status_code == 409
    assert action(host, path, "publish", mode="now").status_code == 409
    extra = check(member.get(path + "/contributions/me"))["fortunes"][0]["id"]
    check(member.delete(path + "/fortunes/" + extra, headers={"If-Match": "1"}))
    assert check(action(host, path, "fill-builtin"))["added"] == 2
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
    assert check(clients["guest"].get("/groups"))[0]["nearest_event"] is None
    assert write(guest, path, "Без права").status_code == 403
    assert friend.patch(url, json=data).status_code == 409
    assert action(host, path, "collect", confirm=True).status_code == 409
    assert clients["guest"].get(path + "/contributions/me").status_code == 404
    assert check(action(host, path, "close"))["status"] == "closed"


@pytest.mark.parametrize("fill", [True, False])
def test_last_slot(party, fill):
    clients, _, _, path = party
    host = start(party, target_count=1, source_mode="mixed" if fill else "manual")
    role(party, "hristo")
    role(party, "yana")
    v = version(host, path)

    def second():
        if fill:
            return host.post(path + "/fill-builtin", json={"expected_version": v})
        return write(clients["yana"], path, "Пътешествие!")

    if not fill:
        assert action(host, path, "fill-builtin").status_code == 403
    statuses = race(second, lambda: write(clients["hristo"], path, "Здраве!"))
    assert statuses in ([200, 409], [201, 409])
    with core.engine.connect() as conn:
        assert (
            conn.scalar(
                text("SELECT count(*) FROM fortunes WHERE event_id=:e"),
                {"e": path.split("/")[-1]},
            )
            == 1
        )


def test_builtin_schedule_with_explicit_offset(party):
    clients, _, _, path = party
    host = clients["maria"]
    for value in [
        "2032-03-28T03:30:00",
        "2032-10-31T03:30:00",
        "2032-03-28T03:30:00+02:00",
        "2032-03-28T03:30:00+03:00",
    ]:
        assert (
            host.patch(
                path, json={"expected_version": 1, "starts_at": value}
            ).status_code
            == 422
        )
    assert (
        host.patch(
            path, json={"expected_version": 1, "timezone": "Unknown/City"}
        ).status_code
        == 422
    )
    october_end = datetime(datetime.now(UTC).year + 2, 10, 31, tzinfo=UTC)
    transition = (october_end - timedelta(days=(october_end.weekday() + 1) % 7)).date()
    start(
        party,
        source_mode="builtin",
        starts_at=f"{transition}T03:30:00+03:00",
        ends_at=f"{transition}T03:30:00+02:00",
    )
    assert write(host, path, "Без право").status_code == 403
    assert check(action(host, path, "fill-builtin"))["added"] == 4
    check(action(host, path, "prepare"))
    scheduled = check(action(host, path, "publish", mode="scheduled"))
    assert scheduled["status"] == "scheduled"
    assert check(action(host, path, "fill-builtin", count=2))["remaining"] == 6
    expanded = check(write(host, path, "Допълнение!"), 201)
    assert expanded["source_mode"] == "mixed" and expanded["target_count"] == 7
    assert expanded["status"] == "scheduled"
    assert datetime.fromisoformat(scheduled["ends_at"]) - datetime.fromisoformat(
        scheduled["starts_at"]
    ) == timedelta(hours=1)


def test_removed_participant_and_reopen(party):
    clients, ids, group, path = party
    host = start(party, target_count=1, participant_ids=[ids["hristo"]])
    role(party, "hristo")
    check(write(clients["hristo"], path, "Късмет!"), 201)
    role(party, "hristo", "demote")
    check(action(host, path, "prepare"))
    assert host.patch(
        group + "/members/" + ids["hristo"], json={"action": "remove"}
    ).is_success
    assert action(host, path, "publish", mode="now").status_code == 409
    assert action(host, path, "collect").status_code == 409
    check(action(host, path, "collect", confirm=True, draft=True))
    assert (
        host.patch(
            path,
            json={
                "expected_version": version(host, path),
                "participant_ids": [ids["maria"]],
                "source_mode": "builtin",
            },
        ).status_code
        == 409
    )
    check(
        host.patch(
            path,
            json={
                "expected_version": version(host, path),
                "participant_ids": [ids["maria"]],
            },
        )
    )
    check(action(host, path, "collect"))
    assert (
        check(host.get(path + "/manage"))["fortunes"][0]["author_id"] == ids["hristo"]
    )


@pytest.mark.skipif(find_spec("audio") is None, reason="Requires the M5 queue")
def test_required_audio_blocks_publication(party):
    _, _, _, path = party
    host = start(party, audio_mode="required", target_count=1)
    assert write(host, path, "［забранено］").status_code == 422
    check(write(host, path, "Здраве!"), 201)
    assert check(action(host, path, "prepare"), 202)["status"] == "preparing"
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
    host = start(party, source_mode="builtin", target_count=1)
    check(action(host, path, "fill-builtin"))
    check(action(host, path, "prepare"))
    check(action(host, path, "publish", mode="now"))
    assert clients["guest"].post(path + "/draw", json={}).status_code == 404
    result = check(host.post(path + "/draw", json={}), 201)
    assert result["source"] == "builtin" and result["author_username"] is None
    assert check(host.get(path + "/me"))["result"] == result
    assert not check(clients["guest"].get("/history"))
    check(action(host, path, "close"))
    with core.engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE events SET closed_at=now()-interval '91 days',purge_after=now()-interval '1 day' WHERE id=:e"
            ),
            {"e": path.split("/")[-1]},
        )
    assert host.get(path + "/manage").status_code == 404
    assert not check(host.get(group + "/events"))
    assert not check(host.get("/history"))


def test_replenishment_and_group_privacy(party):
    clients, ids, group, path = party
    host = start(
        party,
        source_mode="builtin",
        target_count=2,
        participant_ids=[ids["maria"], ids["hristo"]],
    )
    member = clients["hristo"]
    check(action(host, path, "fill-builtin"))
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
    counts = check(clients["guest"].get(group + "/counts"))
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
    role(party, "hristo", "remove")
    assert member.get(group + "/counts").status_code == 404
    assert len(check(host.get(group + "/counts"))) == 4
    check(action(host, path, "close"))
    assert write(host, path, "Късна добавка").status_code == 409


def test_expired_tray_cannot_be_extended(party):
    _, _, _, path = party
    host = start(party, target_count=1)
    check(write(host, path, "Пролет!"), 201)
    check(action(host, path, "prepare"))
    check(action(host, path, "publish", mode="now"))
    with core.engine.begin() as conn:
        conn.execute(
            text("""UPDATE events SET starts_at=now()-interval '2 hours',
            ends_at=now()-interval '1 hour' WHERE id=:e"""),
            {"e": path.split("/")[-1]},
        )
    assert write(host, path, "Лято!").status_code == 409
    assert action(host, path, "fill-builtin").status_code == 409


def test_glaslab_input_limits(party):
    host = start(party, audio_mode="required")
    path = party[-1]
    for invalid in ("а" * 101, "你好", "[тест]"):
        assert write(host, path, invalid).status_code == 422
    assert write(host, path, "а" * 100 + " здраве!").is_success
