"""Reusable SMTP email service for the UniConnect backend.

Reads SMTP settings from environment variables and sends transactional emails over
STARTTLS (default: Gmail SMTP on port 587) using Python's standard library.

Example usage::

    from backend.infrastructure.email_service import EmailError, send_email

    try:
        send_email(
            to="student@stud.ubbcluj.ro",
            subject="Confirm your UniConnect account",
            html="<p>Click <a href='https://uniconnect.app/verify?token=...'>here</a> to confirm.</p>",
            text="Confirm your account: https://uniconnect.app/verify?token=...",
        )
    except EmailError as exc:
        # Handle or log failure according to the caller's policy
        ...
"""

import logging
import os
import re
import smtplib
import ssl
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from email.message import EmailMessage
from email.utils import formataddr
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_SMTP_HOST = "smtp.gmail.com"
DEFAULT_SMTP_PORT = 587
DEFAULT_SMTP_FROM_NAME = "UniConnect"
DEFAULT_SMTP_TIMEOUT = 10.0

_EMAIL_PATTERN = re.compile(r"^[^@\s\r\n]+@[^@\s\r\n]+\.[^@\s\r\n]+$")


class EmailError(Exception):
    """Base exception for all email service errors."""


class EmailConfigError(EmailError):
    """Raised when required SMTP configuration is missing or invalid."""


class EmailValidationError(EmailError):
    """Raised when email parameters (recipient, subject, or body) are invalid."""


class EmailDeliveryError(EmailError):
    """Raised when sending an email fails at the SMTP transport layer."""


@dataclass(frozen=True)
class InlineImage:
    """Binary image embedded inline in an HTML email via Content-ID (cid:...)."""

    cid: str
    content: bytes
    maintype: str = "image"
    subtype: str = "png"
    filename: str | None = None


def _has_header_injection(value: str) -> bool:
    return "\r" in value or "\n" in value


def _is_valid_email(address: str) -> bool:
    return bool(_EMAIL_PATTERN.match(address))


def _sanitize_secret(text: str, secret: str) -> str:
    if not secret:
        return text
    return text.replace(secret, "[REDACTED]")


@dataclass(frozen=True)
class EmailConfig:
    """SMTP configuration loaded from environment variables."""

    username: str
    password: str = field(repr=False)
    host: str = DEFAULT_SMTP_HOST
    port: int = DEFAULT_SMTP_PORT
    from_name: str = DEFAULT_SMTP_FROM_NAME
    from_email: str = ""
    timeout: float = DEFAULT_SMTP_TIMEOUT

    def __post_init__(self) -> None:
        if not self.from_email:
            object.__setattr__(self, "from_email", self.username)

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "EmailConfig":
        """Build and validate SMTP configuration from environment variables."""
        source = os.environ if env is None else env

        host = source.get("SMTP_HOST", DEFAULT_SMTP_HOST).strip() or DEFAULT_SMTP_HOST
        raw_port = source.get("SMTP_PORT", str(DEFAULT_SMTP_PORT)).strip() or str(DEFAULT_SMTP_PORT)
        username = source.get("SMTP_USER", "").strip()
        password = source.get("SMTP_PASS", "").strip()
        from_name = (
            source.get("SMTP_FROM_NAME", DEFAULT_SMTP_FROM_NAME).strip() or DEFAULT_SMTP_FROM_NAME
        )
        from_email = source.get("SMTP_FROM_EMAIL", "").strip() or username
        raw_timeout = source.get("SMTP_TIMEOUT", str(DEFAULT_SMTP_TIMEOUT)).strip() or str(
            DEFAULT_SMTP_TIMEOUT
        )

        missing: list[str] = []
        if not username:
            missing.append("SMTP_USER")
        if not password:
            missing.append("SMTP_PASS")
        if missing:
            raise EmailConfigError(
                f"Missing required SMTP environment variable(s): {', '.join(missing)}."
            )

        if _has_header_injection(host):
            raise EmailConfigError("SMTP_HOST contains invalid newline characters.")
        if _has_header_injection(from_name):
            raise EmailConfigError("SMTP_FROM_NAME contains invalid newline characters.")
        if not _is_valid_email(from_email):
            raise EmailConfigError("SMTP_FROM_EMAIL must be a valid email address.")

        try:
            port = int(raw_port)
        except ValueError as exc:
            raise EmailConfigError(f"SMTP_PORT must be a valid integer, got {raw_port!r}.") from exc
        if not 1 <= port <= 65535:
            raise EmailConfigError(f"SMTP_PORT must be between 1 and 65535, got {port}.")

        try:
            timeout = float(raw_timeout)
        except ValueError as exc:
            raise EmailConfigError(
                f"SMTP_TIMEOUT must be a valid number, got {raw_timeout!r}."
            ) from exc
        if timeout <= 0:
            raise EmailConfigError(f"SMTP_TIMEOUT must be greater than 0, got {timeout}.")

        return cls(
            host=host,
            port=port,
            username=username,
            password=password,
            from_name=from_name,
            from_email=from_email,
            timeout=timeout,
        )


def _normalize_recipients(to: str | Sequence[str]) -> list[str]:
    if isinstance(to, str):
        raw_recipients: Sequence[str] = [to]
    elif isinstance(to, Sequence):
        raw_recipients = to
    else:
        raise EmailValidationError("Recipient 'to' must be an email string or list of emails.")

    if not raw_recipients:
        raise EmailValidationError("At least one recipient email address is required.")

    cleaned: list[str] = []
    for item in raw_recipients:
        if not isinstance(item, str):
            raise EmailValidationError("Each recipient must be an email string.")
        if _has_header_injection(item):
            raise EmailValidationError("Recipient email contains invalid newline characters.")
        address = item.strip()
        if not address or not _is_valid_email(address):
            raise EmailValidationError(f"Invalid recipient email address: {item!r}.")
        cleaned.append(address)
    return cleaned


def _validate_message_inputs(
    to: str | Sequence[str],
    subject: str,
    html: str | None,
    text: str | None,
) -> tuple[list[str], str, str | None, str | None]:
    recipients = _normalize_recipients(to)

    if not isinstance(subject, str):
        raise EmailValidationError("Email subject must be a string.")
    if _has_header_injection(subject):
        raise EmailValidationError("Email subject contains invalid newline characters.")
    cleaned_subject = subject.strip()
    if not cleaned_subject:
        raise EmailValidationError("Email subject is required.")

    if html is not None and not isinstance(html, str):
        raise EmailValidationError("Email 'html' body must be a string.")
    if text is not None and not isinstance(text, str):
        raise EmailValidationError("Email 'text' body must be a string.")

    cleaned_html = html if html and html.strip() else None
    cleaned_text = text if text and text.strip() else None
    if cleaned_html is None and cleaned_text is None:
        raise EmailValidationError("At least one of 'html' or 'text' body content is required.")

    return recipients, cleaned_subject, cleaned_html, cleaned_text


def _validate_inline_images(
    inline_images: Sequence[InlineImage] | None,
    has_html: bool,
) -> list[InlineImage]:
    if not inline_images:
        return []
    if not has_html:
        raise EmailValidationError("Inline images require 'html' body content.")

    validated: list[InlineImage] = []
    for img in inline_images:
        if not isinstance(img, InlineImage):
            raise EmailValidationError("Each inline image must be an InlineImage instance.")
        if not isinstance(img.cid, str) or _has_header_injection(img.cid):
            raise EmailValidationError("Inline image 'cid' must be a valid string.")
        cleaned_cid = img.cid.strip().strip("<>")
        if not cleaned_cid:
            raise EmailValidationError("Inline image 'cid' is required.")
        if not isinstance(img.content, (bytes, bytearray)) or not img.content:
            raise EmailValidationError("Inline image 'content' must be non-empty bytes.")
        if (
            not isinstance(img.maintype, str)
            or not img.maintype.strip()
            or _has_header_injection(img.maintype)
        ):
            raise EmailValidationError("Inline image 'maintype' must be a valid string.")
        if (
            not isinstance(img.subtype, str)
            or not img.subtype.strip()
            or _has_header_injection(img.subtype)
        ):
            raise EmailValidationError("Inline image 'subtype' must be a valid string.")
        if img.filename is not None and (
            not isinstance(img.filename, str) or _has_header_injection(img.filename)
        ):
            raise EmailValidationError("Inline image 'filename' must be a valid string.")
        validated.append(
            InlineImage(
                cid=cleaned_cid,
                content=bytes(img.content),
                maintype=img.maintype.strip(),
                subtype=img.subtype.strip(),
                filename=img.filename.strip() if img.filename else None,
            )
        )
    return validated


def _build_message(
    config: EmailConfig,
    recipients: Sequence[str],
    subject: str,
    html: str | None,
    text: str | None,
    inline_images: Sequence[InlineImage] | None = None,
) -> EmailMessage:
    message = EmailMessage()
    message["From"] = formataddr((config.from_name, config.from_email))
    message["To"] = ", ".join(recipients)
    message["Subject"] = subject

    if text is not None and html is not None:
        message.set_content(text)
        message.add_alternative(html, subtype="html")
        if inline_images:
            payload = message.get_payload()
            if isinstance(payload, list) and payload:
                html_part = payload[-1]
                for img in inline_images:
                    html_part.add_related(
                        img.content,
                        maintype=img.maintype,
                        subtype=img.subtype,
                        cid=f"<{img.cid}>",
                        filename=img.filename,
                    )
        return message

    if html is not None:
        message.set_content(html, subtype="html")
        if inline_images:
            for img in inline_images:
                message.add_related(
                    img.content,
                    maintype=img.maintype,
                    subtype=img.subtype,
                    cid=f"<{img.cid}>",
                    filename=img.filename,
                )
        return message

    message.set_content(text or "")
    return message


class EmailService:
    """Decoupled SMTP email sender supporting STARTTLS authentication."""

    def __init__(
        self,
        config: EmailConfig | None = None,
        smtp_factory: Callable[..., Any] | None = None,
    ) -> None:
        self._config = config
        self._smtp_factory = smtp_factory

    def _resolve_config(self) -> EmailConfig:
        if self._config is not None:
            return self._config
        return EmailConfig.from_env()

    def send_email(
        self,
        to: str | Sequence[str],
        subject: str,
        html: str | None = None,
        text: str | None = None,
        inline_images: Sequence[InlineImage] | None = None,
    ) -> None:
        """Validate inputs, connect via STARTTLS, authenticate, and send an email."""
        recipients, cleaned_subject, cleaned_html, cleaned_text = _validate_message_inputs(
            to=to,
            subject=subject,
            html=html,
            text=text,
        )
        validated_images = _validate_inline_images(inline_images, has_html=cleaned_html is not None)
        config = self._resolve_config()
        message = _build_message(
            config=config,
            recipients=recipients,
            subject=cleaned_subject,
            html=cleaned_html,
            text=cleaned_text,
            inline_images=validated_images,
        )

        smtp_cls = smtplib.SMTP if self._smtp_factory is None else self._smtp_factory
        tls_context = ssl.create_default_context()

        try:
            with smtp_cls(config.host, config.port, timeout=config.timeout) as server:
                server.ehlo()
                server.starttls(context=tls_context)
                server.ehlo()
                server.login(config.username, config.password)
                server.send_message(message)
        except smtplib.SMTPAuthenticationError as exc:
            logger.error(
                "SMTP authentication failed for host=%s port=%s user=%s recipients=%d",
                config.host,
                config.port,
                config.username,
                len(recipients),
            )
            raise EmailDeliveryError(
                "SMTP authentication failed. Check SMTP_USER and SMTP_PASS."
            ) from exc
        except (smtplib.SMTPException, OSError) as exc:
            safe_detail = _sanitize_secret(str(exc), config.password)
            logger.error(
                "SMTP delivery failed for host=%s port=%s recipients=%d error=%s",
                config.host,
                config.port,
                len(recipients),
                safe_detail,
            )
            raise EmailDeliveryError(
                f"Failed to send email via {config.host}:{config.port}: {safe_detail}"
            ) from exc

        logger.info(
            "Email sent successfully via %s:%s to %d recipient(s)",
            config.host,
            config.port,
            len(recipients),
        )


def send_email(
    to: str | Sequence[str],
    subject: str,
    html: str | None = None,
    text: str | None = None,
    inline_images: Sequence[InlineImage] | None = None,
) -> None:
    """Send an email using SMTP configuration from environment variables."""
    EmailService().send_email(
        to=to,
        subject=subject,
        html=html,
        text=text,
        inline_images=inline_images,
    )
