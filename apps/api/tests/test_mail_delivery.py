import re
import smtplib
import ssl
from base64 import b64decode
from email import policy
from email.parser import BytesParser
from unittest.mock import Mock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

import main
from data import auth_mail
from data.database import runtime as core
from data.mail.delivery import cloud_mail_ready, deliver
from data.mail.templates import ASSETS, Recipient, code_letter
from domain.identity import CodeMail
from domain.services.auth_codes import CodeDelivery
from presentation.routers.operations import SUPPORTED_REVISIONS

PERSON = Recipient("Христо", 11)


@pytest.fixture
def gmail(monkeypatch):
    for key, value in {
        "MAIL_BACKEND": "gmail",
        "GMAIL_USER": "pilot.sender@gmail.com",
        "GMAIL_APP_PASSWORD": "aaaa bbbb cccc dddd",
        "APP_ENV": "production",
        "VERCEL_ENV": "production",
        "MAIL_FROM": "onboarding@resend.dev",
        "STORAGE_BACKEND": "s3",
        "S3_BUCKET": "example",
    }.items():
        monkeypatch.setenv(key, value)
    for module in (auth_mail, core):
        monkeypatch.setattr(module, "local", False)
    monkeypatch.setattr(core, "origin", "https://example.test")
    with patch("data.mail.delivery.smtplib.SMTP_SSL") as connect:
        yield connect


def test_gmail_reset_code(gmail):
    assert core.configured()
    auth_mail.send_code("member@example.test", "031415", PERSON)
    assert gmail.call_args.args == ("smtp.gmail.com", 465)
    context = gmail.call_args.kwargs["context"]
    assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
    smtp = gmail.return_value.__enter__.return_value
    smtp.login.assert_called_once_with("pilot.sender@gmail.com", "aaaabbbbccccdddd")
    message = smtp.send_message.call_args.args[0]
    assert message["From"] == "FortuneBite <pilot.sender@gmail.com>"
    assert message["To"] == "member@example.test"
    wire = BytesParser(policy=policy.default).parsebytes(message.as_bytes())
    for subtype in ["plain", "html"]:
        body = wire.get_body(preferencelist=(subtype,)).get_content()
        assert "031415" in body and "Христо" in body and "10 минути" in body
        assert "споделяй" not in body and "123456" not in body
    assert "031415" not in wire["Subject"]
    assert "смяна на паролата" in wire["Subject"]
    images = [part for part in wire.walk() if part.get_content_maintype() == "image"]
    assert len(images) == 3
    assert all(
        part.get_content_disposition() == "inline"
        and f"cid:{part['Content-ID'][1:-1]}" in body
        for part in images
    )
    assert (ASSETS / "avatar-11.png").read_bytes() in [
        part.get_content() for part in images
    ]
    assert "https://" not in body and "<script" not in body
    assert "aaaabbbb" not in message.as_string()


def test_gmail_status_with_old_resend_settings(gmail):
    with patch.object(core, "revision", return_value=max(SUPPORTED_REVISIONS)):
        assert TestClient(main.app).get("/api/v1/status").json() == {
            "database": True,
            "mail": "configured",
        }


def test_missing_credentials_do_not_disable_existing_sessions(gmail, monkeypatch):
    monkeypatch.delenv("GMAIL_APP_PASSWORD")
    assert not core.configured()
    assert core.configured(require_mail=False)
    with patch.object(core, "revision", return_value=max(SUPPORTED_REVISIONS)):
        assert TestClient(main.app).get("/api/v1/ready").json() == {"ready": True}
        assert TestClient(main.app).get("/api/v1/status").json() == {
            "database": True,
            "mail": "unavailable",
        }
    with pytest.raises(RuntimeError):
        auth_mail.send_code("member@example.test", "123456", PERSON)
    gmail.assert_not_called()


def test_never_retry_on_resend(gmail):
    smtp = gmail.return_value.__enter__.return_value
    smtp.login.side_effect = smtplib.SMTPAuthenticationError(535, b"disabled")
    with (
        patch("data.mail.delivery.httpx.post") as resend,
        pytest.raises(smtplib.SMTPAuthenticationError),
    ):
        auth_mail.send_code("member@example.test", "123456", PERSON)
    smtp.send_message.assert_not_called()
    resend.assert_not_called()


@pytest.mark.parametrize("backend", ["resend", "gmail"])
def test_cloud_preview_allowlist(gmail, monkeypatch, backend):
    monkeypatch.setenv("MAIL_BACKEND", backend)
    monkeypatch.setenv("RESEND_API_KEY", "example")
    monkeypatch.setenv("APP_ENV", "preview")
    monkeypatch.setenv("VERCEL_ENV", "preview")
    monkeypatch.setenv("PREVIEW_RECIPIENTS", "member@example.test")
    assert cloud_mail_ready()
    with patch("data.mail.delivery.httpx.post") as resend:
        revoke = Mock()
        item = CodeMail(uuid4(), "other@example.test", "123456", "reset")
        assert not CodeDelivery(auth_mail.deliver_code, revoke).deliver(item)
        revoke.assert_called_once_with(item.challenge_id)
        gmail.assert_not_called()
        resend.assert_not_called()
        auth_mail.send_code("member@example.test", "123456", PERSON)
        assert gmail.called == (backend == "gmail")
        assert resend.called == (backend == "resend")
        if resend.called:
            payload = resend.call_args.kwargs["json"]
            assert "Христо, въведи кода" in payload["html"]
            assert "123456" in payload["text"]
            assert len(payload["attachments"]) == 3
            for image in payload["attachments"]:
                assert "cid:" + image["content_id"] in payload["html"]
                assert b64decode(image["content"]).startswith(b"\x89PNG")


def test_local_environment_does_not_inherit_cloud_settings(gmail):
    with pytest.raises(RuntimeError):
        deliver("member@example.test", code_letter("123456", PERSON), local=True)
    gmail.assert_not_called()


def test_gmail_rejection_revokes_reset_without_leaking_address(monkeypatch):
    from uuid import uuid4

    from sqlalchemy import text

    assert core.local
    address = f"{uuid4()}@example.test"

    def reject(*args, **kwargs):
        raise smtplib.SMTPAuthenticationError(535, b"private provider response")

    monkeypatch.setattr(auth_mail, "deliver", reject)
    with core.engine.begin() as conn:
        uid = conn.scalar(
            text("""INSERT INTO users(email, first_name,middle_name,last_name,username,avatar_id,gender,email_verified)
            VALUES(:email, 'Тест','Петров','Иванов','gml0135',1,'male',true) RETURNING id"""),
            {"email": address},
        )
    try:
        with TestClient(main.app, headers={"Origin": core.origin}) as client:
            response = client.post("/api/v1/auth/reset/start", json={"email": address})
        assert response.status_code == 202
        assert (
            address not in response.text
            and "private provider response" not in response.text
        )
        with core.engine.begin() as conn:
            assert conn.scalar(
                text(
                    "SELECT revoked_at IS NOT NULL FROM otp_challenges WHERE reset_user_id=:uid"
                ),
                {"uid": uid},
            )
    finally:
        with core.engine.begin() as conn:
            conn.execute(text("DELETE FROM users WHERE id=:uid"), {"uid": uid})


def test_all_avatar_ids_match_picker():
    originals = sorted((ASSETS.parents[1] / "web/src/avatars").glob("*.png"))
    assert len(originals) == 20
    for i, avatar in enumerate(originals, start=1):
        letter = code_letter("011111", Recipient("Иван", i))
        assert avatar.read_bytes() in letter.images.values()


def test_name_escaped_in_email():
    name = "O'Neil <b> &"
    letter = code_letter("012345", Recipient(name, 1))
    assert name in letter.text and name not in letter.html
    assert "O&#x27;Neil &lt;b&gt; &amp;" in letter.html


def test_feedback_accepted_before_failed_quit(gmail):
    from data.mail.feedback import confirmation

    gmail.return_value.__exit__.side_effect = smtplib.SMTPResponseException(421, b"bye")
    deliver(
        "member@example.test",
        confirmation("FB-TEST"),
        local=False,
        delivery_key="FB-TEST-sender",
    )
    smtp = gmail.return_value.__enter__.return_value
    smtp.send_message.assert_called_once()
    assert (
        smtp.send_message.call_args.args[0]["Message-ID"]
        == "<FB-TEST-sender@fortune-bite.vercel.app>"
    )


def test_feedback_resend_idempotency(gmail, monkeypatch):
    from data.mail.feedback import confirmation

    monkeypatch.setenv("MAIL_BACKEND", "resend")
    monkeypatch.setenv("RESEND_API_KEY", "example")
    with patch("data.mail.delivery.httpx.post") as send:
        for _ in range(2):
            deliver(
                "member@example.test",
                confirmation("FB-TEST"),
                local=False,
                delivery_key="FB-TEST-sender",
            )
        assert send.call_count == 2
        for request in send.call_args_list:
            assert request.kwargs["headers"]["Idempotency-Key"] == "FB-TEST-sender"
            assert request.kwargs["json"]["to"] == ["member@example.test"]


def test_official_gmail_sender_can_receive_feedback(gmail, monkeypatch):
    from data.jobs import feedback

    monkeypatch.setattr(feedback, "local", False)
    monkeypatch.setenv("FEEDBACK_TO_EMAIL", core.env["GMAIL_USER"])
    assert feedback.owner_address() == core.env["GMAIL_USER"]


def test_registration_letter():
    letter = code_letter("019823", PERSON, purpose="register")
    assert "регистрация" in letter.subject and "019823" not in letter.subject
    for body in [letter.text, letter.html]:
        assert "Христо" in body and "019823" in body and "10 минути" in body
        assert "Моят профил" not in body and "регистрацията" in body


def test_local_signup_uses_explicit_gmail_sender(monkeypatch):
    from uuid import uuid4

    from test_auth import base, client, names, password, remove_fixture

    from data.jobs import feedback

    sender = "pilot.sender@gmail.com"
    recipient = f"{uuid4().hex}@example.com"
    monkeypatch.setenv("MAIL_BACKEND", "gmail")
    monkeypatch.setenv("GMAIL_USER", sender)
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "aaaa bbbb cccc dddd")
    monkeypatch.delenv("FEEDBACK_TO_EMAIL")
    monkeypatch.setenv("LOCAL_GMAIL_ENABLED", "0")
    assert core.local and not core.configured()
    with (
        patch("data.mail.delivery.smtplib.SMTP_SSL") as connect,
        patch("data.mail.delivery.smtplib.SMTP") as mailpit,
    ):
        monkeypatch.setenv("LOCAL_GMAIL_ENABLED", "1")
        assert (
            core.configured()
            and TestClient(main.app).get("/api/v1/status").json()["mail"]
            == "configured"
        )
        assert feedback.owner_address() == sender
        c = client()
        res = c.post(base + "/auth/register/start", json={**names, "email": recipient})
        assert res.status_code == 202
        assert res.json()["test_mail"] is False
        assert c.get(base + "/me").status_code == 401
        smtp = connect.return_value.__enter__.return_value
        smtp.login.assert_called_once_with(sender, "aaaabbbbccccdddd")
        smtp.send_message.assert_called_once()
        msg = smtp.send_message.call_args.args[0]
        assert msg["From"] == f"FortuneBite <{sender}>"
        assert msg["To"] == recipient and "регистрация" in msg["Subject"]
        assert smtp.send_message.call_args.kwargs == {
            "from_addr": sender,
            "to_addrs": [recipient],
        }
        signup = {
            **names,
            "email": recipient,
            "password": password,
            "challenge_id": res.json()["challenge_id"],
            "code": re.search(r"\b[0-9]{6}\b", msg.get_body(("plain",)).get_content())[
                0
            ],
        }
        assert c.post(base + "/auth/register", json=signup).status_code == 201
        c.headers["X-CSRF-Token"] = c.cookies["csrf"]
        me = c.get(base + "/me").json()
        try:
            request = {
                "kind": "problem",
                "area": "voice",
                "message": "Сигнал",
                "request_id": str(uuid4()),
            }
            monkeypatch.setenv("FEEDBACK_TO_EMAIL", "feedback@example.test")
            assert c.post(base + "/feedback", json=request).status_code == 503
            monkeypatch.delenv("FEEDBACK_TO_EMAIL")
            assert c.post(base + "/feedback", json=request).status_code == 202
            notice, receipt = smtp.send_message.call_args_list[1:]
            for call, address in [(notice, sender), (receipt, recipient)]:
                assert call.args[0]["From"] == f"FortuneBite <{sender}>"
                assert call.args[0]["To"] == address
                assert call.kwargs == {"from_addr": sender, "to_addrs": [address]}
            assert "Сигнал за проблем" in notice.args[0]["Subject"]
            assert (
                receipt.args[0]["Subject"]
                == "Благодарим ти, че си част от FortuneBite! 💛"
            )
        finally:
            remove_fixture(me)
        mailpit.assert_not_called()
        connect.reset_mock()
        monkeypatch.setenv("FB_ISOLATED_BROWSER", "1")
        assert not core.configured()
        with pytest.raises(RuntimeError):
            deliver(recipient, code_letter("012345", PERSON), local=True)
        connect.assert_not_called()


def test_registration_not_revoked_when_quit_fails_after_acceptance(gmail):
    gmail.return_value.__exit__.side_effect = smtplib.SMTPResponseException(421, b"bye")
    deliver(
        "member@example.test",
        code_letter("012345", PERSON, purpose="register"),
        local=False,
    )
    gmail.return_value.__enter__.return_value.send_message.assert_called_once()
