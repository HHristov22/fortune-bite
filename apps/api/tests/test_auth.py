import re
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import text

from core import engine, local, origin
from mail_template import ASSETS
from main import app

names = dict(
    first_name="Христо", middle_name="Кирилов", last_name="Христов", avatar_id=20
)
base = "/api/v1"
password = "12345678"


def client():
    assert local
    return TestClient(app, headers={"Origin": origin})


def check_letter(message, avatar_id):
    letter = httpx.get(
        f"http://127.0.0.1:8025/api/v1/message/{message['ID']}", trust_env=False
    ).json()
    assert not letter["Attachments"] and len(letter["Inline"]) == 3
    for part in letter["Inline"]:
        assert "cid:" + part["ContentID"] in letter["HTML"]
    expected = sha256((ASSETS / f"avatar-{avatar_id:02}.png").read_bytes()).hexdigest()
    assert expected in [
        part["Checksums"]["SHA256"].lower() for part in letter["Inline"]
    ]
    for version in ("HTML", "Text"):
        assert "Христо" in letter[version]
        assert "Кирилов" not in letter[version] and "Христов" not in letter[version]
        assert "споделяй" not in letter[version]


def challenge(c, email, action="register"):
    data = {"email": email}
    if action == "register":
        data.update(names)
    else:
        data = {"identifier": email, "password": password}
    response = c.post(f"{base}/auth/{action}/start", json=data)
    assert response.status_code == 202, response.text
    messages = httpx.get(
        "http://127.0.0.1:8025/api/v1/messages", trust_env=False
    ).json()["messages"]
    message = next(m for m in messages if m["To"][0]["Address"] == email)
    if action == "register":
        check_letter(message, names["avatar_id"])
    code = re.search(r"\b[0-9]{6}\b", message["Snippet"])[0]
    assert code not in response.text
    return {
        "password": password,
        "challenge_id": response.json()["challenge_id"],
        "code": code,
    }


def test_mailpit_and_race():
    c = client()
    assert c.get(base + "/me").status_code == 401
    assert c.get(base + "/ready").status_code == 200
    email = f"{uuid4()}@example.test"
    url = base + "/auth/register/verify"
    assert (
        c.post(base + "/auth/register/start", json={"email": email}).status_code == 422
    )
    assert (
        c.post(url, headers={"Origin": "https://wrong.test"}, json={}).status_code
        == 403
    )
    data = challenge(c, email)
    assert (
        c.post(
            base + "/auth/register/start", json={**names, "email": email}
        ).status_code
        == 429
    )
    assert c.post(base + "/auth/login/verify", json=data).status_code == 422
    data.update(names)
    assert (
        c.post(
            url, json={**data, "code": f"{(int(data['code']) + 1) % 1000000:06}"}
        ).status_code
        == 422
    )
    clients = [c, client()]
    with ThreadPoolExecutor(2) as pool:
        statuses = list(pool.map(lambda x: x.post(url, json=data).status_code, clients))
    assert sorted(statuses) == [201, 422]
    c = clients[statuses.index(201)]
    handle = c.get(base + "/me").json()["username"]
    assert re.fullmatch("hrh[0-9]{4}", handle)
    old = client()
    old.cookies.update(c.cookies)
    logout = base + "/auth/logout"
    assert c.post(logout).status_code == 403
    assert (
        c.post(logout, headers={"X-CSRF-Token": c.cookies["csrf"]}).status_code == 204
    )
    assert old.get(base + "/me").status_code == 401
    other = client()
    assert other.post(url, json=data).status_code == 422
    for identifier in (email, "@" + handle, handle.upper()):
        response = client().post(
            base + "/auth/login/start",
            json={"identifier": identifier, "password": password},
        )
        assert response.status_code == 200 and response.json() == {"username": handle}
        assert "Max-Age=604800" in response.headers["set-cookie"]
    assert (
        other.post(
            base + "/auth/login/start",
            json={"identifier": email, "password": "wrong-test-password"},
        ).status_code
        == 401
    )
    with engine.begin() as conn:
        assert (
            conn.scalar(text("select count(*) from users where email=:e"), {"e": email})
            == 1
        )
        conn.execute(text("delete from users where email=:e"), {"e": email})


def test_expired_and_locked():
    c = client()
    for expired in [True, False]:
        email = f"{uuid4()}@example.test"
        data = {**names, **challenge(c, email)}
        url = base + "/auth/register/verify"
        if expired:
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "update otp_challenges set created_at=now()-interval '20 minutes',expires_at=now()-interval '1 minute' where email=:e"
                    ),
                    {"e": email},
                )
        else:
            for _ in range(5):
                assert (
                    c.post(
                        url,
                        json={
                            **data,
                            "code": f"{(int(data['code']) + 1) % 1000000:06}",
                        },
                    ).status_code
                    == 422
                )
        assert c.post(url, json=data).status_code == 422


def test_outage(monkeypatch):
    from sqlalchemy.exc import OperationalError

    def offline():
        raise OperationalError(None, None, Exception())

    monkeypatch.setattr(engine, "connect", offline)
    c = client()
    assert c.get(base + "/health").status_code == 200
    assert c.get(base + "/ready").status_code == 503


def test_duplicate_registration_and_forced_collision(monkeypatch):
    import auth
    from auth import reserve_username
    from core import digest

    first, second = (f"{uuid4()}@example.test" for _ in range(2))
    suffix = int(uuid4().hex[:6], 16) % 10000

    def deterministic(*args):
        return reserve_username(*args, draw=lambda size: suffix % size)

    monkeypatch.setattr(auth, "reserve_username", deterministic)

    def register(email):
        c = client()
        data = challenge(c, email)
        return c.post(base + "/auth/register/verify", json={**names, **data})

    try:
        initial = register(first)
        another = register(second)
        assert initial.status_code == another.status_code == 201
        assert initial.json()["username"] != another.json()["username"]
        with engine.begin() as conn:
            conn.execute(
                text("DELETE FROM rate_limits WHERE key=:key"),
                {"key": digest("register:" + first)},
            )
        assert register(first).status_code == 409
    finally:
        with engine.begin() as conn:
            conn.execute(
                text("DELETE FROM users WHERE email IN (:first,:second)"),
                {"first": first, "second": second},
            )


def test_sliding_168_hours_and_step_up():
    email = f"{uuid4()}@example.test"
    c = client()
    assert (
        c.post(
            base + "/auth/register/verify", json={**names, **challenge(c, email)}
        ).status_code
        == 201
    )
    params = {"e": email}
    headers = {"X-CSRF-Token": c.cookies["csrf"]}

    def age(hours):
        with engine.begin() as conn:
            conn.execute(
                text(
                    """UPDATE users SET last_active_at=now()-:h*interval '1 hour' WHERE email=:e"""
                ),
                {**params, "h": hours},
            )
            conn.execute(
                text("""UPDATE sessions s SET created_at=now()-interval '45 days',
             last_seen_at=u.last_active_at, expires_at=u.last_active_at+interval '168 hours'
             FROM users u WHERE s.user_id=u.id AND u.email=:e"""),
                params,
            )

    try:
        age(167)
        assert c.get(base + "/me").status_code == 200
        assert c.get(base + "/invitations").status_code == 200
        with engine.connect() as conn:
            assert conn.scalar(
                text(
                    "select last_active_at<now()-interval '166 hours' from users where email=:e"
                ),
                params,
            )
        assert c.post(base + "/auth/activity").status_code == 403
        assert c.post(base + "/auth/activity", headers=headers).status_code == 204
        with engine.connect() as conn:
            assert conn.scalar(
                text("""select s.expires_at=s.last_seen_at+interval '168 hours'
            and s.last_seen_at=u.last_active_at and s.last_seen_at>now()-interval '1 minute'
            from sessions s join users u on u.id=s.user_id where email=:e"""),
                params,
            )
        age(168)
        assert c.get(base + "/me").status_code == 401
        assert c.post(base + "/auth/activity", headers=headers).status_code == 401
        otp = challenge(c, email, "login")
        assert c.get(base + "/me").status_code == 401
        assert c.post(base + "/auth/login/verify", json=otp).status_code == 200
        assert c.get(base + "/me").status_code == 200
        assert client().post(base + "/auth/login/verify", json=otp).status_code == 422
    finally:
        with engine.begin() as conn:
            conn.execute(text("delete from users where email=:e"), params)


def test_existing_account_requires_verification_for_first_password():
    c = client()
    email = f"{uuid4()}@example.test"
    params = {"e": email}
    try:
        assert (
            c.post(
                base + "/auth/register/verify", json={**names, **challenge(c, email)}
            ).status_code
            == 201
        )
        with engine.begin() as conn:
            conn.execute(
                text("update users set password_hash=null where email=:e"), params
            )
        new = client()
        otp = challenge(new, email, "login")
        assert new.get(base + "/me").status_code == 401
        assert new.post(base + "/auth/login/verify", json=otp).status_code == 200
        assert c.get(base + "/me").status_code == 401
        with engine.connect() as conn:
            assert conn.scalar(
                text("select password_hash from users where email=:e"), params
            ).startswith("$argon2id$")
    finally:
        with engine.begin() as conn:
            conn.execute(text("delete from users where email=:e"), params)


def test_only_password_rule_is_minimum_length():
    import pytest
    from pydantic import ValidationError

    from auth import Password

    for value in ("12345678", "абвгдежз", "a" * 129, "🍀" * 8):
        assert Password(password=value).password.get_secret_value() == value
    with pytest.raises(ValidationError):
        Password(password="1234567")


def test_avatar_required_at_signup_and_protected_profile_change():
    c = client()
    email = f"{uuid4()}@example.test"
    fields = {key: value for key, value in names.items() if key != "avatar_id"}
    register = base + "/auth/register"
    avatar = base + "/me/avatar"
    invalid = [{}, *({"avatar_id": v} for v in [0, 21, None, True, "1", 2.5])]
    assert c.patch(avatar, json={"avatar_id": 1}).status_code == 401
    for value in invalid:
        assert (
            c.post(
                register + "/start", json={**fields, "email": email, **value}
            ).status_code
            == 422
        )
    otp = challenge(c, email)
    for value in invalid:
        assert (
            c.post(register + "/verify", json={**fields, **otp, **value}).status_code
            == 422
        )
    try:
        assert c.post(register + "/verify", json={**names, **otp}).status_code == 201
        initial = c.get(base + "/me").json()
        assert initial["avatar_id"] == 20
        assert c.patch(avatar, json={"avatar_id": 1}).status_code == 403
        headers = {"X-CSRF-Token": c.cookies["csrf"]}
        for value in [*invalid, {"avatar_id": 1, "id": str(uuid4())}]:
            assert c.patch(avatar, json=value, headers=headers).status_code == 422
        assert c.get(base + "/me").json() == initial
        changed = c.patch(avatar, json={"avatar_id": 1}, headers=headers)
        assert changed.status_code == 200 and changed.json() == {
            **initial,
            "avatar_id": 1,
        }
        other = client()
        assert (
            other.post(
                base + "/auth/login/start",
                json={"identifier": email, "password": password},
            ).status_code
            == 200
        )
        assert other.get(base + "/me").json() == changed.json()
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM users WHERE email=:e"), {"e": email})


def register_account():
    email = f"{uuid4()}@example.test"
    c = client()
    assert (
        c.post(
            base + "/auth/register/verify", json={**names, **challenge(c, email)}
        ).status_code
        == 201
    )
    c.headers["X-CSRF-Token"] = c.cookies["csrf"]
    return c, c.get(base + "/me").json()


def test_reset_password_scope_and_session_revocation():
    c, profile = register_account()
    email = profile["email"]
    fields = {"email": email}
    visitor = client()
    try:
        assert c.patch(base + "/me/avatar", json={"avatar_id": 11}).status_code == 200
        reset = base + "/auth/reset"
        missing = visitor.post(
            reset + "/start", json={"email": f"{uuid4()}@example.test"}
        )
        assert missing.status_code == 202
        unknown = {
            "challenge_id": missing.json()["challenge_id"],
            "code": "000000",
            "password": password,
        }
        assert visitor.post(reset + "/verify", json=unknown).status_code == 422
        req = visitor.post(reset + "/start", json=fields)
        assert req.status_code == 202
        assert visitor.post(reset + "/start", json=fields).status_code == 429
        messages = httpx.get(
            "http://127.0.0.1:8025/api/v1/messages", trust_env=False
        ).json()["messages"]
        message = next(
            m
            for m in messages
            if m["To"][0]["Address"] == email and "смяна на паролата" in m["Subject"]
        )
        check_letter(message, 11)
        code = re.search(r"\b[0-9]{6}\b", message["Snippet"])[0]
        body = {
            "challenge_id": req.json()["challenge_id"],
            "code": code,
            "password": "reset!12",
        }
        assert visitor.post(base + "/auth/login/verify", json=body).status_code == 422
        assert (
            visitor.post(
                reset + "/verify", json={**body, "password": "short"}
            ).status_code
            == 422
        )
        assert visitor.post(reset + "/verify", json=body).status_code == 200
        assert visitor.get(base + "/me").json() == {**profile, "avatar_id": 11}
        assert c.get(base + "/me").status_code == 401
        assert client().post(reset + "/verify", json=body).status_code == 422
        login = base + "/auth/login/start"
        assert (
            client()
            .post(login, json={"identifier": email, "password": password})
            .status_code
            == 401
        )
        second = client()
        assert (
            second.post(
                login, json={"identifier": email, "password": body["password"]}
            ).status_code
            == 200
        )
        assert visitor.post(base + "/auth/logout-all").status_code == 403
        assert (
            visitor.post(
                base + "/auth/logout-all",
                headers={"X-CSRF-Token": visitor.cookies["csrf"]},
            ).status_code
            == 204
        )
        for session in [visitor, second]:
            assert session.get(base + "/me").status_code == 401
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM users WHERE email=:email"), fields)


def test_delete_account_ownership_and_author_privacy():
    c, profile = register_account()
    u = {"u": profile["id"], "email": profile["email"]}
    copy = client()
    copy.cookies.update(c.cookies)
    db_group = """INSERT INTO groups(name,default_voice_id,default_source_mode,default_target_count)
    VALUES ('Тест','lora','mixed',1) RETURNING id"""
    try:
        with engine.begin() as conn:
            u["g"] = conn.scalar(text(db_group))
            conn.execute(
                text(
                    "INSERT INTO memberships(group_id,user_id,role) VALUES (:g,:u,'owner')"
                ),
                u,
            )
            u["e"] = conn.scalar(
                text("""
                INSERT INTO events(group_id,created_by,title,target_count,source_mode,voice_id,model_revision)
                VALUES(:g,:u,'Тест',1,'mixed','lora','unprepared') RETURNING id
            """),
                u,
            )
            conn.execute(
                text("""INSERT INTO fortunes(event_id,group_id,author_id,display_text,spoken_text,normalized_key)
                VALUES(:e,:g,:u,'Успех','Успех','успех')"""),
                u,
            )

            conn.execute(
                text(
                    "INSERT INTO draws(event_id,user_id,fortune_id) SELECT :e,:u,id FROM fortunes WHERE event_id=:e"
                ),
                u,
            )
            assert conn.scalar(
                text("SELECT 1 FROM personal_fortunes WHERE recipient_id=:u"), u
            )

        def remove(session, pwd=password):
            return session.request("DELETE", base + "/me", json={"password": pwd})

        assert remove(copy).status_code == 403
        assert remove(c, "bad-password").status_code == 403
        assert remove(c).status_code == 409
        with engine.begin() as conn:
            conn.execute(text("UPDATE groups SET archived_at=now() WHERE id=:g"), u)
            u["other"] = conn.scalar(
                text("""insert into users(first_name,middle_name,last_name,email,username,avatar_id)
                values('А','Б','В','other-'||gen_random_uuid()||'@example.test','otr0912',2) returning id""")
            )
            conn.execute(
                text("insert into memberships(group_id,user_id) values(:g,:other)"), u
            )
        assert remove(c).status_code == 409
        with engine.begin() as conn:
            conn.execute(
                text(
                    "update memberships set status='removed' where group_id=:g and user_id=:other"
                ),
                u,
            )
            conn.execute(
                text(
                    "insert into event_writers(group_id,user_id,event_id) values(:g,:u,:e)"
                ),
                u,
            )
        assert remove(c).status_code == 204
        assert copy.get(base + "/me").status_code == 401
        with engine.begin() as conn:
            assert conn.scalar(
                text("""SELECT disabled_at IS NOT NULL AND password_hash IS NULL
              AND last_active_at IS NULL AND username='deleted-'||id::text
              AND first_name='Изтрит' AND email<>:email FROM users WHERE id=:u"""),
                u,
            )
            assert (
                conn.scalar(text("SELECT status FROM memberships WHERE user_id=:u"), u)
                == "removed"
            )
            assert conn.scalar(
                text("SELECT author_username IS NULL FROM fortunes WHERE event_id=:e"),
                u,
            )
            assert not conn.scalar(
                text("SELECT 1 FROM personal_fortunes WHERE recipient_id=:u"), u
            )
            assert not conn.scalar(
                text("SELECT 1 FROM event_writers WHERE user_id=:u"), u
            )
            assert not conn.scalar(text("SELECT 1 FROM sessions WHERE user_id=:u"), u)
            assert not conn.scalar(
                text("SELECT 1 FROM otp_challenges WHERE email=:email"), u
            )
    finally:
        with engine.begin() as conn:
            if "g" in u:
                conn.execute(text("DELETE FROM events WHERE group_id=:g"), u)
                conn.execute(text("DELETE FROM memberships WHERE group_id=:g"), u)
                conn.execute(text("DELETE FROM groups WHERE id=:g"), u)
            if "other" in u:
                conn.execute(text("delete from users where id=:other"), u)
            conn.execute(text("DELETE FROM users WHERE id=:u"), u)


def test_recovery_mail_error_remains_private_and_revokes_code(monkeypatch):
    import auth

    c, profile = register_account()

    def offline(*args):
        raise OSError("mail offline")

    monkeypatch.setattr(auth, "send_code", offline)
    try:
        response = client().post(
            base + "/auth/reset/start", json={"email": profile["email"]}
        )
        assert response.status_code == 202
        with engine.connect() as conn:
            assert conn.scalar(
                text("SELECT revoked_at IS NOT NULL FROM otp_challenges WHERE id=:id"),
                {"id": response.json()["challenge_id"]},
            )
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM users WHERE id=:id"), {"id": profile["id"]})


def test_mail_outage_does_not_break_password_login(monkeypatch):
    import auth

    c = client()
    email = f"{uuid4()}@example.test"
    data = challenge(c, email)
    assert c.post(base + "/auth/register/verify", json={**data, **names}).is_success
    c.cookies.clear()
    monkeypatch.setattr(auth, "configured", lambda: False)
    assert (
        c.post(
            base + "/auth/login/start", json={"identifier": email, "password": password}
        ).status_code
        == 200
    )
    c.cookies.clear()
    assert (
        c.post(
            base + "/auth/register/start", json={"email": email, **names}
        ).status_code
        == 503
    )
