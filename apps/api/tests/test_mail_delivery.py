import smtplib
import ssl
from unittest.mock import patch

import pytest

import auth
import core
import main
from mail_delivery import cloud_mail_ready, deliver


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
    for module in (auth, core, main):
        monkeypatch.setattr(module, "local", False)
    monkeypatch.setattr(core, "origin", "https://example.test")
    with patch("mail_delivery.smtplib.SMTP_SSL") as connect:
        yield connect


@pytest.mark.parametrize("purpose", ["register", "login", "reset"])
def test_gmail_codes(gmail, purpose):
    assert core.configured()
    auth.send_code("member@example.test", "031415", purpose)
    assert gmail.call_args.args == ("smtp.gmail.com", 465)
    context = gmail.call_args.kwargs["context"]
    assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
    smtp = gmail.return_value.__enter__.return_value
    smtp.login.assert_called_once_with("pilot.sender@gmail.com", "aaaabbbbccccdddd")
    message = smtp.send_message.call_args.args[0]
    assert message["From"] == "FortuneBite <pilot.sender@gmail.com>"
    assert message["To"] == "member@example.test"
    assert "031415" in message.get_content()
    assert ("Нова парола" in message["Subject"]) == (purpose == "reset")
    assert "aaaabbbb" not in message.as_string()


def test_gmail_status_with_old_resend_settings(gmail):
    with patch.object(main, "engine") as db:
        db.connect.return_value.__enter__.return_value.scalar.return_value = "0012"
        assert main.status() == {"database": True, "mail": "configured"}


def test_missing_credentials_do_not_disable_existing_sessions(gmail, monkeypatch):
    monkeypatch.delenv("GMAIL_APP_PASSWORD")
    assert not core.configured()
    assert core.configured(require_mail=False)
    with pytest.raises(RuntimeError):
        auth.send_code("member@example.test", "123456", "register")
    gmail.assert_not_called()


def test_never_retry_on_resend(gmail):
    smtp = gmail.return_value.__enter__.return_value
    smtp.login.side_effect = smtplib.SMTPAuthenticationError(535, b"disabled")
    with (
        patch("mail_delivery.httpx.post") as resend,
        pytest.raises(smtplib.SMTPAuthenticationError),
    ):
        auth.send_code("member@example.test", "123456", "login")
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
    with patch("mail_delivery.httpx.post") as resend:
        auth.send_code("other@example.test", "123456", "register")
        gmail.assert_not_called()
        resend.assert_not_called()
        auth.send_code("member@example.test", "123456", "register")
        assert gmail.called == (backend == "gmail")
        assert resend.called == (backend == "resend")


def test_local_environment_never_uses_cloud(gmail):
    with pytest.raises(RuntimeError):
        deliver("member@example.test", "subject", "body", local=True)
    gmail.assert_not_called()


def test_gmail_rejection_revokes_registration_without_leaking_address(monkeypatch):
    from uuid import uuid4

    from fastapi.testclient import TestClient
    from sqlalchemy import text

    assert core.local
    address = f"{uuid4()}@example.test"

    def reject(*args, **kwargs):
        raise smtplib.SMTPAuthenticationError(535, b"private provider response")

    monkeypatch.setattr(auth, "deliver", reject)
    with TestClient(main.app, headers={"Origin": core.origin}) as client:
        response = client.post(
            "/api/v1/auth/register/start",
            json={
                "email": address,
                "first_name": "Тест",
                "middle_name": "Петров",
                "last_name": "Иванов",
                "avatar_id": 1,
            },
        )
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "mail"
    assert (
        address not in response.text
        and "private provider response" not in response.text
    )
    with core.engine.begin() as conn:
        assert conn.scalar(
            text(
                "DELETE FROM otp_challenges WHERE email=:email RETURNING revoked_at IS NOT NULL"
            ),
            {"email": address},
        )
