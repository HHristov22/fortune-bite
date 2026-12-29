import re
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from hashlib import sha256
from unittest.mock import Mock
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from config.settings import local, origin
from data.database.runtime import engine
from data.mail.templates import ASSETS
from data.projections import ProjectionError
from domain.security import digest
from main import app

names = dict(
    gender="male",
    email="test@example.test",
    first_name="Христо",
    middle_name="Кирилов",
    last_name="Христов",
    avatar_id=20,
)
base = "/api/v1"
# Keep the real IP limiter shared within a run, independent of previous runs.
test_host = f"{uuid4().hex}.example.test"
password = "12345678"


def client():
    assert local
    return TestClient(app, headers={"Origin": origin}, client=(test_host, 50000))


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


def start_signup(c, email):
    response = c.post(base + "/auth/register/start", json={**names, "email": email})
    assert response.status_code == 202 and "set-cookie" not in response.headers
    assert response.json()["test_mail"] is True
    messages = httpx.get(
        "http://127.0.0.1:8025/api/v1/messages?limit=100", trust_env=False
    ).json()["messages"]
    message = next(
        m
        for m in messages
        if m["To"][0]["Address"] == email and "Код за регистрация" in m["Subject"]
    )
    return {
        "challenge_id": response.json()["challenge_id"],
        "code": re.search(r"\b[0-9]{6}\b", message["Snippet"])[0],
    }


def register_account(*, unverified=False):
    c = client()
    email = f"{uuid4()}@example.test"
    otp = start_signup(c, email)
    result = c.post(
        base + "/auth/register",
        json={**names, "email": email, "password": password, **otp},
    )
    assert result.status_code == 201
    c.headers["X-CSRF-Token"] = c.cookies["csrf"]
    profile = c.get(base + "/me").json()
    assert result.json() == {"username": profile["username"]}
    assert profile["email"] == email and profile["email_verified"]
    assert profile["gender"] == "male"
    if unverified:
        # Legacy fixture for profiles created before mandatory registration codes.
        profile["email_verified"] = False
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE users SET email_verified=false WHERE id=:id"), profile
            )
    return c, profile


def remove_fixture(profile):
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM users WHERE id=:id"), profile)


def login(c, identifier, pwd=password):
    return c.post(
        base + "/auth/login", json={"identifier": identifier, "password": pwd}
    )


def test_username_lookup_joins_existing_transaction_without_ending_it():
    from sqlalchemy.orm import Session

    from data.repositories.accounts import AccountRepository

    assert local
    with Session(engine) as db, db.begin() as caller:
        accounts = AccountRepository(db)
        assert accounts.username_for_email(f"{uuid4()}@example.test") is None
        assert db.get_transaction() is caller and caller.is_active


def test_session_fields_are_required_and_must_not_appear_in_avatar_results():
    from data.database.runtime import session_user
    from data.repositories.accounts import AccountRepository

    db = Mock()
    db.in_transaction.return_value = True
    rows = db.execute.return_value.mappings.return_value
    profile = dict(
        names,
        id=uuid4(),
        username="hrh1234",
        email=None,
        gender=None,
        email_verified=False,
        has_recovery_key=True,
    )
    # The legacy profile has explicit nullable columns but no session identifiers.
    rows.one_or_none.return_value = profile
    accounts = AccountRepository(db)
    assert accounts.avatar(profile["id"], 20) == profile
    rows.first.return_value = profile
    with pytest.raises(ProjectionError, match="SessionUser"):
        session_user("test", db)

    authenticated = dict(profile, session_id=uuid4(), csrf_digest=b"test-only-digest")
    rows.first.return_value = authenticated
    assert session_user("test", db) == authenticated
    rows.one_or_none.return_value = authenticated
    with pytest.raises(ProjectionError, match="ProfileView") as exc:
        accounts.avatar(profile["id"], 20)
    assert "test-only-digest" not in str(exc.value)
    rows.first.return_value = {**authenticated, "email_verified": "false"}
    with pytest.raises(ProjectionError, match="SessionUser"):
        session_user("test", db)


def test_session_lookup_releases_its_connection_and_preserves_a_callers_transaction():
    from sqlalchemy.orm import Session

    from data.database.runtime import session_user

    assert local
    with Session(engine) as db:
        token = uuid4().hex
        assert session_user(token, db) is None
        assert not db.in_transaction()
        with db.begin() as caller:
            assert session_user(token, db) is None
            assert db.get_transaction() is caller and caller.is_active


def test_registration_requires_code_but_login_stays_direct(monkeypatch):
    from unittest.mock import Mock

    import bootstrap
    from data import auth_mail

    mail = Mock(side_effect=AssertionError("Should not send mail"))
    monkeypatch.setattr(bootstrap, "configured", lambda: False)
    c = client()
    assert c.get(base + "/me").status_code == 401
    assert c.get(base + "/ready").status_code == 200
    url = base + "/auth/register"
    data = {
        **names,
        "password": password,
        "challenge_id": str(uuid4()),
        "code": "456789",
    }
    assert (
        c.post(url, headers={"Origin": "https://wrong.test"}, json=data).status_code
        == 403
    )
    for extra in [
        {"email": "broken"},
        {"gender": "invalid"},
        {"email_verified": True},
        {"code": "invalid"},
        {"username": "abc1234"},
        {"password": "short"},
    ]:
        assert c.post(url, json={**data, **extra}).status_code == 422
    for key in names:
        assert (
            c.post(url, json={k: v for k, v in data.items() if k != key}).status_code
            == 422
        )
    assert c.post(url, json={**names, "password": password}).status_code == 422
    assert c.post(url + "/start", json=names).status_code == 503
    monkeypatch.undo()
    for action in ("register/verify", "login/start", "login/verify"):
        assert c.post(base + "/auth/" + action, json={}).status_code == 404
    c, profile = register_account()
    monkeypatch.setattr(auth_mail, "deliver", mail)
    try:
        handle = profile["username"]
        assert re.fullmatch("hrh[0-9]{4}", handle)
        with engine.connect() as conn:
            row = conn.execute(
                text(
                    "SELECT email, recovery_key_digest, password_hash FROM users WHERE id=:id"
                ),
                profile,
            ).one()
            assert row.email == profile["email"] and row.recovery_key_digest is None
            assert row.password_hash.startswith("$argon2id$")
        old = client()
        old.cookies.update(c.cookies)
        logout = base + "/auth/logout"
        assert old.post(logout).status_code == 403
        assert c.post(logout).status_code == 204
        assert old.get(base + "/me").status_code == 401
        for identifier in (
            "@" + handle,
            handle.upper(),
            " " + handle + " ",
            profile["email"].upper(),
        ):
            response = login(client(), identifier)
            assert response.status_code == 200 and response.json() == {
                "username": handle
            }
            assert "Max-Age=604800" in response.headers["set-cookie"]
            assert "HttpOnly" in response.headers["set-cookie"]
        assert login(client(), handle, "wrong-test-password").status_code == 401
        for invalid in ("test@example.test", "abc\x001234", "@@" + handle):
            assert login(client(), invalid).status_code == 401
        mail.assert_not_called()
    finally:
        remove_fixture(profile)


def test_legacy_login_with_verified_email_or_handle(monkeypatch):
    from unittest.mock import Mock

    import bootstrap
    from data import auth_mail

    mail = Mock(side_effect=AssertionError("Login must not send email"))
    monkeypatch.setattr(auth_mail, "send_code", mail)
    _, profile = register_account()
    monkeypatch.setattr(bootstrap, "configured", lambda: False)
    email, handle = profile["email"], profile["username"]
    try:
        for identifier in (f"  {email.upper()}  ", "@" + handle, handle):
            visitor = client()
            signed_in = login(visitor, identifier)
            assert signed_in.status_code == 200
            assert signed_in.json() == {"username": handle}
            assert visitor.get(base + "/me").json() == profile
        denied = login(client(), email, "wrong-test-password")
        assert denied.status_code == 401
        for invalid in ("@" + email, "x\x00" + email, f"{uuid4()}@example.test"):
            result = login(client(), invalid)
            assert result.status_code == 401
            assert (
                result.json()["error"]["message"] == denied.json()["error"]["message"]
            )
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE users SET disabled_at=now() WHERE id=:id"), profile
            )
        for identifier in (email, handle):
            assert login(client(), identifier).status_code == 401
        mail.assert_not_called()
    finally:
        remove_fixture(profile)


def test_login_rate_limit_is_shared_between_email_and_username():
    _, profile = register_account()
    visitor = client()
    try:
        for identifier in (profile["email"].upper(), "@" + profile["username"]) * 5:
            assert login(visitor, identifier, "wrong-test-password").status_code == 401
        assert login(visitor, profile["username"]).status_code == 429
        assert login(visitor, profile["email"]).status_code == 429
    finally:
        remove_fixture(profile)


def test_email_reset_expired_and_locked():
    for expired in [True, False]:
        c, profile = register_account()
        try:
            email = profile["email"]
            visitor = client()
            reset = base + "/auth/reset"
            req = visitor.post(reset + "/start", json={"email": email})
            assert req.status_code == 202
            messages = httpx.get(
                "http://127.0.0.1:8025/api/v1/messages", trust_env=False
            ).json()["messages"]
            message = next(m for m in messages if m["To"][0]["Address"] == email)
            code = re.search(r"\b[0-9]{6}\b", message["Snippet"])[0]
            data = {
                "password": password,
                "challenge_id": req.json()["challenge_id"],
                "code": code,
            }
            if expired:
                with engine.begin() as conn:
                    conn.execute(
                        text(
                            "update otp_challenges set created_at=now()-interval '20 minutes',expires_at=now()-interval '1 minute' where reset_user_id=:id"
                        ),
                        profile,
                    )
            else:
                for _ in range(5):
                    assert (
                        visitor.post(
                            reset + "/verify",
                            json={**data, "code": f"{(int(code) + 1) % 1000000:06}"},
                        ).status_code
                        == 422
                    )
            assert visitor.post(reset + "/verify", json=data).status_code == 422
            assert c.get(base + "/me").status_code == 200
        finally:
            remove_fixture(profile)


def test_outage(monkeypatch):
    from sqlalchemy.exc import OperationalError

    def offline():
        raise OperationalError(None, None, Exception())

    monkeypatch.setattr(engine, "connect", offline)
    c = client()
    assert c.get(base + "/health").status_code == 200
    assert c.get(base + "/ready").status_code == 503


def test_concurrent_name_collision(monkeypatch):
    from domain.services import auth_registration
    from domain.username import reserve_username

    suffix = int(uuid4().hex[:6], 16) % 10000

    def deterministic(*args):
        return reserve_username(*args, draw=lambda size: suffix % size)

    monkeypatch.setattr(auth_registration, "reserve_username", deterministic)
    with ThreadPoolExecutor(2) as pool:
        accounts = list(pool.map(lambda _: register_account(), range(2)))
    try:
        assert accounts[0][1]["username"] != accounts[1][1]["username"]
        assert accounts[0][1]["id"] != accounts[1][1]["id"]
    finally:
        for _, profile in accounts:
            remove_fixture(profile)


def test_sliding_168_hours_per_device_then_direct_login():
    first, profile = register_account()
    second = client()
    first.headers.pop("X-CSRF-Token")
    headers = {"X-CSRF-Token": first.cookies["csrf"]}

    def timestamps(device):
        with engine.connect() as conn:
            return conn.execute(
                text("""SELECT last_seen_at,expires_at FROM sessions
                WHERE token_digest=:token AND user_id=:id"""),
                {"token": digest(device.cookies["session"]), "id": profile["id"]},
            ).one()

    def age(device, seconds_left):
        with engine.begin() as conn:
            conn.execute(
                text("""UPDATE sessions SET created_at=now()-interval '45 days',
                  last_seen_at=now()-interval '168 hours'+:remaining*interval '1 second',
                  expires_at=now()+:remaining*interval '1 second'
                WHERE token_digest=:token AND user_id=:id"""),
                {
                    "token": digest(device.cookies["session"]),
                    "id": profile["id"],
                    "remaining": seconds_left,
                },
            )

    def account_version():
        with engine.connect() as conn:
            return conn.scalar(text("SELECT xmin FROM users WHERE id=:id"), profile)

    try:
        version = account_version()
        assert login(second, profile["username"]).status_code == 200
        for device in first, second:
            seen, expires = timestamps(device)
            assert expires - seen == timedelta(hours=168)
            age(device, 60)

        before = timestamps(first)
        untouched = timestamps(second)
        assert first.get(base + "/me").status_code == 200
        assert first.get(base + "/invitations").status_code == 200
        assert first.post(base + "/auth/activity").status_code == 403
        assert timestamps(first) == before

        assert first.post(base + "/auth/activity", headers=headers).status_code == 204
        seen, expires = timestamps(first)
        assert seen > before.last_seen_at + timedelta(hours=167)
        assert expires - seen == timedelta(hours=168)
        assert timestamps(second) == untouched
        assert account_version() == version

        age(second, 0)
        # A future absolute expiry must not bypass the inactivity cutoff.
        with engine.begin() as conn:
            conn.execute(
                text("""UPDATE sessions SET expires_at=now()+interval '1 hour'
                WHERE token_digest=:token"""),
                {"token": digest(second.cookies["session"])},
            )
        assert second.get(base + "/me").status_code == 401
        assert (
            second.post(
                base + "/auth/activity",
                headers={"X-CSRF-Token": second.cookies["csrf"]},
            ).status_code
            == 401
        )
        assert first.get(base + "/me").status_code == 200
        assert login(second, profile["username"]).status_code == 200
        assert second.get(base + "/me").status_code == 200
    finally:
        remove_fixture(profile)


def test_null_password_is_not_a_valid_login():
    c, profile = register_account()
    try:
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE users SET password_hash=NULL WHERE id=:id"), profile
            )
        new = client()
        assert login(new, profile["email"]).status_code == 401
        assert login(new, profile["username"]).status_code == 401
        assert new.get(base + "/me").status_code == 401
    finally:
        remove_fixture(profile)


def test_only_password_rule_is_minimum_length():
    import pytest
    from pydantic import ValidationError

    from presentation.schemas.auth import Password

    for value in ("12345678", "абвгдежз", "a" * 129, "🍀" * 8):
        assert Password(password=value).password.get_secret_value() == value
    with pytest.raises(ValidationError):
        Password(password="1234567")


def test_avatar_required_at_signup_and_protected_profile_change():
    c = client()
    fields = {key: value for key, value in names.items() if key != "avatar_id"}
    register = base + "/auth/register"
    avatar = base + "/me/avatar"
    invalid = [{}, *({"avatar_id": v} for v in [0, 21, None, True, "1", 2.5])]
    assert c.patch(avatar, json={"avatar_id": 1}).status_code == 401
    for value in invalid:
        assert (
            c.post(register, json={**fields, "password": password, **value}).status_code
            == 422
        )
    c, initial = register_account()
    c.headers.pop("X-CSRF-Token")
    try:
        assert initial["avatar_id"] == 20
        assert {"session_id", "csrf_digest", "password_hash"}.isdisjoint(initial)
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
        assert login(other, initial["username"]).status_code == 200
        assert other.get(base + "/me").json() == changed.json()
    finally:
        remove_fixture(initial)


def test_recovery_key_rotation_race_and_session_revocation():
    c, profile = register_account(unverified=True)
    key_url = base + "/me/recovery-key"
    recover = base + "/auth/recover"
    try:
        another = client()
        assert login(another, profile["username"]).status_code == 200
        assert another.post(key_url, json={"password": password}).status_code == 403
        assert c.post(key_url, json={"password": "incorrect"}).status_code == 403
        first = c.post(key_url, json={"password": password}).json()["recovery_key"]
        current = c.post(key_url, json={"password": password})
        assert "no-store" in current.headers["cache-control"]
        key = current.json()["recovery_key"]
        assert first != key and len(key) == 43
        assert key not in c.get(base + "/me").text
        with engine.connect() as conn:
            assert (
                conn.scalar(
                    text("select recovery_key_digest from users where id=:id"), profile
                )
                == sha256(key.encode()).digest()
            )
        data = {
            "identifier": "@" + profile["username"],
            "password": "reset!12",
            "recovery_key": key,
        }
        for change in (
            {"recovery_key": first},
            {"identifier": "missing"},
            {"password": "short"},
        ):
            assert client().post(recover, json={**data, **change}).status_code == 422
        visitors = [client(), client()]
        with ThreadPoolExecutor(2) as pool:
            statuses = list(
                pool.map(lambda v: v.post(recover, json=data).status_code, visitors)
            )
        assert sorted(statuses) == [200, 422]
        assert visitors[statuses.index(200)].get(base + "/me").json() == profile
        assert (
            c.get(base + "/me").status_code
            == another.get(base + "/me").status_code
            == 401
        )
        assert client().post(recover, json=data).status_code == 422
        assert login(client(), profile["username"]).status_code == 401
        assert login(client(), profile["username"], data["password"]).status_code == 200
        with engine.connect() as conn:
            assert (
                conn.scalar(
                    text("select recovery_key_digest from users where id=:id"), profile
                )
                is None
            )
    finally:
        remove_fixture(profile)


def test_reset_password_scope_and_session_revocation():
    c, profile = register_account()
    assert (
        c.post(base + "/me/recovery-key", json={"password": password}).status_code
        == 409
    )
    assert login(client(), profile["email"]).status_code == 200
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
        assert login(client(), profile["username"]).status_code == 401
        second = client()
        assert login(second, profile["username"], body["password"]).status_code == 200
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
    c, profile = register_account(unverified=True)
    u = {"u": profile["id"], "email": profile["email"]}
    copy = client()
    copy.cookies.update(c.cookies)
    db_group = """INSERT INTO groups(name,default_voice_id)
    VALUES ('Тест','lora') RETURNING id"""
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
                INSERT INTO events(group_id,created_by,title,target_count,voice_id,model_revision)
                VALUES(:g,:u,'Тест',1,'lora','unprepared') RETURNING id
            """),
                u,
            )
            conn.execute(
                text("""INSERT INTO fortunes(event_id,group_id,author_id,display_text,spoken_text,normalized_key)
                VALUES(:e,:g,:u,'Успех','Успех',encode(sha256(convert_to('успех','UTF8')),'hex'))"""),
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
            u["other"] = conn.scalar(
                text("""insert into users(first_name,middle_name,last_name,email,username,avatar_id,gender)
                values('А','Б','В','other-'||gen_random_uuid()||'@example.test','otr0912',2,'female') returning id""")
            )
            conn.execute(
                text("insert into memberships(group_id,user_id) values(:g,:other)"), u
            )
            conn.execute(
                text("""INSERT INTO fortunes(event_id,group_id,author_id,display_text,spoken_text,normalized_key)
                VALUES(:e,:g,:u,'Радост','Радост',encode(sha256(convert_to('радост','UTF8')),'hex'))"""),
                u,
            )
            conn.execute(
                text("""INSERT INTO draws(event_id,user_id,fortune_id)
               SELECT :e,:other,id FROM fortunes WHERE event_id=:e AND display_text='Радост'"""),
                u,
            )
            conn.execute(text("UPDATE groups SET archived_at=now() WHERE id=:g"), u)
            conn.execute(
                text(
                    "insert into fortune_proposals(group_id,user_id,event_id,display_text,normalized_key) values(:g,:u,:e,'Мир',encode(sha256(convert_to('мир','UTF8')),'hex'))"
                ),
                u,
            )
        assert (
            c.post(base + "/me/recovery-key", json={"password": password}).status_code
            == 200
        )
        assert remove(c).status_code == 204
        assert copy.get(base + "/me").status_code == 401
        with engine.begin() as conn:
            assert conn.scalar(
                text("""SELECT disabled_at IS NOT NULL AND password_hash IS NULL
              AND username='deleted-'||id::text
              AND first_name='Изтрит' AND email IS NULL AND recovery_key_digest IS NULL FROM users WHERE id=:u"""),
                u,
            )
            assert (
                conn.scalar(text("SELECT status FROM memberships WHERE user_id=:u"), u)
                == "removed"
            )
            assert conn.scalar(
                text(
                    "SELECT gender IS NULL AND NOT email_verified FROM users WHERE id=:u"
                ),
                u,
            )
            assert not conn.scalar(
                text("SELECT 1 FROM personal_fortunes WHERE recipient_id=:u"), u
            )
            assert not conn.scalar(
                text("SELECT 1 FROM fortune_proposals WHERE user_id=:u"), u
            )
            assert not conn.scalar(text("SELECT 1 FROM sessions WHERE user_id=:u"), u)
            assert conn.scalar(
                text("""SELECT 1 FROM memberships WHERE group_id=:g AND user_id=:other
                      AND role='owner' AND status='active'"""),
                u,
            )
            assert (
                conn.scalar(
                    text(
                        "SELECT coalesce(f.display_text,p.archived_text) FROM personal_fortunes p LEFT JOIN fortunes f ON f.id=p.fortune_id AND f.event_id=p.event_id WHERE p.recipient_id=:other AND p.author_id IS NULL"
                    ),
                    u,
                )
                == "Радост"
            )
            assert not conn.scalar(
                text("SELECT 1 FROM otp_challenges WHERE reset_user_id=:u"), u
            )
    finally:
        with engine.begin() as conn:
            if "g" in u:
                conn.execute(text("DELETE FROM audit_log WHERE group_id=:g"), u)
                conn.execute(text("DELETE FROM events WHERE group_id=:g"), u)
                conn.execute(text("DELETE FROM memberships WHERE group_id=:g"), u)
                conn.execute(text("DELETE FROM groups WHERE id=:g"), u)
            if "other" in u:
                conn.execute(text("delete from users where id=:other"), u)
            conn.execute(text("DELETE FROM users WHERE id=:u"), u)


def test_recovery_mail_error_remains_private_and_revokes_code(monkeypatch):
    from data import auth_mail

    c, profile = register_account()

    def offline(*args):
        raise OSError("mail offline")

    monkeypatch.setattr(auth_mail, "send_code", offline)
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


def test_background_false_result_revokes_code_after_request_ends(monkeypatch):
    from unittest.mock import Mock

    from data import auth_mail

    _, profile = register_account()
    sender = Mock(return_value=False)
    monkeypatch.setattr(auth_mail, "deliver_code", sender)
    try:
        response = client().post(
            base + "/auth/reset/start", json={"email": profile["email"]}
        )
        assert response.status_code == 202
        sender.assert_called_once()
        mail = sender.call_args.args[0]
        assert response.json()["challenge_id"] == str(mail.challenge_id)
        with engine.connect() as conn:
            assert conn.scalar(
                text("SELECT revoked_at IS NOT NULL FROM otp_challenges WHERE id=:id"),
                {"id": mail.challenge_id},
            )
    finally:
        remove_fixture(profile)


def request_reset(visitor, email):
    response = visitor.post(base + "/auth/reset/start", json={"email": email.upper()})
    assert response.status_code == 202
    assert set(response.json()) == {"challenge_id", "expires_in", "retry_after"}
    messages = httpx.get(
        "http://127.0.0.1:8025/api/v1/messages", trust_env=False
    ).json()["messages"]
    message = next(
        m
        for m in messages
        if m["To"][0]["Address"] == email and "смяна на паролата" in m["Subject"]
    )
    letter = httpx.get(
        f"http://127.0.0.1:8025/api/v1/message/{message['ID']}", trust_env=False
    ).json()
    # Do not expose the unverified profile's identity to the mailbox.
    assert "Христо" not in letter["Text"] and "Христо" not in letter["HTML"]
    portrait = sha256((ASSETS / "avatar-20.png").read_bytes()).hexdigest()
    assert all(
        part["Checksums"]["SHA256"].lower() != portrait for part in letter["Inline"]
    )
    return {
        "challenge_id": response.json()["challenge_id"],
        "code": re.search(r"\b[0-9]{6}\b", letter["Text"])[0],
    }


def test_first_reset_proves_mailbox_and_rotates_credentials_once():
    owner, profile = register_account(unverified=True)
    second = client()
    visitor = client()
    url = base + "/auth/reset/verify"
    email = profile["email"]
    try:
        assert login(second, email).is_success
        key = owner.post(base + "/me/recovery-key", json={"password": password}).json()[
            "recovery_key"
        ]
        release = request_release(visitor, email)
        otp = request_reset(visitor, email)
        assert not owner.get(base + "/me").json()["email_verified"]
        assert owner.post(base + "/me/email/verify", json=otp).status_code == 422
        assert (
            visitor.post(
                base + "/auth/email-release/verify", json={**otp, "email": email}
            ).status_code
            == 422
        )
        data = {**otp, "password": "new-pass"}
        assert (
            visitor.post(url, json={**data, "email": "other@example.test"}).status_code
            == 422
        )
        visitors = [client(), client()]
        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = list(
                pool.map(lambda c: c.post(url, json=data).status_code, visitors)
            )
        assert sorted(statuses) == [200, 422]
        current = visitors[statuses.index(200)]
        assert current.get(base + "/me").json() == {
            **profile,
            "email_verified": True,
            "has_recovery_key": False,
        }
        for stale in (owner, second, visitors[statuses.index(422)]):
            assert stale.get(base + "/me").status_code == 401
        assert (
            visitor.post(base + "/auth/email-release/verify", json=release).status_code
            == 422
        )
        assert (
            visitor.post(
                base + "/auth/recover",
                json={
                    "identifier": profile["username"],
                    "recovery_key": key,
                    "password": password,
                },
            ).status_code
            == 422
        )
        assert login(client(), email).status_code == 401
        assert login(client(), profile["username"], data["password"]).is_success
    finally:
        remove_fixture(profile)


def test_releasing_unconfirmed_address_cancels_pending_password_reset():
    owner, profile = register_account(unverified=True)
    visitor = client()
    email = profile["email"]
    try:
        otp = request_reset(visitor, email)
        release = request_release(visitor, email)
        assert (
            visitor.post(base + "/auth/email-release/verify", json=release).status_code
            == 204
        )
        assert (
            visitor.post(
                base + "/auth/reset/verify", json={**otp, "password": "other-password"}
            ).status_code
            == 422
        )
        assert owner.get(base + "/me").json()["email"] is None
        assert login(client(), profile["username"]).is_success
    finally:
        remove_fixture(profile)


def test_old_mailbox_code_cannot_reset_after_address_changes():
    owner, profile = register_account(unverified=True)
    visitor = client()
    try:
        otp = request_reset(visitor, profile["email"])
        replacement = f"{uuid4()}@example.test"
        assert owner.patch(
            base + "/me/profile",
            json={"email": replacement, "gender": "male", "password": password},
        ).is_success
        assert (
            visitor.post(
                base + "/auth/reset/verify", json={**otp, "password": "other-password"}
            ).status_code
            == 422
        )
        assert login(client(), replacement).is_success
        assert owner.get(base + "/me").json() == {**profile, "email": replacement}
    finally:
        remove_fixture(profile)


def test_email_is_unique_and_confirmation_is_purpose_bound():
    c, profile = register_account(unverified=True)
    other, second = register_account(unverified=True)
    email = profile["email"]
    try:
        again = client().post(
            base + "/auth/register/start",
            json={**names, "email": email.upper()},
        )
        assert again.status_code == 409
        assert (
            c.post(base + "/me/recovery-key", json={"password": password}).status_code
            == 200
        )
        issue = c.post(base + "/me/email/start", json={"password": password})
        assert issue.status_code == 202
        messages = httpx.get(
            "http://127.0.0.1:8025/api/v1/messages", trust_env=False
        ).json()["messages"]
        message = next(m for m in messages if m["To"][0]["Address"] == email)
        assert "Потвърди имейла" in message["Subject"]
        check_letter(message, 20)
        code = re.search(r"\b[0-9]{6}\b", message["Snippet"])[0]
        body = {"code": code, "challenge_id": issue.json()["challenge_id"]}
        assert (
            client()
            .post(base + "/auth/reset/verify", json={**body, "password": "different"})
            .status_code
            == 422
        )
        assert other.post(base + "/me/email/verify", json=body).status_code == 422
        verify = c.post(base + "/me/email/verify", json=body)
        assert verify.status_code == 200 and verify.json()["email_verified"]
        assert c.post(base + "/me/email/verify", json=body).status_code == 422
        with engine.connect() as conn:
            assert conn.scalar(
                text("SELECT recovery_key_digest IS NULL FROM users WHERE id=:id"),
                profile,
            )
        assert (
            c.patch(
                base + "/me/profile",
                json={"email": second["email"], "gender": "male", "password": password},
            ).status_code
            == 409
        )
    finally:
        remove_fixture(profile)
        remove_fixture(second)


def test_update_gender_and_correct_email_requires_password():
    c, profile = register_account(unverified=True)
    try:
        url = base + "/me/profile"
        change = {
            "email": f"{uuid4()}@example.test",
            "gender": "female",
            "password": password,
        }
        assert (
            c.patch(url, json={**change, "password": "wrong-1234"}).status_code == 403
        )
        assert c.patch(url, json={**change, "email_verified": True}).status_code == 422
        assert (
            c.post(base + "/me/email/start", json={"password": password}).status_code
            == 202
        )
        result = c.patch(url, json=change)
        assert (
            result.status_code == 200
            and result.json()["gender"] == "female"
            and not result.json()["email_verified"]
        )
        assert login(client(), change["email"]).status_code == 200
        assert login(client(), profile["email"]).status_code == 401
        with engine.connect() as conn:
            assert conn.execute(
                text("SELECT email,gender FROM users WHERE id=:id"), profile
            ).one() == (change["email"], change["gender"])
            assert conn.scalar(
                text(
                    "SELECT revoked_at IS NOT NULL FROM otp_challenges WHERE reset_user_id=:id"
                ),
                profile,
            )
    finally:
        remove_fixture(profile)


def test_legacy_account_needs_missing_fields_before_table_actions(monkeypatch):
    from presentation import dependencies

    c, profile = register_account()
    try:
        lookup = dependencies.session_user
        for field in ("gender", "email"):
            with monkeypatch.context() as patch:
                patch.setattr(
                    dependencies,
                    "session_user",
                    lambda request, db, field=field: {
                        **lookup(request, db),
                        field: None,
                    },
                )
                assert c.get(base + "/me").status_code == 200
                response = c.post(base + "/groups/join", json={"code": "ABCDEFGHJK"})
                assert response.status_code == 403
                assert "profile_incomplete" in response.text
    finally:
        remove_fixture(profile)


def request_release(visitor, email):
    result = visitor.post(base + "/auth/email-release/start", json={"email": email})
    assert result.status_code == 202
    assert "HttpOnly" in result.headers["set-cookie"]
    assert "samesite=strict" in result.headers["set-cookie"].lower()
    messages = httpx.get(
        "http://127.0.0.1:8025/api/v1/messages", trust_env=False
    ).json()["messages"]
    message = next(
        m
        for m in messages
        if m["To"][0]["Address"] == email and "Освобождаване" in m["Subject"]
    )
    letter = httpx.get(
        f"http://127.0.0.1:8025/api/v1/message/{message['ID']}", trust_env=False
    ).json()
    assert "Христо" not in letter["Text"] and "Христо" not in letter["HTML"]
    code = re.search(r"\b[0-9]{6}\b", letter["Text"])[0]
    return {"email": email, "challenge_id": result.json()["challenge_id"], "code": code}


def test_mailbox_release_is_separate_from_login_reset_and_confirmation():
    original, profile = register_account(unverified=True)
    visitor = client()
    email = profile["email"]
    url = base + "/auth/email-release"
    new = None
    try:
        assert not profile["has_recovery_key"]
        assert original.post(
            base + "/me/recovery-key", json={"password": password}
        ).is_success
        assert original.get(base + "/me").json()["has_recovery_key"]
        body = request_release(visitor, email)
        assert visitor.post(url + "/start", json={"email": email}).status_code == 429
        assert client().post(url + "/verify", json=body).status_code == 422
        assert (
            visitor.post(
                url + "/verify", json={**body, "email": "other@example.test"}
            ).status_code
            == 422
        )
        otp = {k: v for k, v in body.items() if k != "email"}
        assert original.post(base + "/me/email/verify", json=otp).status_code == 422
        assert (
            visitor.post(
                base + "/auth/reset/verify", json={**otp, "password": "other1234"}
            ).status_code
            == 422
        )
        assert visitor.post(url + "/verify", json=body).status_code == 204
        assert visitor.post(url + "/verify", json=body).status_code == 422
        assert visitor.get(base + "/me").status_code == 401
        before = original.get(base + "/me").json()
        assert before == {**profile, "email": None, "has_recovery_key": True}
        assert login(client(), profile["username"]).status_code == 200
        assert login(client(), email).status_code == 401
        with engine.begin() as conn:
            conn.execute(
                text("DELETE FROM rate_limits WHERE key=:key"),
                {"key": digest("register:" + email)},
            )
        otp = start_signup(visitor, email)
        assert (
            visitor.post(
                base + "/auth/register",
                json={**names, "email": email, "password": "new-account", **otp},
            ).status_code
            == 201
        )
        new = visitor.get(base + "/me").json()
        assert new["id"] != profile["id"] and new["email_verified"]
        assert login(client(), email, "new-account").status_code == 200
        assert login(client(), email).status_code == 401
        assert original.patch(
            base + "/me/profile",
            json={
                "gender": "male",
                "email": f"{uuid4()}@example.test",
                "password": password,
            },
        ).is_success
    finally:
        if new:
            remove_fixture(new)
        remove_fixture(profile)


def test_confirming_mailbox_cancels_pending_release():
    owner, profile = register_account(unverified=True)
    visitor = client()
    email = profile["email"]
    try:
        issue = owner.post(base + "/me/email/start", json={"password": password})
        assert issue.status_code == 202
        body = request_release(visitor, email)
        messages = httpx.get(
            "http://127.0.0.1:8025/api/v1/messages", trust_env=False
        ).json()["messages"]
        message = next(
            m
            for m in messages
            if m["To"][0]["Address"] == email and "Потвърди" in m["Subject"]
        )
        code = re.search(r"\b[0-9]{6}\b", message["Snippet"])[0]
        assert owner.post(
            base + "/me/email/verify",
            json={"code": code, "challenge_id": issue.json()["challenge_id"]},
        ).is_success
        assert (
            visitor.post(base + "/auth/email-release/verify", json=body).status_code
            == 422
        )
        assert owner.get(base + "/me").json() == {**profile, "email_verified": True}
    finally:
        remove_fixture(profile)


def test_mailbox_release_rejects_repeated_wrong_codes():
    owner, profile = register_account(unverified=True)
    visitor = client()
    try:
        body = request_release(visitor, profile["email"])
        url = base + "/auth/email-release/verify"
        wrong = f"{(int(body['code']) + 1) % 1000000:06d}"
        for _ in range(5):
            assert visitor.post(url, json={**body, "code": wrong}).status_code == 422
        assert visitor.post(url, json=body).status_code == 422
        assert owner.get(base + "/me").json() == profile
    finally:
        remove_fixture(profile)


def test_replacing_address_revokes_release_even_if_restored():
    owner, profile = register_account(unverified=True)
    visitor = client()
    try:
        body = request_release(visitor, profile["email"])
        for address in [f"{uuid4()}@example.test", profile["email"]]:
            assert owner.patch(
                base + "/me/profile",
                json={"email": address, "gender": "male", "password": password},
            ).is_success
        assert (
            visitor.post(base + "/auth/email-release/verify", json=body).status_code
            == 422
        )
        assert owner.get(base + "/me").json() == profile
    finally:
        remove_fixture(profile)


def test_verified_and_unknown_addresses_get_neutral_release_response(monkeypatch):
    from unittest.mock import Mock

    from data import auth_mail

    send = Mock()
    owner, profile = register_account()
    monkeypatch.setattr(auth_mail, "deliver", send)
    try:
        for address in [profile["email"], f"{uuid4()}@example.test"]:
            response = client().post(
                base + "/auth/email-release/start", json={"email": address}
            )
            assert response.status_code == 202
            assert set(response.json()) == {"challenge_id", "expires_in", "retry_after"}
            with engine.connect() as conn:
                assert not conn.scalar(
                    text("SELECT 1 FROM otp_challenges WHERE id=:challenge_id"),
                    response.json(),
                )
        send.assert_not_called()
        assert owner.get(base + "/me").json() == profile
    finally:
        remove_fixture(profile)


def test_signup_mailbox_required_before_account_or_session():
    c = client()
    email = f"{uuid4()}@example.test"
    url = base + "/auth/register"
    body = {**names, "email": email, "password": password}
    otp = start_signup(c, email)
    assert c.get(base + "/me").status_code == 401
    assert login(client(), email).status_code == 401
    assert c.post(url, json=body).status_code == 422
    assert c.post(url + "/start", json={**names, "email": email}).status_code == 429
    assert (
        c.post(url, json={**body, **otp, "email": "other@example.test"}).status_code
        == 422
    )
    assert (
        c.post(
            base + "/auth/reset/verify", json={**otp, "password": password}
        ).status_code
        == 422
    )
    with engine.connect() as conn:
        assert not conn.scalar(text("select 1 from users where email=:email"), body)
    with ThreadPoolExecutor(2) as pool:
        results = list(
            pool.map(lambda _: client().post(url, json={**body, **otp}), range(2))
        )
    assert sorted(r.status_code for r in results) == [201, 422]
    assert sum("set-cookie" in r.headers for r in results) == 1
    assert c.post(url, json={**body, **otp}).status_code == 422
    with engine.begin() as conn:
        assert conn.scalar(
            text("select email_verified from users where email=:email"), body
        )
        conn.execute(text("delete from users where email=:email"), body)


def test_signup_expiration_resend_and_attempt_limit():
    c = client()
    url = base + "/auth/register"
    email = f"{uuid4()}@example.test"
    body = {**names, "email": email, "password": password}
    first = start_signup(c, email)
    with engine.begin() as conn:
        conn.execute(
            text("delete from rate_limits where key=:key"),
            {"key": digest("register:" + email)},
        )
    latest = start_signup(c, email)
    assert c.post(url, json={**body, **first}).status_code == 422
    wrong = "000000" if latest["code"] != "000000" else "111111"
    for _ in range(5):
        assert c.post(url, json={**body, **latest, "code": wrong}).status_code == 422
    assert c.post(url, json={**body, **latest}).status_code == 422
    email = f"{uuid4()}@example.test"
    expired = start_signup(c, email)
    with engine.begin() as conn:
        conn.execute(
            text("""UPDATE otp_challenges SET created_at=now()-interval '11 minutes',
            expires_at=now()-interval '1 second' WHERE id=:challenge_id"""),
            expired,
        )
    assert c.post(url, json={**body, "email": email, **expired}).status_code == 422
    assert c.get(base + "/me").status_code == 401


def test_signup_failed_delivery_leaves_no_account_or_usable_code(monkeypatch):
    from unittest.mock import Mock

    from data import auth_mail
    from data.auth_credentials import signup_binding

    email = f"{uuid4()}@example.test"
    monkeypatch.setattr(
        auth_mail, "deliver", Mock(side_effect=OSError("private smtp error"))
    )
    c = client()
    response = c.post(base + "/auth/register/start", json={**names, "email": email})
    assert response.status_code == 503 and "private smtp error" not in response.text
    assert "set-cookie" not in response.headers
    with engine.connect() as conn:
        assert not conn.scalar(
            text("select 1 from users where email=:email"), {"email": email}
        )
        assert conn.scalar(
            text(
                "select revoked_at is not null from otp_challenges where signup_binding=:b"
            ),
            {"b": signup_binding(email)},
        )
