"""Fixturi comune pentru testele HTTP: clienți autentificați cu rolurile aplicației.

Nu atinge baza de date: repository-ul de utilizatori este înlocuit cu unul în memorie.
"""

from collections.abc import Callable
from typing import Any

import backend.api.index as api_index
import pytest
from backend.domain.user import User
from flask.testing import FlaskClient
from http_support import (
    ADMIN_EMAIL,
    INACTIV_EMAIL,
    ORGANIZATOR_EMAIL,
    PARAMETRU_PAROLA,
    PARTICIPANT_EMAIL,
)
from werkzeug.security import generate_password_hash

# Hash ieftin: testele nu verifică puterea hash-ului, doar fluxul de autentificare.
_HASH_PAROLA = generate_password_hash(PARAMETRU_PAROLA, method="pbkdf2:sha256:1000")


def _user(uid: int, email: str, first_name: str, role: str, status: str = "activ") -> User:
    return User(
        id=uid,
        email=email,
        password_hash=_HASH_PAROLA,
        first_name=first_name,
        last_name="Test",
        role=role,
        status=status,
    )


@pytest.fixture
def utilizatori_test() -> dict[str, User]:
    return {
        ADMIN_EMAIL: _user(1, ADMIN_EMAIL, "Admin", "admin"),
        ORGANIZATOR_EMAIL: _user(2, ORGANIZATOR_EMAIL, "Org", "organizator"),
        PARTICIPANT_EMAIL: _user(3, PARTICIPANT_EMAIL, "Ana", "participant"),
        INACTIV_EMAIL: _user(4, INACTIV_EMAIL, "Inactiv", "participant", status="inactiv"),
    }


@pytest.fixture
def client_factory(
    monkeypatch: pytest.MonkeyPatch, utilizatori_test: dict[str, User]
) -> Callable[..., FlaskClient]:
    """Întoarce `make(email=None)`: un client Flask anonim sau logat prin /api/auth/login."""
    by_email = utilizatori_test
    by_id = {u.id: u for u in utilizatori_test.values()}

    class FakeUserRepo:
        def __init__(self, _db: Any = None) -> None:
            pass

        def get_by_id(self, uid: Any) -> User | None:
            return by_id.get(int(uid))

        def get_by_email(self, email: str) -> User | None:
            return by_email.get(email)

    monkeypatch.setattr("backend.api.index.UserRepository", FakeUserRepo)
    monkeypatch.setattr("backend.server.routes.auth.UserRepository", FakeUserRepo)
    monkeypatch.setattr(api_index, "supabase_client", None, raising=False)
    monkeypatch.setattr(api_index, "supabase", None, raising=False)
    api_index.app.config["TESTING"] = True

    def make(email: str | None = None, password: str = PARAMETRU_PAROLA) -> FlaskClient:
        client = api_index.app.test_client()
        if email is not None:
            res = client.post("/api/auth/login", json={"email": email, "password": password})
            assert res.status_code == 200, res.get_data(as_text=True)
        return client

    return make
