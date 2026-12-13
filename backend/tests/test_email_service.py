import logging
import smtplib
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from backend.infrastructure.email_service import (
    DEFAULT_SMTP_FROM_NAME,
    DEFAULT_SMTP_HOST,
    DEFAULT_SMTP_PORT,
    EmailConfig,
    EmailConfigError,
    EmailDeliveryError,
    EmailService,
    EmailValidationError,
    InlineImage,
    send_email,
)

SECRET_PASS = "abcd1234efgh5678"


def _valid_env(**overrides: str) -> dict[str, str]:
    env = {
        "SMTP_HOST": "smtp.gmail.com",
        "SMTP_PORT": "587",
        "SMTP_USER": "uniconnect.ubb@gmail.com",
        "SMTP_PASS": SECRET_PASS,
        "SMTP_FROM_NAME": "UniConnect",
        "SMTP_FROM_EMAIL": "uniconnect.ubb@gmail.com",
    }
    env.update(overrides)
    return env


def _mock_smtp_factory() -> tuple[MagicMock, MagicMock]:
    server = MagicMock()
    factory = MagicMock()
    factory.return_value.__enter__.return_value = server
    return factory, server


# ---------------------------------------------------------------------------
# 1. Successful email dispatch
# ---------------------------------------------------------------------------


def test_send_email_html_and_text_fallback_dispatches_via_starttls() -> None:
    factory, server = _mock_smtp_factory()
    config = EmailConfig.from_env(_valid_env())
    service = EmailService(config=config, smtp_factory=factory)

    service.send_email(
        to="student@stud.ubbcluj.ro",
        subject="Confirm your account",
        html="<p>Welcome to <strong>UniConnect</strong>!</p>",
        text="Welcome to UniConnect!",
    )

    factory.assert_called_once_with("smtp.gmail.com", 587, timeout=10.0)
    assert server.ehlo.call_count == 2
    server.starttls.assert_called_once()
    assert "context" in server.starttls.call_args.kwargs
    server.login.assert_called_once_with("uniconnect.ubb@gmail.com", SECRET_PASS)
    server.send_message.assert_called_once()

    sent_msg = server.send_message.call_args.args[0]
    assert sent_msg["From"] == "UniConnect <uniconnect.ubb@gmail.com>"
    assert sent_msg["To"] == "student@stud.ubbcluj.ro"
    assert sent_msg["Subject"] == "Confirm your account"
    assert sent_msg.is_multipart()
    assert sent_msg.get_content_type() == "multipart/alternative"
    parts = {part.get_content_type(): part.get_content() for part in sent_msg.iter_parts()}
    assert "Welcome to UniConnect!" in parts["text/plain"]
    assert "<strong>UniConnect</strong>" in parts["text/html"]


def test_send_email_html_only_sets_html_content_type() -> None:
    factory, server = _mock_smtp_factory()
    service = EmailService(config=EmailConfig.from_env(_valid_env()), smtp_factory=factory)

    service.send_email(
        to="student@stud.ubbcluj.ro",
        subject="HTML only",
        html="<p>Hello</p>",
    )

    sent_msg = server.send_message.call_args.args[0]
    assert not sent_msg.is_multipart()
    assert sent_msg.get_content_type() == "text/html"
    assert "<p>Hello</p>" in sent_msg.get_content()


def test_send_email_text_only_and_multiple_recipients() -> None:
    factory, server = _mock_smtp_factory()
    service = EmailService(config=EmailConfig.from_env(_valid_env()), smtp_factory=factory)

    service.send_email(
        to=["one@ubbcluj.ro", "two@ubbcluj.ro"],
        subject="Event update",
        text="Plain text update",
    )

    sent_msg = server.send_message.call_args.args[0]
    assert sent_msg["To"] == "one@ubbcluj.ro, two@ubbcluj.ro"
    assert sent_msg.get_content_type() == "text/plain"
    assert "Plain text update" in sent_msg.get_content()


def test_convenience_send_email_uses_env_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.delenv("SMTP_PORT", raising=False)
    monkeypatch.delenv("SMTP_FROM_NAME", raising=False)
    monkeypatch.delenv("SMTP_FROM_EMAIL", raising=False)
    monkeypatch.delenv("SMTP_TIMEOUT", raising=False)
    monkeypatch.setenv("SMTP_USER", "uniconnect.ubb@gmail.com")
    monkeypatch.setenv("SMTP_PASS", SECRET_PASS)

    factory, server = _mock_smtp_factory()
    with patch("backend.infrastructure.email_service.smtplib.SMTP", factory):
        send_email(
            to="student@stud.ubbcluj.ro",
            subject="Hello",
            text="Body text",
        )

    factory.assert_called_once_with(DEFAULT_SMTP_HOST, DEFAULT_SMTP_PORT, timeout=10.0)
    sent_msg = server.send_message.call_args.args[0]
    assert sent_msg["From"] == f"{DEFAULT_SMTP_FROM_NAME} <uniconnect.ubb@gmail.com>"


# ---------------------------------------------------------------------------
# 2. Configuration & input validation errors (fail fast before SMTP connect)
# ---------------------------------------------------------------------------


def test_config_fails_fast_when_required_env_vars_missing() -> None:
    with pytest.raises(EmailConfigError) as exc_info:
        EmailConfig.from_env({})
    msg = str(exc_info.value)
    assert "SMTP_USER" in msg
    assert "SMTP_PASS" in msg


def test_config_rejects_invalid_port() -> None:
    with pytest.raises(EmailConfigError, match="SMTP_PORT"):
        EmailConfig.from_env(_valid_env(SMTP_PORT="not-a-port"))

    with pytest.raises(EmailConfigError, match="SMTP_PORT"):
        EmailConfig.from_env(_valid_env(SMTP_PORT="70000"))


def test_config_rejects_invalid_from_email() -> None:
    with pytest.raises(EmailConfigError, match="SMTP_FROM_EMAIL"):
        EmailConfig.from_env(_valid_env(SMTP_FROM_EMAIL="not-an-email"))


def test_config_repr_never_exposes_password() -> None:
    config = EmailConfig.from_env(_valid_env())
    assert SECRET_PASS not in repr(config)


@pytest.mark.parametrize(
    ("kwargs", "expected_match"),
    [
        ({"to": "", "subject": "Hi", "text": "Body"}, "Invalid recipient"),
        ({"to": "invalid-email", "subject": "Hi", "text": "Body"}, "Invalid recipient"),
        ({"to": [], "subject": "Hi", "text": "Body"}, "At least one recipient"),
        (
            {"to": "a@b.com\r\nBcc: evil@x.com", "subject": "Hi", "text": "Body"},
            "newline",
        ),
        ({"to": "a@b.com", "subject": "   ", "text": "Body"}, "subject is required"),
        (
            {"to": "a@b.com", "subject": "Hello\nInjected", "text": "Body"},
            "newline",
        ),
        ({"to": "a@b.com", "subject": "Hi"}, "html"),
        ({"to": "a@b.com", "subject": "Hi", "html": "   ", "text": ""}, "html"),
    ],
)
def test_validation_errors_fail_before_connecting(
    kwargs: dict[str, Any], expected_match: str
) -> None:
    factory, _server = _mock_smtp_factory()
    service = EmailService(config=EmailConfig.from_env(_valid_env()), smtp_factory=factory)

    with pytest.raises(EmailValidationError, match=expected_match):
        service.send_email(**kwargs)

    factory.assert_not_called()


# ---------------------------------------------------------------------------
# 3. Graceful SMTP error handling without leaking SMTP_PASS
# ---------------------------------------------------------------------------


def test_smtp_auth_failure_raises_delivery_error_without_exposing_password(
    caplog: pytest.LogCaptureFixture,
) -> None:
    factory, server = _mock_smtp_factory()
    server.login.side_effect = smtplib.SMTPAuthenticationError(
        535, f"Username and Password not accepted for {SECRET_PASS}".encode()
    )
    service = EmailService(config=EmailConfig.from_env(_valid_env()), smtp_factory=factory)

    with (
        caplog.at_level(logging.ERROR),
        pytest.raises(EmailDeliveryError, match="SMTP authentication failed") as exc_info,
    ):
        service.send_email(to="student@stud.ubbcluj.ro", subject="Hi", text="Hello")

    assert SECRET_PASS not in str(exc_info.value)
    assert SECRET_PASS not in caplog.text


def test_smtp_transport_failure_is_logged_and_redacts_password(
    caplog: pytest.LogCaptureFixture,
) -> None:
    factory, server = _mock_smtp_factory()
    server.send_message.side_effect = smtplib.SMTPException(
        f"Temporary failure with secret {SECRET_PASS}"
    )
    service = EmailService(config=EmailConfig.from_env(_valid_env()), smtp_factory=factory)

    with (
        caplog.at_level(logging.ERROR),
        pytest.raises(EmailDeliveryError, match="Failed to send email") as exc_info,
    ):
        service.send_email(to="student@stud.ubbcluj.ro", subject="Hi", text="Hello")

    assert SECRET_PASS not in str(exc_info.value)
    assert SECRET_PASS not in caplog.text
    assert "[REDACTED]" in caplog.text


def test_network_error_raises_delivery_error(caplog: pytest.LogCaptureFixture) -> None:
    factory, _server = _mock_smtp_factory()
    factory.side_effect = TimeoutError("timed out")
    service = EmailService(config=EmailConfig.from_env(_valid_env()), smtp_factory=factory)

    with (
        caplog.at_level(logging.ERROR),
        pytest.raises(EmailDeliveryError, match="timed out") as exc_info,
    ):
        service.send_email(to="student@stud.ubbcluj.ro", subject="Hi", text="Hello")

    assert SECRET_PASS not in str(exc_info.value)
    assert SECRET_PASS not in caplog.text


# ---------------------------------------------------------------------------
# 4. Inline images (CID attachments for HTML emails, e.g. QR codes)
# ---------------------------------------------------------------------------


def test_send_email_with_inline_image_builds_multipart_related() -> None:
    factory, server = _mock_smtp_factory()
    service = EmailService(config=EmailConfig.from_env(_valid_env()), smtp_factory=factory)
    fake_png = b"\x89PNG\r\n\x1a\nFAKEPNGDATA"

    service.send_email(
        to="student@stud.ubbcluj.ro",
        subject="Your ticket",
        html='<p>Ticket:</p><img src="cid:ticket-qr" />',
        text="Ticket code: UC-1234",
        inline_images=[InlineImage(cid="ticket-qr", content=fake_png, filename="ticket.png")],
    )

    sent_msg = server.send_message.call_args.args[0]
    assert sent_msg.get_content_type() == "multipart/alternative"
    top_parts = list(sent_msg.iter_parts())
    assert top_parts[0].get_content_type() == "text/plain"
    assert top_parts[1].get_content_type() == "multipart/related"
    related_parts = list(top_parts[1].iter_parts())
    assert related_parts[0].get_content_type() == "text/html"
    assert related_parts[1].get_content_type() == "image/png"
    assert related_parts[1]["Content-ID"] == "<ticket-qr>"
    assert related_parts[1].get_payload(decode=True) == fake_png


def test_send_email_inline_images_validation() -> None:
    factory, _server = _mock_smtp_factory()
    service = EmailService(config=EmailConfig.from_env(_valid_env()), smtp_factory=factory)

    with pytest.raises(EmailValidationError, match="require 'html'"):
        service.send_email(
            to="student@stud.ubbcluj.ro",
            subject="Text only",
            text="Plain text",
            inline_images=[InlineImage(cid="qr", content=b"123")],
        )

    with pytest.raises(EmailValidationError, match="non-empty bytes"):
        service.send_email(
            to="student@stud.ubbcluj.ro",
            subject="Empty image",
            html="<img src='cid:qr' />",
            inline_images=[InlineImage(cid="qr", content=b"")],
        )

    with pytest.raises(EmailValidationError, match="cid"):
        service.send_email(
            to="student@stud.ubbcluj.ro",
            subject="Missing cid",
            html="<img src='cid:qr' />",
            inline_images=[InlineImage(cid="   ", content=b"123")],
        )


def test_send_email_html_only_with_inline_image() -> None:
    factory, server = _mock_smtp_factory()
    service = EmailService(config=EmailConfig.from_env(_valid_env()), smtp_factory=factory)
    fake_png = b"\x89PNG\r\n\x1a\nHTMLONLY"

    service.send_email(
        to="student@stud.ubbcluj.ro",
        subject="HTML only ticket",
        html='<img src="cid:qr-only" />',
        inline_images=[InlineImage(cid="qr-only", content=fake_png)],
    )

    sent_msg = server.send_message.call_args.args[0]
    assert sent_msg.get_content_type() == "multipart/related"
    parts = list(sent_msg.iter_parts())
    assert parts[0].get_content_type() == "text/html"
    assert parts[1].get_content_type() == "image/png"
    assert parts[1]["Content-ID"] == "<qr-only>"
    assert parts[1].get_payload(decode=True) == fake_png
