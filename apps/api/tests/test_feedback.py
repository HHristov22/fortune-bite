import re
import smtplib
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import Mock, patch
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from test_auth import client, register_account, remove_fixture

from data.database import runtime as core
from data.database.runtime import engine, local
from data.jobs import feedback
from data.mail import delivery as mail_delivery

path = "/api/v1/feedback"
owner = "feedback@example.test"


@pytest.fixture
def account(monkeypatch):
    assert local
    monkeypatch.setenv("FEEDBACK_TO_EMAIL", owner)
    c, me = register_account()
    try:
        yield c, me
    finally:
        remove_fixture(me)


def data(**changes):
    return {"kind": "opinion", "request_id": str(uuid4()), **changes}


def jobs(ref):
    with engine.connect() as conn:
        return (
            conn.execute(
                text(
                    "select * from feedback_outbox where reference=:r order by audience"
                ),
                {"r": ref},
            )
            .mappings()
            .all()
        )


def ready(ref):
    with engine.begin() as conn:
        conn.execute(
            text(
                "update feedback_outbox set due_at=now() where reference=:r and due_at is not null"
            ),
            {"r": ref},
        )


@pytest.mark.parametrize(
    ("payload", "subject", "word"),
    [
        ({"rating": 1}, "Ново мнение · 1/5", "Загоря баницата!"),
        ({"message": "Похвала"}, "Ново мнение", "Похвала"),
        (
            {"rating": 5, "message": "  Страхотно\n<script>  "},
            "Ново мнение · 5/5",
            "Искам още едно парче!",
        ),
        ({"kind": "idea", "message": "я" * 800}, "Нова идея", "я" * 800),
        (
            {"kind": "problem", "message": "Грешка", "area": "draw"},
            "Сигнал за проблем",
            "Теглене на късмет",
        ),
        (
            {"kind": "problem", "message": "Втори проблем", "area": "other"},
            "Сигнал за проблем",
            "Втори проблем",
        ),
    ],
)
def test_pair(account, payload, subject, word):
    c, me = account
    request = data(**payload)
    with patch("data.mail.delivery.deliver") as deliver:
        res = c.post(path, json=request)
        assert res.status_code == 202, res.text
        ref = res.json()["reference"]
        assert re.fullmatch("FB-[A-F0-9]{12}", ref)
        assert c.post(path, json=request).json() == res.json()
        assert c.post(path, json=request | {"message": "друго"}).status_code == 409
        first, second = deliver.call_args_list
    assert first.kwargs["delivery_key"] != second.kwargs["delivery_key"]
    assert first.args[0] == owner and second.args[0] == me["email"]
    notice, thanks = first.args[1], second.args[1]
    assert notice.subject == f"[FortuneBite] {subject} · {ref}"
    assert word in notice.text and word in notice.html
    assert thanks.subject == "Благодарим ти, че си част от FortuneBite! 💛"
    opening = {
        "opinion": "Получихме отзива ти за баницата!",
        "idea": "Получихме идеята ти за подобрение!",
        "problem": "Получихме сигнала ти за проблем!",
    }[request["kind"]]
    for body in (thanks.html, thanks.text):
        assert "Благодарим ти за мнението! 🥧" in body
        assert body.count("Получихме") == 1
        assert (
            body.index("Здравей!")
            < body.index(opening)
            < body.index("Благодарим ти от сърце")
        )
        assert (
            "Пожелаваме ти много усмивки, споделени моменти и сбъднати късмети!" in body
        )
    assert "<strong>впечатленията си с нас</strong>!" in thanks.html
    assert (
        "<strong>А баницата може да свърши, но късметът ти никога!</strong> 🥧"
        in thanks.html
    )
    assert "С усмивка,<br><strong>Екипът на FortuneBite</strong>" in thanks.html
    assert "С усмивка,\nЕкипът на FortuneBite" in thanks.text
    assert "#ac152b" not in thanks.html
    if payload.get("kind") == "problem":
        category = {"draw": "Теглене на късмет", "other": "Друго"}[payload["area"]]
        assert f"Категория · {category}" in notice.text
        assert f"<strong>Категория</strong> · {category}" in notice.html
        assert "Сигнал за проблем" in notice.html
        assert notice.html.count("color:#ac152b") == 2
        assert "color:#ac152b;font-weight:bold" in notice.html
    else:
        assert "Категория" not in notice.text + notice.html
        assert "#ac152b" not in notice.html
    assert "Категория" not in thanks.text + thanks.html
    if "<script>" in payload.get("message", ""):
        assert "&lt;script&gt;" in notice.html and "Страхотно\n<script>" in notice.text
    for letter in (notice, thanks):
        assert not letter.images and ref in letter.html and ref in letter.text
        assert "<script>" not in letter.html + letter.subject
        for field in (letter.html, letter.subject, letter.text):
            assert all(
                s not in field
                for s in [
                    owner,
                    me["email"],
                    me["username"],
                    me["first_name"],
                ]
            )
    assert word not in thanks.html + thanks.text
    if "message" in payload:
        assert (
            payload["message"].strip() not in thanks.html + thanks.text + thanks.subject
        )
    assert all(
        r["state"] == "sent" and r["recipient"] is None and r["payload"] is None
        for r in jobs(ref)
    )


def test_invalid(account, monkeypatch):
    c, _ = account
    valid = data(rating=3)
    assert client().post(path, json=valid).status_code == 401
    assert (
        c.post(path, json=valid, headers={"X-CSRF-Token": "wrong"}).status_code == 403
    )
    too_large = c.post(path, json=data(message="x" * 17000))
    assert too_large.status_code == 413
    assert too_large.headers["X-Request-ID"] == too_large.json()["error"]["request_id"]
    assert too_large.headers["Cache-Control"] == "private, no-store"
    for payload in [
        {},
        {"message": "  "},
        {"kind": "problem", "message": " ", "area": "voice"},
        {"kind": "problem", "message": "abc"},
        {"kind": "problem", "message": "abc", "area": None},
        {"kind": "problem", "message": "abc", "area": ""},
        {"kind": "problem", "message": "abc", "area": " "},
        {"kind": "idea"},
        {"message": "я" * 801},
        {"rating": 0},
        {"rating": 6},
        {"rating": True},
        {"rating": "2"},
        {"rating": 2.5},
        {"kind": "idea", "message": "abc", "rating": 1},
        {"kind": "problem", "message": "abc", "area": "admin"},
        {"message": "abc", "area": "other"},
        {"kind": "other", "message": "abc"},
        *[
            {field: "spoof", "rating": 4}
            for field in [
                "to",
                "email",
                "user_id",
                "html",
                "subject",
                "recipient",
                "from",
                "owner",
            ]
        ],
    ]:
        assert c.post(path, json=data(**payload)).status_code == 422
    other, profile = register_account(unverified=True)
    try:
        assert other.post(path, json=valid).status_code == 403
    finally:
        remove_fixture(profile)

    with patch("data.mail.delivery.deliver") as deliver:
        for bad in ["", "bad", feedback.env["SMTP_FROM"]]:
            monkeypatch.setenv("FEEDBACK_TO_EMAIL", bad)
            assert c.post(path, json=valid).status_code == 503
        monkeypatch.setenv("FEEDBACK_TO_EMAIL", owner)
        monkeypatch.delenv("SMTP_HOST")
        assert c.post(path, json=valid).status_code == 503
        deliver.assert_not_called()


@pytest.mark.parametrize("target", ["owner", "sender"])
def test_retry_one(account, target):
    c, _ = account
    accepted = []
    failed = []

    def transient(email, letter, *, delivery_key, local):
        if delivery_key.endswith(target) and not failed:
            failed.append(delivery_key)
            raise smtplib.SMTPDataError(451, b"later")
        accepted.append(delivery_key)

    with patch("data.mail.delivery.deliver", side_effect=transient):
        ref = c.post(path, json=data(message="текст")).json()["reference"]
        assert sorted(j["state"] for j in jobs(ref)) == ["pending", "sent"]
        ready(ref)
        feedback.drain()
        feedback.drain()
        assert sorted(accepted) == [ref + "-owner", ref + "-sender"]
        assert failed[0] == accepted[-1]
        assert all(j["recipient"] is None and j["payload"] is None for j in jobs(ref))


def test_crash_and_concurrent_retry(account):
    c, _ = account
    body = data(rating=4)
    with patch("data.jobs.feedback.drain"), ThreadPoolExecutor(2) as pool:
        a, b = pool.map(lambda _: c.post(path, json=body), range(2))
    assert a.status_code == b.status_code == 202 and a.json() == b.json()
    ref = a.json()["reference"]
    assert len(jobs(ref)) == 2
    with patch("data.mail.delivery.deliver") as deliver, ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda _: feedback.drain(), range(2)))
        assert deliver.call_count == 2
        assert c.post(path, json=body).json() == a.json()
        assert deliver.call_count == 2
        for _ in range(4):
            assert c.post(path, json=data(rating=5)).status_code == 202
        assert c.post(path, json=data(rating=5)).status_code == 429
        assert c.post(path, json=body).json() == a.json()


def test_new_submissions_need_only_one_connection_each(account):
    c, _ = account
    small_pool = create_engine(
        engine.url, pool_size=2, max_overflow=0, pool_timeout=0.5
    )
    locked = Barrier(2, timeout=5)

    def owner_after_lock():
        # Both requests hold their advisory locks and all available connections.
        locked.wait()
        return owner

    try:
        with (
            patch.object(core, "engine", small_pool),
            patch.object(feedback, "engine", small_pool),
            patch.object(feedback, "owner_address", side_effect=owner_after_lock),
            patch("data.mail.delivery.deliver") as deliver,
            ThreadPoolExecutor(2) as pool,
        ):
            replies = list(
                pool.map(lambda n: c.post(path, json=data(rating=n)), [3, 5])
            )
            assert [r.status_code for r in replies] == [202, 202]
            assert len({r.json()["reference"] for r in replies}) == 2
            assert deliver.call_count == 4
    finally:
        small_pool.dispose()


def test_outbox_write_conflict_rolls_back_quota(account):
    c, me = account
    with (
        patch("domain.services.feedback.secrets") as secrets,
        patch("data.mail.delivery.deliver") as deliver,
    ):
        # A duplicate receipt number violates UNIQUE(reference, audience).
        secrets.token_hex.return_value = uuid4().hex[:12]
        assert c.post(path, json=data(rating=3)).status_code == 202
        assert c.post(path, json=data(rating=4)).status_code == 409
        assert deliver.call_count == 2
    with engine.connect() as conn:
        assert (
            conn.scalar(
                text("SELECT hits FROM rate_limits WHERE key=:key"),
                {"key": core.digest(f"feedback:{me['id']}")},
            )
            == 1
        )


def test_interrupted_smtp_delivery_is_unknown_even_at_retry_limits(account):
    c, _ = account
    with patch("data.jobs.feedback.drain"):
        ref = c.post(path, json=data(rating=5)).json()["reference"]
    with engine.begin() as conn:
        conn.execute(
            text("""
                UPDATE feedback_outbox SET state='sending',due_at=now(),
                  attempts=CASE WHEN audience='owner' THEN 5 ELSE 1 END,
                  created_at=CASE WHEN audience='sender' THEN now()-interval '21 hours' ELSE created_at END
                WHERE reference=:ref
            """),
            {"ref": ref},
        )
    with patch("data.mail.delivery.deliver") as deliver:
        feedback.drain()
        deliver.assert_not_called()
    pair = jobs(ref)
    assert [j["state"] for j in pair] == ["unknown", "unknown"]
    assert all(j["due_at"] is j["recipient"] is j["payload"] is None for j in pair)


@pytest.mark.parametrize("unavailable", ["different_provider", "missing_settings"])
def test_unavailable_transport_preserves_every_attempt_and_both_deliveries(
    account, monkeypatch, unavailable
):
    c, _ = account
    with patch("data.jobs.feedback.drain"):
        ref = c.post(path, json=data(rating=5)).json()["reference"]
    original = jobs(ref)
    key = original[0]["submission"]
    with patch("data.mail.delivery.deliver") as transport:
        with monkeypatch.context() as settings:
            if unavailable == "different_provider":
                settings.setenv("MAIL_BACKEND", "resend")
                settings.setattr(feedback, "configured", lambda: True)
            else:
                settings.delenv("SMTP_HOST")
            for _ in range(6):
                feedback.drain(key)
            assert jobs(ref) == original
            transport.assert_not_called()
        feedback.drain(key)
        assert transport.call_count == 2
        assert all(j["state"] == "sent" and j["attempts"] == 1 for j in jobs(ref))


def test_unavailable_provider_does_not_block_another_or_extend_retention(account):
    c, _ = account
    with patch("data.jobs.feedback.drain"):
        ref = c.post(path, json=data(rating=5)).json()["reference"]
    with engine.begin() as conn:
        conn.execute(
            text("""UPDATE feedback_outbox SET backend='gmail',due_at=now()-interval '1 minute'
               WHERE reference=:ref AND audience='owner'"""),
            {"ref": ref},
        )
    with patch("data.mail.delivery.deliver") as transport:
        feedback.drain()
        owner_job, sender_job = jobs(ref)
        assert owner_job["state"] == "pending" and owner_job["attempts"] == 0
        assert sender_job["state"] == "sent" and sender_job["attempts"] == 1
        with engine.begin() as conn:
            conn.execute(
                text("""UPDATE feedback_outbox SET created_at=now()-interval '21 hours'
                    WHERE reference=:ref AND audience='owner'"""),
                {"ref": ref},
            )
        feedback.drain()
        transport.assert_called_once()
    expired = jobs(ref)[0]
    assert expired["state"] == "failed" and expired["attempts"] == 0
    assert expired["due_at"] is expired["payload"] is expired["recipient"] is None


def test_original_transport_controls_replay_during_backend_switch(account, monkeypatch):
    c, _ = account
    with patch("data.jobs.feedback.drain"):
        ref = c.post(path, json=data(rating=4)).json()["reference"]
    with engine.begin() as conn:
        conn.execute(
            text("""UPDATE feedback_outbox SET state='sending',attempts=1,due_at=now(),
                  backend=CASE WHEN audience='owner' THEN 'gmail' ELSE 'resend' END
                WHERE reference=:ref"""),
            {"ref": ref},
        )
    with patch("data.mail.delivery.deliver") as transport:
        feedback.drain()
        transport.assert_not_called()
        smtp, resend = jobs(ref)
        assert smtp["state"] == "unknown" and smtp["attempts"] == 1
        assert smtp["recipient"] is smtp["payload"] is None
        assert resend["state"] == "sending" and resend["attempts"] == 1
        monkeypatch.setenv("MAIL_BACKEND", "resend")
        monkeypatch.setattr(feedback, "configured", lambda: True)
        feedback.drain()
        transport.assert_called_once()
        assert transport.call_args.kwargs["delivery_key"] == ref + "-sender"
        assert jobs(ref)[1]["state"] == "sent" and jobs(ref)[1]["attempts"] == 2


def test_timeout_and_permanent_refusal(account, caplog):
    c, me = account
    smtp = Mock()
    smtp.send_message.side_effect = TimeoutError()

    def unknown(*args, **kwargs):
        if kwargs["delivery_key"].endswith("owner"):
            mail_delivery.send_smtp(smtp, Mock(), kwargs["delivery_key"])
        raise smtplib.SMTPRecipientsRefused({me["email"]: (550, b"no")})

    with patch("data.mail.delivery.deliver", side_effect=unknown) as send:
        ref = c.post(path, json=data(message="тайно съобщение")).json()["reference"]
        feedback.drain()
        assert send.call_count == 2
        assert [j["state"] for j in jobs(ref)] == ["unknown", "failed"]
        assert all(j["recipient"] is None and j["payload"] is None for j in jobs(ref))
    assert all(
        s not in caplog.text for s in [me["email"], ref, owner, "тайно съобщение"]
    )


def test_confirmation_rejects_private_fields_and_accepts_older_empty_payload(caplog):
    assert local
    key, ref = uuid4().bytes, "FB-" + uuid4().hex[:12].upper()
    with engine.begin() as conn:
        conn.execute(
            text("""INSERT INTO feedback_outbox(
                    submission,fingerprint,reference,audience,recipient,backend,payload)
                VALUES(:key,:fingerprint,:ref,'sender','sender@example.test','mailpit',
                    jsonb_build_object('kind','opinion','message','private-text'))"""),
            {"key": key, "fingerprint": uuid4().bytes, "ref": ref},
        )
    try:
        with patch("data.mail.delivery.deliver") as deliver:
            feedback.drain(key)
            assert "invalid_projection" in caplog.text
            assert "private-text" not in caplog.text
            deliver.assert_not_called()
        [pending] = jobs(ref)
        assert pending["state"] == "pending" and pending["attempts"] == 0
    finally:
        with engine.begin() as conn:
            conn.execute(
                text("""UPDATE feedback_outbox SET payload='{}'::jsonb, due_at=now()
                    WHERE reference=:ref AND audience='sender'"""),
                {"ref": ref},
            )
    with patch("data.mail.delivery.deliver") as deliver:
        feedback.drain(key)
        deliver.assert_called_once()
        confirmation = deliver.call_args.args[1]
        assert "Получихме обратната ти връзка!" in confirmation.text
        assert "private-text" not in confirmation.text


def test_invalid_saved_rating_does_not_block_independent_mail(caplog):
    assert local
    first, second = uuid4(), uuid4()
    bad, good = "FB-" + first.hex[:12].upper(), "FB-" + second.hex[:12].upper()
    with engine.begin() as conn:
        conn.execute(
            text("""INSERT INTO feedback_outbox(
                submission,fingerprint,reference,audience,recipient,backend,payload,due_at)
              VALUES (:a,:a,:bad,'owner','one@example.test','mailpit',
                      jsonb_build_object('kind','opinion','rating',6,'message','secret-text'),
                      now()-interval '2 hours'),
                     (:b,:b,:good,'sender','two@example.test','mailpit',
                      '{}'::jsonb,now()-interval '1 hour')"""),
            dict(a=first.bytes, b=second.bytes, bad=bad, good=good),
        )
    try:
        with patch("data.mail.delivery.deliver") as deliver:
            feedback.drain()
        received = [call.args[0] for call in deliver.call_args_list]
        assert "two@example.test" in received and "one@example.test" not in received
        assert jobs(good)[0]["state"] == "sent"
        [pending] = jobs(bad)
        assert pending["state"] == "pending" and pending["attempts"] == 0
        assert "invalid_projection" in caplog.text
        assert not any(
            value in caplog.text for value in (bad, "secret-text", "one@example.test")
        )
        assert feedback.claim(first.bytes) is None
    finally:
        with engine.begin() as conn:
            conn.execute(
                text("DELETE FROM feedback_outbox WHERE submission IN (:a,:b)"),
                dict(a=first.bytes, b=second.bytes),
            )


def test_bounded_retries_and_purge(account):
    c, _ = account
    with patch(
        "data.mail.delivery.deliver", side_effect=ConnectionRefusedError
    ) as send:
        ref = c.post(path, json=data(rating=2)).json()["reference"]
        for _ in range(6):
            ready(ref)
            feedback.drain()
        assert send.call_count == 10
        assert all(
            j["state"] == "failed" and j["payload"] is None and j["recipient"] is None
            for j in jobs(ref)
        )
    with engine.begin() as conn:
        conn.execute(
            text(
                "update feedback_outbox set created_at=now()-interval '49 hours' where reference=:r"
            ),
            {"r": ref},
        )
    feedback.drain()
    assert not jobs(ref)


def test_same_inbox_distinct_audiences(account, monkeypatch):
    c, me = account
    monkeypatch.setenv("FEEDBACK_TO_EMAIL", me["email"])
    with patch("data.mail.delivery.deliver") as deliver:
        res = c.post(path, json=data(kind="idea", message="картичка"))
        assert res.status_code == 202
        notice, receipt = deliver.call_args_list
        assert notice.args[0] == receipt.args[0] == me["email"]
        assert notice.kwargs["delivery_key"] != receipt.kwargs["delivery_key"]
        assert (
            "картичка" in notice.args[1].html and "картичка" not in receipt.args[1].html
        )


def test_scheduled_recovery_uses_protected_route(account, monkeypatch):
    c, _ = account
    with patch("data.jobs.feedback.drain"):
        ref = c.post(path, json=data(message="оценка")).json()["reference"]
    assert len(jobs(ref)) == 2
    key = uuid4().hex
    monkeypatch.setenv("AUDIO_TICK_SECRET", key)
    with (
        patch("data.jobs.maintenance.audio_tick", return_value={"failed": []}),
        patch("data.mail.delivery.deliver") as deliver,
    ):
        assert c.get("/api/v1/maintenance/audio-tick").status_code == 403
        deliver.assert_not_called()
        assert (
            c.get(
                "/api/v1/maintenance/audio-tick",
                headers={"Authorization": "Bearer " + key},
            ).status_code
            == 200
        )
        assert deliver.call_count == 2
        assert all(j["state"] == "sent" for j in jobs(ref))


def test_account_scoping(account):
    c, _ = account
    other, profile = register_account()
    try:
        body = data(rating=2)
        with patch("data.mail.delivery.deliver") as mail:
            assert (
                c.post(path, json=body).json()["reference"]
                != other.post(path, json=body).json()["reference"]
            )
            assert mail.call_count == 4
    finally:
        remove_fixture(profile)


@pytest.mark.parametrize("failure", ["audio", "feedback", "recaps"])
def test_scheduler_attempts_all_queues_on_failure(failure):
    from data.jobs import maintenance

    with (
        patch.object(maintenance, "audio_tick", return_value={"failed": []}) as audio,
        patch.object(feedback, "drain") as mail,
        patch.object(maintenance.recaps, "drain") as recaps,
    ):
        jobs = {"audio": audio, "feedback": mail, "recaps": recaps}
        jobs[failure].side_effect = RuntimeError()
        assert maintenance.tick()["failed"] == [failure]
        audio.assert_called_once_with()
        mail.assert_called_once_with()
        recaps.assert_called_once_with()
