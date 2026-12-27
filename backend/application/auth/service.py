import hashlib
import logging
import secrets
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from backend.application.auth.dto import RegisterDTO
from backend.application.auth.validator import AuthValidator
from backend.application.auth.verification_email import send_verification_email
from backend.domain.user import User
from backend.infrastructure.email_service import EmailError, send_email
from werkzeug.security import check_password_hash, generate_password_hash

logger = logging.getLogger(__name__)

VERIFICATION_TOKEN_TTL = timedelta(hours=24)
RESEND_COOLDOWN_SECONDS = 60

MESSAGE_CONFIRMATION_SENT = "We sent you a confirmation email. Check your inbox."
MESSAGE_EMAIL_SEND_FAILED = "We could not send the confirmation email. Please try again."
MESSAGE_EMAIL_NOT_VERIFIED = "Please confirm your email address before logging in."
MESSAGE_TOKEN_INVALID = "This confirmation link is invalid."
MESSAGE_TOKEN_USED = "This confirmation link has already been used. Please log in."
MESSAGE_TOKEN_EXPIRED = "This confirmation link has expired. Request a new one from the login page."
MESSAGE_EMAIL_CONFIRMED = "Email confirmed. Welcome!"
MESSAGE_ALREADY_VERIFIED = "This email is already confirmed. You can log in."
MESSAGE_RESEND_GENERIC = (
    "If an unconfirmed account exists for this email, we sent a confirmation link."
)


def hash_verification_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _parse_utc(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value.astimezone(UTC) if value.tzinfo is not None else value.replace(tzinfo=UTC)
    if not isinstance(value, str) or not value.strip():
        return None
    raw = value.strip()
    if raw.endswith(("Z", "z")):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError:
        return None
    return dt.astimezone(UTC) if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


class AuthService:
    def __init__(
        self,
        user_repository: Any,
        verification_repository: Any = None,
        email_sender: Callable[..., None] | None = None,
        now_provider: Callable[[], datetime] | None = None,
    ) -> None:
        self.user_repository: Any = user_repository
        self.verification_repository: Any = verification_repository
        self.email_sender: Callable[..., None] | None = email_sender
        self.now_provider: Callable[[], datetime] | None = now_provider

    def _now(self) -> datetime:
        if self.now_provider is not None:
            current = self.now_provider()
            return (
                current.astimezone(UTC)
                if current.tzinfo is not None
                else current.replace(tzinfo=UTC)
            )
        return datetime.now(UTC)

    def _issue_and_send_verification(self, user: User, base_url: str) -> tuple[bool, str | None]:
        if self.verification_repository is None or user.id is None:
            return False, MESSAGE_EMAIL_SEND_FAILED

        now = self._now()
        raw_token = secrets.token_urlsafe(32)
        token_hash = hash_verification_token(raw_token)
        token_row = self.verification_repository.create_token(
            user_id=int(user.id),
            token_hash=token_hash,
            expires_at=now + VERIFICATION_TOKEN_TTL,
            created_at=now,
        )

        clean_base = (base_url or "").strip().rstrip("/")
        verify_url = f"{clean_base}/verify-email?token={raw_token}"

        try:
            send_verification_email(
                to_email=user.email,
                first_name=user.first_name,
                verify_url=verify_url,
                email_sender=self.email_sender or send_email,
            )
        except EmailError as exc:
            logger.warning("Failed to send verification email to=%s: %s", user.email, exc)
            delete_fn = getattr(self.verification_repository, "delete_token", None)
            if callable(delete_fn) and isinstance(token_row, dict):
                delete_fn(token_row.get("id"))
            return False, MESSAGE_EMAIL_SEND_FAILED

        return True, None

    def register_user(self, dto: RegisterDTO, base_url: str = "") -> dict[str, Any]:
        errors = AuthValidator.validate_register(dto)
        if errors:
            return {"errors": errors, "code": 400}

        existing_user: Any = self.user_repository.get_by_email(dto.email)
        if existing_user:
            return {"errors": {"email": "Acest email este deja înregistrat."}, "code": 409}

        pwd_hash: str = generate_password_hash(dto.password)

        new_user: User = User(
            id=None,
            email=dto.email,
            password_hash=pwd_hash,
            first_name=dto.first_name.strip(),
            last_name=dto.last_name.strip(),
            birth_date=dto.birth_date,
            phone=dto.phone,
            role="participant",
            status="activ",
            email_verified=False,
        )

        # Salvăm prin repository în baza de date
        saved_user: User = self.user_repository.save(new_user)

        if self.verification_repository is not None:
            email_sent, email_error = self._issue_and_send_verification(saved_user, base_url)
            return {
                "user": saved_user.to_dict(),
                "requires_email_verification": True,
                "email_sent": email_sent,
                "message": MESSAGE_CONFIRMATION_SENT if email_sent else email_error,
                "code": 201,
            }

        return {
            "user": saved_user.to_dict(),
            "requires_email_verification": True,
            "email_sent": False,
            "code": 201,
        }

    def authenticate_user(self, email: str, password: str) -> dict[str, Any]:
        # 1. Căutăm utilizatorul după email folosind repository-ul
        user = self.user_repository.get_by_email(email)

        # 2. Dacă utilizatorul nu există sau parola este greșită -> returnăm eroare 401
        if not user or not check_password_hash(user.password_hash, password):
            return {"error": "Email sau parolă greșite", "code": 401}

        # 3. Dacă contul este dezactivat -> returnăm eroare 403
        if not user.is_active:
            return {"error": "Contul tău a fost dezactivat.", "code": 403}

        # 4. Conturile noi trebuie confirmate pe email înainte de autentificare
        if not getattr(user, "email_verified", True):
            return {
                "error": MESSAGE_EMAIL_NOT_VERIFIED,
                "error_code": "email_not_verified",
                "code": 403,
            }

        # 5. Dacă totul este corect, returnăm utilizatorul
        return {"user": user, "code": 200}

    def verify_email_token(self, raw_token: str) -> dict[str, Any]:
        token = (raw_token or "").strip()
        if not token or self.verification_repository is None:
            return {
                "error": MESSAGE_TOKEN_INVALID,
                "error_code": "token_invalid",
                "code": 400,
            }

        token_hash = hash_verification_token(token)
        record = self.verification_repository.get_by_hash(token_hash)
        if record is None:
            return {
                "error": MESSAGE_TOKEN_INVALID,
                "error_code": "token_invalid",
                "code": 400,
            }

        if record.get("used_at") is not None:
            return {
                "error": MESSAGE_TOKEN_USED,
                "error_code": "token_used",
                "code": 409,
            }

        user = self.user_repository.get_by_id(record["user_id"])
        if user is None:
            return {
                "error": MESSAGE_TOKEN_INVALID,
                "error_code": "token_invalid",
                "code": 400,
            }

        if getattr(user, "email_verified", False):
            return {
                "error": MESSAGE_TOKEN_USED,
                "error_code": "token_used",
                "code": 409,
            }

        now = self._now()
        expires_dt = _parse_utc(record.get("expires_at"))
        if expires_dt is None or expires_dt <= now:
            return {
                "error": MESSAGE_TOKEN_EXPIRED,
                "error_code": "token_expired",
                "code": 410,
            }

        consumed = self.verification_repository.consume_token(token_hash, now)
        if consumed is None:
            return {
                "error": MESSAGE_TOKEN_USED,
                "error_code": "token_used",
                "code": 409,
            }

        mark_fn = getattr(self.user_repository, "mark_email_verified", None)
        if callable(mark_fn) and user.id is not None:
            verified_user = mark_fn(int(user.id)) or user
        else:
            user.email_verified = True
            verified_user = user

        if not verified_user.is_active:
            return {
                "error": "Contul tău a fost dezactivat.",
                "error_code": "account_deactivated",
                "code": 403,
            }

        return {
            "user": verified_user,
            "message": MESSAGE_EMAIL_CONFIRMED,
            "code": 200,
        }

    def resend_verification_email(self, email: str, base_url: str = "") -> dict[str, Any]:
        clean_email = (email or "").strip().lower()
        if not clean_email or "@" not in clean_email:
            return {"errors": {"email": "Adresa de email nu este validă."}, "code": 400}

        if self.verification_repository is None:
            return {
                "error": MESSAGE_EMAIL_SEND_FAILED,
                "error_code": "email_delivery_failed",
                "code": 502,
            }

        user = self.user_repository.get_by_email(clean_email)
        if user is None:
            return {
                "message": MESSAGE_RESEND_GENERIC,
                "email_sent": True,
                "code": 200,
            }

        if not user.is_active:
            return {
                "error": "Contul tău a fost dezactivat.",
                "error_code": "account_deactivated",
                "code": 403,
            }

        if getattr(user, "email_verified", True):
            return {
                "error": MESSAGE_ALREADY_VERIFIED,
                "error_code": "already_verified",
                "code": 409,
            }

        latest = self.verification_repository.get_latest_by_user(int(user.id))
        if latest is not None:
            created_dt = _parse_utc(latest.get("created_at"))
            if created_dt is not None:
                elapsed = (self._now() - created_dt).total_seconds()
                if elapsed < RESEND_COOLDOWN_SECONDS:
                    retry_after = max(1, int(RESEND_COOLDOWN_SECONDS - elapsed + 0.999))
                    return {
                        "error": (
                            f"Please wait {retry_after} seconds before requesting "
                            "another confirmation email."
                        ),
                        "error_code": "rate_limited",
                        "retry_after": retry_after,
                        "code": 429,
                    }

        email_sent, email_error = self._issue_and_send_verification(user, base_url)
        if not email_sent:
            return {
                "error": email_error or MESSAGE_EMAIL_SEND_FAILED,
                "error_code": "email_delivery_failed",
                "code": 502,
            }

        return {
            "message": MESSAGE_CONFIRMATION_SENT,
            "email_sent": True,
            "code": 200,
        }
