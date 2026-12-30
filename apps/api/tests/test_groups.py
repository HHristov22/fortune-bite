"""Integration tests with real transactions, isolated household and controlled identity."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from secrets import choice, randbelow
from string import ascii_lowercase
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from sqlalchemy import text

from bootstrap import configure
from config.settings import local
from data.audio import formats, queue
from data.database import runtime
from data.inbox_stream import subscribe
from domain.policies.invitations import (
    INVITATION_ATTEMPTS,
    INVITATION_HOURS,
    INVITATION_WINDOW_SECONDS,
)
from presentation.dependencies import current_user
from presentation.inbox import inbox_events
from presentation.routers import draws, groups


def race(*calls):
    barrier = Barrier(len(calls))

    def run(call):
        barrier.wait(timeout=10)
        return call().status_code

    with ThreadPoolExecutor(max_workers=len(calls)) as pool:
        return sorted(pool.map(run, calls))


@contextmanager
def household(*routers):
    assert local
    identities = {}
    with runtime.engine.begin() as conn:
        for actor in ["maria", "hristo", "yana", "outsider", "guest"]:
            name = (
                "".join(choice(ascii_lowercase) for _ in range(3))
                + f"{randbelow(10000):04d}"
            )
            identities[actor] = dict(
                conn.execute(
                    text("""INSERT INTO users(email,first_name,middle_name,last_name,username,avatar_id,gender)
                VALUES(:email,'Тест','Примерен','Потребител',:username,12,:gender) RETURNING id,username"""),
                    {
                        "email": f"{uuid4()}@example.test",
                        "username": name,
                        "gender": "female" if actor in ("maria", "yana") else "male",
                    },
                )
                .mappings()
                .one()
            )
    app = FastAPI()
    configure(app)
    app.include_router(groups.router)
    for router in routers:
        app.include_router(router)

    def identity(request: Request):
        return identities[request.headers["actor"]]

    app.dependency_overrides[current_user] = identity
    clients = {actor: TestClient(app, headers={"actor": actor}) for actor in identities}
    try:
        yield clients, identities
    finally:
        for client in clients.values():
            client.close()
        with runtime.engine.begin() as conn:
            users = [row["id"] for row in identities.values()]
            gids = (
                conn.execute(
                    text(
                        "SELECT DISTINCT group_id FROM memberships WHERE user_id=ANY(:users)"
                    ),
                    {"users": users},
                )
                .scalars()
                .all()
            )
            for table in [
                "audit_log",
                "events",
                "personal_invites",
                "invites",
                "memberships",
            ]:
                conn.execute(
                    text(f"DELETE FROM {table} WHERE group_id=ANY(:gids)"),
                    {"gids": gids},
                )
            conn.execute(text("DELETE FROM groups WHERE id=ANY(:gids)"), {"gids": gids})
            conn.execute(
                text("DELETE FROM users WHERE id=ANY(:users)"), {"users": users}
            )


@pytest.fixture
def family():
    with household(draws.router) as data:
        yield data


def test_retired_group_fields_and_access_audit(family):
    clients, _ = family
    host = clients["maria"]
    group = host.post("/groups", json={"name": "Тест"}).json()
    path = "/groups/" + group["id"]
    for field, value in [
        ("default_target_count", 8),
        ("default_source_mode", "manual"),
    ]:
        assert field not in group and field not in host.get(path).json()
        assert (
            host.post("/groups", json={"name": "Тест", field: value}).status_code == 422
        )
        assert host.patch(path, json={field: value}).status_code == 422
    assert host.patch(path, json={"default_voice_id": "yavor"}).status_code == 422
    assert (
        host.patch(path, json={"name": "Смяна", "kind": "friends"}).status_code == 422
    )
    assert host.patch(path, json={}).status_code == 422
    assert host.get(path).json()["name"] == "Тест"
    renamed = host.patch(path, json={"name": "Тест 2"}).json()
    assert renamed["name"] == "Тест 2" and renamed["kind"] == group["kind"]
    assert clients["yana"].post("/groups/join", json={"code": group["code"]}).is_success
    with runtime.engine.connect() as conn:
        assert sorted(
            conn.scalars(
                text("SELECT action FROM audit_log WHERE group_id=:g"),
                {"g": group["id"]},
            )
        ) == ["code.issue", "code.join"]


def test_private_invitations_and_roles(family):
    clients, users = family
    owner, member, target = clients["maria"], clients["hristo"], clients["yana"]
    group = owner.post("/groups", json={"name": "Христови"}).json()
    path = f"/groups/{group['id']}"
    assert group["role"] == "owner"
    assert target.get(path).status_code == 404
    assert "code" not in owner.get(path).json()
    assert member.post("/groups/join", json={"code": group["code"]}).status_code == 200
    assert owner.get(path + "/audio-status").json()["ready"] == 0
    assert member.get(path + "/audio-status").status_code == 403
    assert target.get(path + "/audio-status").status_code == 404
    assert member.get(path + "/members").status_code == 200
    assert member.patch(path, json={"name": "При приятели"}).status_code == 403

    def invite(name):
        return member.post(path + "/invitations", json={"username": name})

    assert invite("@ana").status_code == 422
    assert invite(users["hristo"]["username"]).status_code == 409
    name = "@" + users["yana"]["username"].upper()
    invitation = invite(name).json()
    assert invite(name).status_code == 409
    inbox = target.get("/invitations").json()
    assert len(inbox) == 1
    assert inbox[0]["invited_by"] == "Тест Потребител"
    action = "/invitations/" + invitation["id"]
    assert owner.post(action + "/accept").status_code == 404
    assert target.post(action + "/decline").status_code == 204
    assert target.get(path).status_code == 404
    action = "/invitations/" + invite(name).json()["id"] + "/accept"
    assert target.post(action).status_code == 200
    assert target.post(action).status_code == 409
    assert len(owner.get(path + "/members").json()) == 3
    target_url = path + "/members/" + str(users["yana"]["id"])
    for action in ("promote", "demote", "transfer"):
        assert owner.patch(target_url, json={"action": action}).status_code == 422
    assert target.patch(path, json={"name": "Семейство"}).status_code == 403
    assert member.patch(target_url, json={"action": "remove"}).status_code == 403
    owner_url = path + "/members/" + str(users["maria"]["id"])
    assert owner.patch(owner_url, json={"action": "remove"}).status_code == 403
    assert owner.patch(path, json={"name": "Ново име"}).json()["name"] == "Ново име"
    assert owner.patch(target_url, json={"action": "remove"}).status_code == 204
    assert target.get(path).status_code == 404


def test_code_limits_and_invite_race(family):
    clients, users = family
    owner, member, target = clients["maria"], clients["hristo"], clients["yana"]
    group = owner.post("/groups", json={"name": "Семейство"}).json()
    path = "/groups/" + group["id"]
    for options in ({"max_uses": 1}, {"expires_in_days": 7}):
        assert owner.post(path + "/codes", json=options).status_code == 422
    code = owner.post(path + "/codes").json()

    def join(client, token):
        return client.post("/groups/join", json={"code": token})

    assert join(member, code["code"]).status_code == 200
    assert join(member, code["code"]).status_code == 200
    guest = clients["guest"]
    assert join(guest, code["code"]).status_code == 200
    with runtime.engine.connect() as conn:
        assert conn.execute(
            text(
                """select uses,max_uses,expires_at-created_at=:hours*interval '1 hour' from invites where id=:id"""
            ),
            {"id": code["id"], "hours": INVITATION_HOURS},
        ).one() == (2, None, True)
    assert guest.delete(path + "/membership").is_success
    assert owner.delete(path + "/codes/" + code["id"]).status_code == 204
    assert join(member, code["code"]).status_code == 409
    expired = owner.post(path + "/codes", json={}).json()
    with runtime.engine.begin() as conn:
        conn.execute(
            text("""UPDATE invites SET created_at=now()-interval '2 days',expires_at=now()-interval '1 day'
            WHERE id=:i"""),
            {"i": expired["id"]},
        )
    assert join(target, expired["code"]).status_code == 409
    invite = member.post(
        path + "/invitations", json={"username": users["yana"]["username"]}
    ).json()
    statuses = race(
        lambda: join(target, group["code"]),
        lambda: target.post("/invitations/" + invite["id"] + "/accept"),
    )
    assert statuses in ([200, 200], [200, 409])
    assert target.get("/invitations").json() == []
    assert target.get(path).json()["role"] == "member"
    assert len(owner.get(path + "/members").json()) == 3
    second = target.post("/groups", json={"name": "Втора"}).json()
    assert second["role"] == "owner" and len(target.get("/groups").json()) == 2


def test_member_identity_visible_only_in_active_group(family):
    clients, users = family
    owner, member, outsider = clients["maria"], clients["hristo"], clients["yana"]
    group = owner.post("/groups", json={"name": "Само за членове"}).json()
    path = "/groups/" + group["id"]
    assert member.post("/groups/join", json={"code": group["code"]}).is_success
    assert outsider.get(path + "/counts").status_code == 404
    assert outsider.get(path + "/members").status_code == 404
    keys = {"username", "first_name", "last_name", "avatar_id"}
    for viewer, route, extra in [
        (member, "/counts", {"role", "role_label", "draw_count"}),
        (owner, "/members", {"id", "role", "role_label"}),
    ]:
        rows = viewer.get(path + route).json()
        assert len(rows) == 2
        for row in rows:
            assert set(row) == keys | extra
            assert (
                row["first_name"] == "Тест"
                and row["last_name"] == "Потребител"
                and row["avatar_id"] == 12
            )
    assert owner.patch(
        path + "/members/" + str(users["hristo"]["id"]), json={"action": "remove"}
    ).is_success
    assert member.get(path + "/counts").status_code == 404
    assert len(owner.get(path + "/counts").json()) == 1


def test_named_voice_selection():
    from presentation.routers import audio

    with household(audio.router) as (clients, _):
        host = clients["maria"]
        voices = host.get("/voices").json()
        assert {v["id"]: v["label"] for v in voices} == {
            "yavor": "Явор",
            "niki": "Ники",
            "ivo": "Иво",
            "lora": "Лора",
            "vera": "Вера",
            "siyana": "Сияна",
        }
        assert host.get("/voices/woman/sample").status_code == 404
        assert (
            host.post(
                "/groups", json={"name": "Тест", "default_voice_id": "woman"}
            ).status_code
            == 422
        )


def test_codes_are_managed_by_owner_but_named_invites_are_private(family):
    clients, users = family
    owner, member, guest, outsider = (
        clients[i] for i in ("maria", "hristo", "yana", "outsider")
    )
    group = owner.post("/groups", json={"name": "Събиране"}).json()
    path = "/groups/" + group["id"]
    codes = path + "/codes"
    assert outsider.post(codes, json={}).status_code == 404
    assert outsider.get(codes).status_code == 404
    assert member.post("/groups/join", json={"code": group["code"]}).is_success
    assert member.get(codes).status_code == 403
    issued = member.post(codes, json={}).json()
    token = codes + "/" + issued["id"]
    assert guest.post("/groups/join", json={"code": issued["code"]}).is_success
    assert guest.get(codes).status_code == 403
    assert outsider.delete(token).status_code == 404
    issued_codes = owner.get(codes).json()
    assert len(issued_codes) == 2
    assert issued_codes[0]["id"] == issued["id"]
    assert issued_codes[0]["created_by"] == users["hristo"]["username"]
    assert "code" not in issued_codes[0] and "code_digest" not in issued_codes[0]
    assert len(owner.get(codes).json()) == 2
    assert guest.delete(token).status_code == 403
    assert owner.delete(token).status_code == 204
    assert (
        outsider.post("/groups/join", json={"code": issued["code"]}).status_code == 409
    )
    second = guest.post(codes, json={}).json()
    assert owner.delete(codes + "/" + second["id"]).status_code == 204
    sent = path + "/invitations"
    invitation = guest.post(
        sent, json={"username": users["outsider"]["username"]}
    ).json()
    assert member.get(sent).json() == []
    assert member.delete(sent + "/" + invitation["id"]).status_code == 404
    assert owner.get(sent).json() == []
    assert owner.delete(sent + "/" + invitation["id"]).status_code == 404
    assert guest.delete(sent + "/" + invitation["id"]).status_code == 204


@pytest.mark.parametrize("archived", [False, True])
def test_owner_can_permanently_delete_active_and_legacy_tables(family, archived):
    clients, users = family
    owner, member, guest = (clients[i] for i in ("maria", "yana", "guest"))
    group = owner.post("/groups", json={"name": "Трапеза"}).json()
    path = "/groups/" + group["id"]
    assert member.post("/groups/join", json={"code": group["code"]}).is_success
    assert member.post(
        path + "/invitations", json={"username": users["guest"]["username"]}
    ).is_success
    code = member.post(path + "/codes", json={}).json()["code"]
    assert len(guest.get("/invitations").json()) == 1
    former = clients["hristo"]
    assert former.post("/groups/join", json={"code": group["code"]}).is_success
    assert former.delete(path + "/membership").is_success
    if archived:
        with runtime.engine.begin() as conn:
            conn.execute(
                text("UPDATE groups SET archived_at=now() WHERE id=:g"),
                {"g": group["id"]},
            )
    assert owner.post(path + "/archive").status_code == 404
    assert owner.post(path + "/restore").status_code == 404
    assert former.delete(path).status_code == 404
    assert guest.delete(path).status_code == 404
    assert member.delete(path).status_code == 403
    assert not member.get("/groups/archived").json()
    listing = "/groups/archived" if archived else "/groups"
    assert owner.get(listing).json()[0]["id"] == group["id"]
    assert owner.delete(path).status_code == 204
    assert owner.delete(path).status_code == 404
    assert member.get(path).status_code == 404
    assert member.post(path + "/codes", json={}).status_code == 404
    assert not guest.get("/invitations").json()
    assert not owner.get("/groups").json()
    assert not owner.get("/groups/archived").json()
    for token in [code, group["code"]]:
        assert guest.post("/groups/join", json={"code": token}).status_code == 409
    with runtime.engine.connect() as conn:
        for table in [
            "audit_log",
            "events",
            "personal_invites",
            "invites",
            "memberships",
            "groups",
        ]:
            field = "id" if table == "groups" else "group_id"
            assert not conn.scalar(
                text(f"SELECT 1 FROM {table} WHERE {field}=:g"), {"g": group["id"]}
            )


def test_delete_preserves_only_received_text_and_retires_audio(family):
    clients, users = family
    owner, guest = clients["maria"], clients["guest"]
    group = owner.post("/groups", json={"name": "Бъдни вечер"}).json()
    assert guest.post("/groups/join", json={"code": group["code"]}).is_success
    params = dict(
        g=group["id"],
        e=group["event_id"],
        host=users["maria"]["id"],
        guest=users["guest"]["id"],
        key=f"{uuid4()}{formats.registry.current.EXTENSION}",
        revision=formats.registry.current.MODEL_REVISION,
    )
    with runtime.engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE events SET status='open',starts_at=now(),model_revision=:revision WHERE id=:e"
            ),
            params,
        )
        params["f"] = conn.scalar(
            text("""INSERT INTO fortunes(event_id,group_id,author_id,display_text,spoken_text,normalized_key)
          VALUES(:e,:g,:host,'Успех','Успех',encode(sha256(convert_to('успех','UTF8')),'hex')) RETURNING id"""),
            params,
        )
        conn.execute(
            text("INSERT INTO draws(event_id,user_id,fortune_id) VALUES(:e,:guest,:f)"),
            params,
        )
        params["fingerprint"] = queue.fingerprint(
            queue.versions(conn, params["e"], params["f"])[0]
        )
        params["asset"] = conn.scalar(
            text("""INSERT INTO audio_assets(event_id,fortune_id,fingerprint,status,object_key,duration_ms)
                    VALUES(:e,:f,:fingerprint,'ready',:key,100) RETURNING id"""),
            params,
        )
        conn.execute(
            text("INSERT INTO jobs(asset_id,status) VALUES(:asset,'succeeded')"), params
        )
    assert guest.get("/history").json()[0]["audio_url"]
    assert owner.delete("/groups/" + group["id"]).status_code == 204
    [memory] = guest.get("/history").json()
    # Membership is gone and the last title may postdate the recipient's access.
    assert memory["title"] == memory["group_name"] == "Трапеза"
    assert memory["display_text"] == "Успех"
    assert memory["author_name"] == "Тест Потребител"
    assert not memory["accessible"] and memory["audio_url"] is None
    assert owner.get("/history").json() == []
    with runtime.engine.begin() as conn:
        for table in ("draws", "fortunes", "audio_assets"):
            assert not conn.scalar(
                text(f"SELECT 1 FROM {table} WHERE event_id=:e"), params
            )
        assert not conn.scalar(text("SELECT 1 FROM jobs WHERE asset_id=:asset"), params)
        assert conn.scalar(
            text("DELETE FROM retired_objects WHERE object_key=:key RETURNING true"),
            params,
        )
    assert guest.delete("/history/" + memory["draw_id"]).status_code == 404
    assert guest.get("/history").json() == [memory]


def test_draw_during_deletion_is_either_preserved_or_denied(family):
    clients, users = family
    owner, guest = clients["maria"], clients["guest"]
    group = owner.post(
        "/groups", json={"name": "Среща", "audio_mode": "text_only"}
    ).json()
    assert guest.post("/groups/join", json={"code": group["code"]}).is_success
    with runtime.engine.begin() as conn:
        params = dict(e=group["event_id"], host=users["maria"]["id"])
        conn.execute(
            text("UPDATE events SET status='open',starts_at=now() WHERE id=:e"), params
        )
        conn.execute(
            text("""INSERT INTO fortunes(event_id,group_id,author_id,display_text,spoken_text,normalized_key)
                SELECT id,group_id,:host,'Мечти','Мечти',encode(sha256(convert_to('мечти','UTF8')),'hex')
                FROM events WHERE id=:e"""),
            params,
        )
    statuses = race(
        lambda: guest.post("/events/" + group["event_id"] + "/draw", json={}),
        lambda: owner.delete("/groups/" + group["id"]),
    )
    assert statuses in ([201, 204], [204, 404])
    history = guest.get("/history").json()
    if 201 in statuses:
        [memory] = history
        assert memory["display_text"] == "Мечти" and not memory["accessible"]
    else:
        assert history == []


def test_owner_departure_and_permanent_deletion_are_serialized(family):
    clients, _ = family
    owner, guest = clients["maria"], clients["guest"]
    group = owner.post("/groups", json={"name": "Празник"}).json()
    path = "/groups/" + group["id"]
    assert guest.post("/groups/join", json={"code": group["code"]}).is_success
    assert race(
        lambda: owner.delete(path),
        lambda: owner.delete(path + "/membership"),
    ) == [204, 404]
    result = guest.get(path)
    if result.is_success:
        assert result.json()["role"] == "owner"
        assert owner.delete(path).status_code == 404
    else:
        assert result.status_code == 404


def test_only_member_cannot_leave_and_removal_is_serialized(family):
    clients, users = family
    owner, guest = clients["maria"], clients["hristo"]
    group = owner.post("/groups", json={"name": "Край елхата"}).json()
    path = "/groups/" + group["id"]
    leave = path + "/membership"
    assert guest.delete(leave).status_code == 404
    response = owner.delete(leave)
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "group_owner"
    assert guest.post("/groups/join", json={"code": group["code"]}).is_success
    statuses = race(
        lambda: guest.delete(leave),
        lambda: owner.patch(
            path + "/members/" + str(users["hristo"]["id"]), json={"action": "remove"}
        ),
    )
    assert statuses == [204, 404]
    assert guest.get(path).status_code == 404
    assert owner.get(path).json()["role"] == "owner"


@pytest.mark.parametrize("depart", ["remove", "leave_member"])
def test_active_group_counts_and_reentry(family, depart):
    clients, users = family
    owner, member, guest = (clients[i] for i in ("maria", "hristo", "guest"))
    group = owner.post("/groups", json={"name": "Кръг"}).json()
    path = "/groups/" + group["id"]
    for c in (member, guest):
        assert c.post("/groups/join", json={"code": group["code"]}).is_success
    member_path = path + "/members/" + str(users["hristo"]["id"])
    outsider = clients["outsider"]
    member_code = member.post(path + "/codes", json={}).json()["code"]
    invitation = member.post(
        path + "/invitations", json={"username": users["outsider"]["username"]}
    ).json()
    assert len(outsider.get("/invitations").json()) == 1
    params = dict(
        g=group["id"], host=users["maria"]["id"], participant=users["hristo"]["id"]
    )
    with runtime.engine.begin() as conn:
        params["e"] = conn.scalar(
            text("""UPDATE events SET target_count=1,status='open',starts_at=now(),
            audio_mode='text_only' WHERE group_id=:g RETURNING id"""),
            params,
        )
        params["f"] = conn.scalar(
            text("""INSERT INTO fortunes(event_id,group_id,author_id,display_text,spoken_text,normalized_key)
          VALUES(:e,:g,:host,'Успех','Успех',encode(sha256(convert_to('успех','UTF8')),'hex')) RETURNING id"""),
            params,
        )
        conn.execute(
            text(
                "INSERT INTO draws(event_id,user_id,fortune_id) VALUES(:e,:participant,:f)"
            ),
            params,
        )
        conn.execute(
            text(
                """INSERT INTO fortune_proposals(event_id,user_id,group_id,display_text,normalized_key)
                VALUES(:e,:participant,:g,'Късмет',encode(sha256(convert_to('късмет','UTF8')),'hex'))"""
            ),
            params,
        )
    counts = path + "/counts"
    scoped = counts + "?event_id=" + str(params["e"])
    assert clients["outsider"].get(scoped).status_code == 404
    for client in (owner, member, guest):
        assert sorted(r["draw_count"] for r in client.get(scoped).json()) == [0, 0, 1]
        assert sum(r["draw_count"] for r in client.get(counts).json()) == 1
    if depart == "remove":
        assert owner.patch(member_path, json={"action": "remove"}).is_success
    else:
        assert member.delete(path + "/membership").status_code == 204
        assert member.delete(path + "/membership").status_code == 404
    assert outsider.post("/groups/join", json={"code": member_code}).status_code == 409
    assert outsider.get("/invitations").json() == []
    assert (
        outsider.post("/invitations/" + invitation["id"] + "/accept").status_code == 409
    )
    assert member.get(path).status_code == 404
    assert owner.patch(path, json={"name": "Нов кръг"}).is_success
    history = member.get("/history").json()
    assert history[0]["title"] == history[0]["group_name"] == "Трапеза"
    assert len(history) == 1 and history[0]["display_text"] == "Успех"
    assert not history[0]["accessible"] and history[0]["audio_url"] is None
    assert member.get(scoped).status_code == 404
    assert [r["draw_count"] for r in guest.get(scoped).json()] == [0, 0]
    assert member.post("/groups/join", json={"code": group["code"]}).status_code == 409
    code = owner.post(path + "/codes", json={}).json()["code"]
    assert member.post("/groups/join", json={"code": code}).is_success
    assert member.get(path).json()["role"] == "member"
    [visible] = member.get("/history").json()
    assert visible["title"] == visible["group_name"] == "Нов кръг"
    assert visible["accessible"]
    assert outsider.get("/invitations").json() == []
    assert sorted(r["draw_count"] for r in member.get(scoped).json()) == [0, 0, 1]
    with runtime.engine.connect() as conn:
        assert not conn.scalar(
            text("SELECT count(*) FROM fortune_proposals WHERE event_id=:e"), params
        )


def test_role_label_depends_on_table_and_current_profile(family):
    clients, users = family
    female, male = clients["maria"], clients["hristo"]
    for host, guest, owner_label, member_label in [
        (female, male, "Чорбаджийка", "Гост"),
        (male, female, "Чорбаджия", "Гостенка"),
    ]:
        group = host.post("/groups", json={"name": "Обща маса"}).json()
        path = "/groups/" + group["id"]
        assert group["role_label"] == owner_label
        assert guest.post("/groups/join", json={"code": group["code"]}).is_success
        assert guest.get(path).json()["role_label"] == member_label
        for route in ("/members", "/counts"):
            assert {
                m["role"]: m["role_label"] for m in guest.get(path + route).json()
            } == {
                "owner": owner_label,
                "member": member_label,
            }
    with runtime.engine.begin() as conn:
        conn.execute(
            text("update users set gender='male' where id=:u"),
            {"u": users["maria"]["id"]},
        )
    assert {g["role_label"] for g in female.get("/groups").json()} == {
        "Чорбаджия",
        "Гост",
    }


def test_shared_invite_rate_limit_and_expiry(family):
    clients, users = family
    host = clients["maria"]
    group = host.post("/groups", json={"name": "24 часа"}).json()
    path = "/groups/" + group["id"]
    invitation = host.post(
        path + "/invitations", json={"username": users["hristo"]["username"]}
    ).json()
    with runtime.engine.connect() as conn:
        assert conn.scalar(
            text(
                """select expires_at-created_at=:hours*interval '1 hour' from personal_invites where id=:i"""
            ),
            {"i": invitation["id"], "hours": INVITATION_HOURS},
        )
    for _ in range(INVITATION_ATTEMPTS - 2):
        assert host.post(path + "/codes").status_code == 201
    blocked = host.post(
        path + "/invitations", json={"username": users["yana"]["username"]}
    )
    assert blocked.status_code == 429
    assert 0 < int(blocked.headers["retry-after"]) <= INVITATION_WINDOW_SECONDS
    assert host.post(path + "/codes").status_code == 429
    assert clients["yana"].get("/invitations").json() == []


def test_realtime_hints_only_reach_recipient_after_commit(family):
    clients, users = family
    host = clients["maria"]
    path = (
        "/groups/"
        + host.post("/groups", json={"name": "Събиране"}).json()["id"]
        + "/invitations"
    )
    recipient = users["hristo"]

    async def verify():
        async with subscribe(str(users["yana"]["id"])) as (hub, unrelated):
            updates = inbox_events(str(recipient["id"]), subscribe)
            try:
                assert "data: sync" in await asyncio.wait_for(anext(updates), 5)
                assert not hub.closed
                # No commit means no notification.
                with runtime.engine.connect() as conn:
                    conn.execute(
                        text("select pg_notify('fortunebite_inbox',:u)"),
                        {"u": str(users["yana"]["id"])},
                    )
                result = await asyncio.to_thread(
                    host.post, path, json={"username": recipient["username"]}
                )
                assert result.status_code == 201
                assert await asyncio.wait_for(anext(updates), 3) == "data: sync\n\n"
                assert not unrelated.is_set()
                assert (
                    await asyncio.to_thread(
                        host.delete, path + "/" + result.json()["id"]
                    )
                ).is_success
                assert await asyncio.wait_for(anext(updates), 3) == "data: sync\n\n"
                assert not unrelated.is_set()
            finally:
                await updates.aclose()
        assert hub.task.done()

    asyncio.run(verify())


def test_table_signals_are_private_and_stop_on_removal(family):
    clients, users = family
    host = clients["maria"]
    table = host.post("/groups", json={"name": "Край елхата"}).json()
    path = "/groups/" + table["id"]
    guest = str(users["hristo"]["id"])
    assert (
        clients["hristo"].post("/groups/join", json={"code": table["code"]}).is_success
    )

    async def verify():
        async with (
            subscribe(str(users["yana"]["id"])) as (_, outsider),
            subscribe(str(users["maria"]["id"])) as (_, owner),
            subscribe(guest) as (_, member),
        ):
            with runtime.engine.connect() as conn:
                conn.execute(
                    text("UPDATE events SET version=version+1 WHERE group_id=:g"),
                    {"g": table["id"]},
                )
                # Roll back before the unrelated committed sync that serves as a barrier.
            with runtime.engine.begin() as conn:
                conn.execute(
                    text("SELECT pg_notify('fortunebite_inbox',:u)"), {"u": guest}
                )
            await asyncio.wait_for(member.wait(), 3)
            assert member.take() == {"sync"}
            assert not owner.is_set()
            renamed = await asyncio.to_thread(
                host.patch, path, json={"name": "Празник"}
            )
            assert renamed.is_success
            await asyncio.wait_for(member.wait(), 3)
            await asyncio.wait_for(owner.wait(), 3)
            assert member.take() == owner.take() == {"tables"}
            removed = await asyncio.to_thread(
                host.patch, path + "/members/" + guest, json={"action": "remove"}
            )
            assert removed.is_success
            await asyncio.wait_for(member.wait(), 3)
            await asyncio.wait_for(owner.wait(), 3)
            assert member.take() == {"access"}
            assert owner.take() == {"tables"}
            assert (
                await asyncio.to_thread(host.patch, path, json={"name": "Друг празник"})
            ).is_success
            await asyncio.wait_for(owner.wait(), 3)
            assert not member.is_set()
            assert not outsider.is_set()

    asyncio.run(verify())
