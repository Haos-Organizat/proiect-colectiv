"""KAN-75 (#57) Account email confirmation tests."""

import re
from datetime import UTC, datetime, timedelta
from typing import Any

from backend.application.auth.service import AuthService, hash_verification_token
from backend.domain.user import User
from backend.infrastructure.email_service import EmailDeliveryError
from backend.infrastructure.email_verification_repository import EmailVerificationRepository
from backend.server.routes.auth import auth_bp
from flask import Flask, jsonify
from flask_login import LoginManager
from werkzeug.security import generate_password_hash


class InMemoryUserRepo:
    def __init__(self) -> None:
        self.users: dict[str, User] = {}

    def get_by_email(self, email: str) -> User | None:
        return self.users.get((email or "").strip().lower())

    def get_by_id(self, user_id: Any) -> User | None:
        for u in self.users.values():
            if u.id is not None and int(u.id) == int(user_id):
                return u
        return None

    def save(self, user: User) -> User:
        if user.id is None:
            user.id = len(self.users) + 1
        self.users[user.email.strip().lower()] = user
        return user

    def mark_email_verified(self, user_id: int) -> User | None:
        user = self.get_by_id(user_id)
        if user is None:
            return None
        user.email_verified = True
        user.email_verified_at = datetime.now(UTC)
        return user


def _extract_token(email_payload: dict[str, Any]) -> str:
    match = re.search(r"/verify-email\?token=([A-Za-z0-9\-_]+)", email_payload["text"])
    assert match is not None
    return match.group(1)


def _setup_app(
    monkeypatch: Any,
) -> tuple[
    Any, InMemoryUserRepo, EmailVerificationRepository, list[dict[str, Any]], dict[str, datetime]
]:
    user_repo = InMemoryUserRepo()
    verify_repo = EmailVerificationRepository()
    sent: list[dict[str, Any]] = []
    clock = {"now": datetime(2026, 12, 21, 12, 0, tzinfo=UTC)}

    def make_service() -> AuthService:
        return AuthService(
            user_repo,
            verification_repository=verify_repo,
            email_sender=lambda **kwargs: sent.append(kwargs),
            now_provider=lambda: clock["now"],
        )

    app = Flask(__name__)
    app.secret_key = "test-secret"
    app.config["TESTING"] = True
    login_manager = LoginManager()
    login_manager.init_app(app)

    @login_manager.unauthorized_handler
    def unauthorized() -> tuple[Any, int]:
        return jsonify({"error": "Neautentificat"}), 401

    @login_manager.user_loader
    def load_user(user_id: str) -> User | None:
        user = user_repo.get_by_id(user_id)
        if user is None or not user.is_active or not user.email_verified:
            return None
        return user

    monkeypatch.setattr("backend.server.routes.auth._auth_service", make_service)
    app.register_blueprint(auth_bp)
    return app.test_client(), user_repo, verify_repo, sent, clock


def _register_payload(email: str = "nou@stud.ubbcluj.ro") -> dict[str, str]:
    return {
        "first_name": "Ana",
        "last_name": "Pop",
        "email": email,
        "password": "Password123",
        "confirm_password": "Password123",
    }


def test_register_requires_verification_blocks_login_and_confirms_once(monkeypatch: Any) -> None:
    client, user_repo, verify_repo, sent, _clock = _setup_app(monkeypatch)

    # 1. Register creates unverified user, hashes token in DB, sends confirmation email
    reg = client.post("/api/auth/register", json=_register_payload())
    assert reg.status_code == 201
    reg_body = reg.get_json()
    assert reg_body["email_verified"] is False
    assert reg_body["requires_email_verification"] is True
    assert reg_body["email_sent"] is True
    assert len(sent) == 1

    raw_token = _extract_token(sent[0])
    assert verify_repo.get_by_hash(raw_token) is None
    stored = verify_repo.get_by_hash(hash_verification_token(raw_token))
    assert stored is not None and stored["used_at"] is None
    assert client.get("/api/auth/me").status_code == 401

    # 2. Login blocked before confirmation
    login_blocked = client.post(
        "/api/auth/login",
        json={"email": "nou@stud.ubbcluj.ro", "password": "Password123"},
    )
    assert login_blocked.status_code == 403
    assert login_blocked.get_json()["error"]["code"] == "email_not_verified"

    # 3. Valid token confirms account and logs user in automatically
    verify = client.post("/api/auth/verify-email", json={"token": raw_token})
    assert verify.status_code == 200
    assert verify.get_json()["user"]["email_verified"] is True
    assert verify.get_json()["message"] == "Email confirmed. Welcome!"
    assert client.get("/api/auth/me").status_code == 200

    saved_user = user_repo.get_by_email("nou@stud.ubbcluj.ro")
    assert saved_user is not None and saved_user.email_verified is True

    # 4. Reusing same token after logout returns 409 token_used and does NOT log in
    client.post("/api/auth/logout")
    reused = client.post("/api/auth/verify-email", json={"token": raw_token})
    assert reused.status_code == 409
    assert reused.get_json()["error"]["code"] == "token_used"
    assert client.get("/api/auth/me").status_code == 401

    # 5. Confirmed user can now log in normally
    login_ok = client.post(
        "/api/auth/login",
        json={"email": "nou@stud.ubbcluj.ro", "password": "Password123"},
    )
    assert login_ok.status_code == 200


def test_legacy_verified_account_can_still_log_in(monkeypatch: Any) -> None:
    client, user_repo, _verify_repo, _sent, _clock = _setup_app(monkeypatch)
    user_repo.save(
        User(
            id=1,
            email="vechi@stud.ubbcluj.ro",
            password_hash=generate_password_hash("Password123"),
            first_name="Ion",
            last_name="Vechi",
            status="activ",
        )
    )

    res = client.post(
        "/api/auth/login",
        json={"email": "vechi@stud.ubbcluj.ro", "password": "Password123"},
    )
    assert res.status_code == 200
    assert res.get_json()["email_verified"] is True


def test_expired_and_tampered_tokens_are_rejected(monkeypatch: Any) -> None:
    client, _user_repo, _verify_repo, sent, clock = _setup_app(monkeypatch)

    client.post("/api/auth/register", json=_register_payload("exp@stud.ubbcluj.ro"))
    raw_token = _extract_token(sent[0])

    # Tampered token -> 400
    bad = client.post("/api/auth/verify-email", json={"token": raw_token + "x"})
    assert bad.status_code == 400
    assert bad.get_json()["error"]["code"] == "token_invalid"

    # Expired token (> 24h) -> 410
    clock["now"] += timedelta(hours=24, seconds=1)
    expired = client.post("/api/auth/verify-email", json={"token": raw_token})
    assert expired.status_code == 410
    assert expired.get_json()["error"]["code"] == "token_expired"
    assert client.get("/api/auth/me").status_code == 401


def test_resend_rate_limit_and_already_verified(monkeypatch: Any) -> None:
    client, _user_repo, _verify_repo, sent, clock = _setup_app(monkeypatch)

    client.post("/api/auth/register", json=_register_payload("resend@stud.ubbcluj.ro"))
    assert len(sent) == 1

    # Immediate resend -> 429 rate_limited
    too_soon = client.post(
        "/api/auth/resend-verification", json={"email": "resend@stud.ubbcluj.ro"}
    )
    assert too_soon.status_code == 429
    assert too_soon.get_json()["error"]["code"] == "rate_limited"
    assert too_soon.get_json()["retry_after"] >= 1

    # After 60 seconds -> 200 with a fresh working token
    clock["now"] += timedelta(seconds=61)
    ok_resend = client.post(
        "/api/auth/resend-verification", json={"email": "resend@stud.ubbcluj.ro"}
    )
    assert ok_resend.status_code == 200
    assert len(sent) == 2

    # Confirm using new token
    new_token = _extract_token(sent[1])
    assert client.post("/api/auth/verify-email", json={"token": new_token}).status_code == 200

    # Resend after verification -> 409 already_verified
    already = client.post("/api/auth/resend-verification", json={"email": "resend@stud.ubbcluj.ro"})
    assert already.status_code == 409
    assert already.get_json()["error"]["code"] == "already_verified"


def test_smtp_failure_allows_immediate_retry_without_cooldown() -> None:
    user_repo = InMemoryUserRepo()
    verify_repo = EmailVerificationRepository()
    should_fail = {"value": True}
    sent: list[dict[str, Any]] = []

    def flaky_sender(**kwargs: Any) -> None:
        if should_fail["value"]:
            raise EmailDeliveryError("SMTP unavailable")
        sent.append(kwargs)

    now = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)
    service = AuthService(
        user_repo,
        verification_repository=verify_repo,
        email_sender=flaky_sender,
        now_provider=lambda: now,
    )

    from backend.application.auth.dto import RegisterDTO

    reg = service.register_user(
        RegisterDTO(
            email="retry@stud.ubbcluj.ro",
            password="Password123",
            confirm_password="Password123",
            first_name="Ana",
            last_name="Pop",
        ),
        base_url="http://localhost:5173",
    )
    assert reg["code"] == 201
    assert reg["email_sent"] is False
    # Token rolled back on SMTP failure so user is not blocked by 60s cooldown
    assert verify_repo.get_latest_by_user(reg["user"]["id"]) is None

    # Resend while SMTP still fails -> 502, still no cooldown token saved
    fail_resend = service.resend_verification_email(
        "retry@stud.ubbcluj.ro", base_url="http://localhost:5173"
    )
    assert fail_resend["code"] == 502
    assert fail_resend["error_code"] == "email_delivery_failed"
    assert verify_repo.get_latest_by_user(reg["user"]["id"]) is None

    # Once SMTP recovers, immediate retry succeeds at the exact same timestamp
    should_fail["value"] = False
    ok_resend = service.resend_verification_email(
        "retry@stud.ubbcluj.ro", base_url="http://localhost:5173"
    )
    assert ok_resend["code"] == 200
    assert ok_resend["email_sent"] is True
    assert len(sent) == 1


def test_verification_link_ignores_spoofed_origin_and_referer_headers(monkeypatch: Any) -> None:
    client, _user_repo, _verify_repo, sent, clock = _setup_app(monkeypatch)
    monkeypatch.delenv("APP_BASE_URL", raising=False)
    spoofed_headers = {
        "Origin": "https://evil.example",
        "Referer": "https://evil.example/steal",
    }

    reg = client.post(
        "/api/auth/register",
        json=_register_payload("safe@stud.ubbcluj.ro"),
        headers=spoofed_headers,
    )
    assert reg.status_code == 201
    assert len(sent) == 1
    assert "evil.example" not in sent[0]["text"]
    assert "evil.example" not in sent[0]["html"]
    assert "http://localhost/verify-email?token=" in sent[0]["text"]

    clock["now"] += timedelta(seconds=61)
    resend_fallback = client.post(
        "/api/auth/resend-verification",
        json={"email": "safe@stud.ubbcluj.ro"},
        headers=spoofed_headers,
    )
    assert resend_fallback.status_code == 200
    assert len(sent) == 2
    assert "evil.example" not in sent[1]["text"]
    assert "evil.example" not in sent[1]["html"]
    assert "http://localhost/verify-email?token=" in sent[1]["text"]

    monkeypatch.setenv("APP_BASE_URL", "https://uniconnect.example.com/")
    clock["now"] += timedelta(seconds=61)
    resend_env = client.post(
        "/api/auth/resend-verification",
        json={"email": "safe@stud.ubbcluj.ro"},
        headers=spoofed_headers,
    )
    assert resend_env.status_code == 200
    assert len(sent) == 3
    assert "evil.example" not in sent[2]["text"]
    assert "evil.example" not in sent[2]["html"]
    assert "https://uniconnect.example.com/verify-email?token=" in sent[2]["text"]
