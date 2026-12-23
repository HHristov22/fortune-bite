import re
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import text

from core import engine, local, origin
from main import app

names = dict(first_name="Христо", middle_name="Кирилов", last_name="Христов")
base = "/api/v1"


def client():
    assert local
    return TestClient(app, headers={"Origin": origin})


def challenge(c, email, action="register"):
    data = {"email": email}
    if action == "register":
        data.update(names)
    response = c.post(f"{base}/auth/{action}/start", json=data)
    assert response.status_code == 202, response.text
    messages = httpx.get(
        "http://127.0.0.1:8025/api/v1/messages", trust_env=False
    ).json()["messages"]
    message = next(m for m in messages if m["To"][0]["Address"] == email)
    code = re.search(r"\b[0-9]{6}\b", message["Snippet"])[0]
    assert code not in response.text
    return {"challenge_id": response.json()["challenge_id"], "code": code}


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
    assert re.fullmatch("hkh[0-9]{4}", handle)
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
    login = challenge(other, email, "login")
    assert (
        other.post(base + "/auth/login/verify", json=login).json()["username"] == handle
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
