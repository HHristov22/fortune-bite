"""Owner succession, eligibility and concurrent departures on PostgreSQL."""

from datetime import date, timedelta
from uuid import UUID

from sqlalchemy import text
from test_groups import household, race

import auth
import core
import events


def table(owner, *guests):
    group = owner.post("/groups", json={"name": "Семейна трапеза"}).json()
    for guest in guests:
        assert guest.post("/groups/join", json={"code": group["code"]}).is_success
    return "/groups/" + group["id"]


def test_leave_selects_only_active_guests_and_keeps_moderation():
    with household(events.router) as (clients, users):
        owner, guest, former = (clients[k] for k in ("hristo", "yana", "guest"))
        path = table(owner, guest, former)
        assert former.delete(path + "/membership").status_code == 204
        event = owner.post(
            path + "/events",
            json={
                "title": "Събиране",
                "audio_mode": "text_only",
                "ends_on": (date.today() + timedelta(days=2)).isoformat(),
                "collect": True,
            },
        ).json()
        event_path = "/events/" + event["id"]
        assert guest.post(
            event_path + "/fortunes", json={"display_text": "Щастие!"}
        ).is_success
        assert owner.delete(path + "/membership").status_code == 204
        assert owner.get(path).status_code == 404
        assert guest.get(path).json()["role_label"] == "Чорбаджийка"
        proposals = guest.get(event_path + "/manage").json()["proposals"]
        assert len(proposals) == 1
        assert proposals[0]["author_username"] == users["yana"]["username"]
        assert guest.post(
            event_path + "/proposals/" + proposals[0]["id"] + "/approve"
        ).is_success
        code = guest.post(path + "/codes", json={}).json()["code"]
        assert owner.post("/groups/join", json={"code": code}).is_success
        assert owner.get(path).json()["role"] == "member"
        assert (
            owner.patch(
                path + "/members/" + str(users["yana"]["id"]), json={"action": "remove"}
            ).status_code
            == 403
        )
        assert len(guest.get(path + "/members").json()) == 2


def test_simultaneous_last_two_departures_never_orphan_a_table():
    with household() as (clients, _):
        owner, guest = (clients[k] for k in ("hristo", "yana"))
        path = table(owner, guest)
        assert race(
            lambda: owner.delete(path + "/membership"),
            lambda: guest.delete(path + "/membership"),
        ) == [204, 409]
        visible = [
            r.json() for client in (owner, guest) if (r := client.get(path)).is_success
        ]
        assert [row["role"] for row in visible] == ["owner"]


def test_owner_account_deletion_is_atomic_across_tables():
    with household(auth.router) as (clients, users):
        owner, guest, other = (clients[k] for k in ("maria", "hristo", "yana"))
        pwd = "test-password"
        with core.engine.begin() as conn:
            conn.execute(
                text("UPDATE users SET password_hash=:password WHERE id=:u"),
                {"password": auth.hasher.hash(pwd), "u": users["maria"]["id"]},
            )
        first = table(owner, guest, other)
        second = table(owner, other)
        alone = table(owner)

        def remove():
            return owner.request("DELETE", "/me", json={"password": pwd})

        assert remove().status_code == 409
        for path in (first, second, alone):
            assert owner.get(path).json()["role"] == "owner"
        assert owner.post(alone + "/archive").is_success
        assert remove().status_code == 204
        assert other.get(second).json()["role_label"] == "Чорбаджийка"
        members = guest.get(first + "/members").json()
        assert len(members) == 2
        assert sorted(row["role"] for row in members) == ["member", "owner"]
        assert {row["username"] for row in members} == {
            users["hristo"]["username"],
            users["yana"]["username"],
        }
        with core.engine.connect() as conn:
            assert (
                conn.scalar(
                    text(
                        "SELECT count(*) FROM audit_log WHERE group_id=ANY(:groups) AND action='owner.assigned'"
                    ),
                    {
                        "groups": [
                            UUID(path.split("/")[-1]) for path in (first, second, alone)
                        ]
                    },
                )
                == 2
            )
