from datetime import UTC, datetime, timedelta
from typing import Any

import backend.api.index as api_index
from backend.application.evenimente.service import EvenimentService
from backend.domain.eveniment import Eveniment
from backend.domain.user import User
from backend.infrastructure.evenimente_repository import EvenimentRepository
from werkzeug.security import generate_password_hash


def _future_iso() -> str:
    return (datetime.now(UTC) + timedelta(days=10)).isoformat()


def _make_repo(capacity: int = 10) -> EvenimentRepository:
    repo = EvenimentRepository(supabase_client=None)
    repo.save(
        Eveniment(
            id=None,
            titlu="Workshop UniConnect",
            descriere="Descriere de test suficient de lunga pentru eveniment.",
            categorie="IT",
            data_ora=_future_iso(),
            loc="FSEGA, Cluj-Napoca",
            numar_locuri=capacity,
            organizatie_id=99,
            creator_id=99,
            status="activ",
        )
    )
    return repo


def test_a_doua_inscriere_este_blocata_cu_mesajul_exact_fara_duplicat() -> None:
    repo = _make_repo(capacity=5)
    sent: list[dict[str, Any]] = []
    service = EvenimentService(repo, email_sender=lambda **kw: sent.append(kw))

    first = service.inscrie(1, user_id=2, user_email="ana@stud.ro", user_name="Ana Pop")
    assert first["code"] == 201
    assert len(repo.get_inscrieri_by_eveniment(1)) == 1
    assert len(sent) == 1

    second = service.inscrie(1, user_id=2, user_email="ana@stud.ro", user_name="Ana Pop")
    assert second == {"error": "Ești deja înscris", "code": 409}
    assert len(repo.get_inscrieri_by_eveniment(1)) == 1
    assert len(sent) == 1
    assert service.get_eveniment_by_id(1, user_id=2)["eveniment"]["locuri_ramase"] == 4


def test_inscriere_dubla_blocata_si_daca_biletul_este_deja_folosit() -> None:
    repo = _make_repo(capacity=5)
    repo.add_inscriere(
        {
            "id": 7,
            "event_id": 1,
            "user_id": 2,
            "code": "UC-USED-1111-AAAA",
            "status": "folosita",
            "purchased_at": datetime.now(UTC).isoformat(),
        }
    )
    service = EvenimentService(repo)

    res = service.inscrie(1, user_id=2)

    assert res == {"error": "Ești deja înscris", "code": 409}
    assert len(repo.get_inscrieri_by_eveniment(1)) == 1


def test_dupa_renuntare_inscrierea_veche_se_reactiveaza_fara_rand_nou() -> None:
    repo = _make_repo(capacity=2)
    sent: list[dict[str, Any]] = []
    service = EvenimentService(repo, email_sender=lambda **kw: sent.append(kw))

    first = service.inscrie(1, user_id=2, user_email="ana@stud.ro", user_name="Ana Pop")
    assert first["code"] == 201
    original_id = first["bilet"]["id"]
    original_code = first["bilet"]["cod"]

    # Simulăm #35 Renunțare la înscriere: biletul devine 'anulata', locul se eliberează.
    ticket_row = repo.get_inscrieri_by_eveniment(1)[0]
    ticket_row["status"] = "anulata"
    ticket_row["cancelled_at"] = datetime.now(UTC).isoformat()

    after_cancel = service.get_eveniment_by_id(1, user_id=2)["eveniment"]
    assert after_cancel["este_inscris"] is False
    assert after_cancel["locuri_ramase"] == 2

    # Re-înscriere: reactivează înscrierea veche (același id și cod, status='activa').
    reactivated = service.inscrie(1, user_id=2, user_email="ana@stud.ro", user_name="Ana Pop")
    assert reactivated["code"] == 201
    assert reactivated["bilet"]["id"] == original_id
    assert reactivated["bilet"]["cod"] == original_code
    assert reactivated["bilet"]["status"] == "activa"
    assert ticket_row["cancelled_at"] is None
    assert len(repo.get_inscrieri_by_eveniment(1)) == 1
    assert len(sent) == 2

    after_reactivate = service.get_eveniment_by_id(1, user_id=2)["eveniment"]
    assert after_reactivate["este_inscris"] is True
    assert after_reactivate["locuri_ramase"] == 1

    # O nouă încercare după reactivare este din nou blocată.
    duplicate = service.inscrie(1, user_id=2, user_email="ana@stud.ro", user_name="Ana Pop")
    assert duplicate == {"error": "Ești deja înscris", "code": 409}
    assert len(repo.get_inscrieri_by_eveniment(1)) == 1


def test_reactivare_refuzata_daca_evenimentul_a_ramas_fara_locuri() -> None:
    repo = _make_repo(capacity=1)
    service = EvenimentService(repo)

    first = service.inscrie(1, user_id=2)
    assert first["code"] == 201

    # User 2 renunță -> locul se eliberează; user 3 ocupă ultimul loc.
    ticket_u2 = repo.get_inscrieri_by_eveniment(1)[0]
    ticket_u2["status"] = "anulata"
    ticket_u2["cancelled_at"] = datetime.now(UTC).isoformat()

    assert service.inscrie(1, user_id=3)["code"] == 201

    # User 2 nu mai poate reactiva cât timp nu sunt locuri.
    retry = service.inscrie(1, user_id=2)
    assert retry == {"error": "Locuri epuizate.", "code": 409}
    assert ticket_u2["status"] == "anulata"


def test_ruta_inscriere_blocheaza_duplicatul_si_reactiveaza_dupa_renuntare(
    monkeypatch: Any,
) -> None:
    app = api_index.app
    app.config["TESTING"] = True

    student = User(
        id=2,
        email="student31@ubbcluj.ro",
        password_hash=generate_password_hash("Parola123!"),
        first_name="Ana",
        last_name="Test",
        role="participant",
        status="activ",
    )

    class FakeUserRepo:
        def __init__(self, _db: Any = None) -> None:
            pass

        def get_by_id(self, uid: int) -> User | None:
            return student if int(uid) == 2 else None

        def get_by_email(self, email: str) -> User | None:
            return student if email == student.email else None

    repo = _make_repo(capacity=5)
    monkeypatch.setattr("backend.api.index.UserRepository", FakeUserRepo)
    monkeypatch.setattr("backend.server.routes.auth.UserRepository", FakeUserRepo)
    monkeypatch.setattr(
        "backend.server.routes.evenimente.EvenimentRepository", lambda _db=None: repo
    )
    monkeypatch.setattr("backend.application.evenimente.service.send_email", lambda **_kw: None)
    monkeypatch.setattr(api_index, "supabase_client", None, raising=False)
    monkeypatch.setattr(api_index, "supabase", None, raising=False)

    client = app.test_client()
    client.post(
        "/api/auth/login",
        json={"email": "student31@ubbcluj.ro", "password": "Parola123!"},
    )

    # 1. Prima înscriere reușește
    r1 = client.post("/api/evenimente/1/inscriere")
    assert r1.status_code == 201
    b1 = r1.get_json()

    # 2. A doua înscriere e blocată cu mesajul exact
    r2 = client.post("/api/evenimente/1/inscriere")
    assert r2.status_code == 409
    assert r2.get_json() == {"error": "Ești deja înscris"}

    # 3. După renunțare (#35), re-înscrierea reactivează biletul vechi
    repo.get_inscrieri_by_eveniment(1)[0]["status"] = "anulata"
    r3 = client.post("/api/evenimente/1/inscriere")
    assert r3.status_code == 201
    b3 = r3.get_json()
    assert b3["id"] == b1["id"]
    assert b3["cod"] == b1["cod"]
    assert b3["status"] == "activa"

    # 4. Încă o încercare după reactivare -> blocată din nou
    r4 = client.post("/api/evenimente/1/inscriere")
    assert r4.status_code == 409
    assert r4.get_json() == {"error": "Ești deja înscris"}
