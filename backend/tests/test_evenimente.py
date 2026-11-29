from datetime import datetime, timedelta
from typing import Any

import backend.api.index as api_index
from backend.application.evenimente.service import EvenimentService
from backend.domain.eveniment import Eveniment
from backend.domain.user import User
from werkzeug.security import generate_password_hash


class MockEvenimentRepository:
    def __init__(self) -> None:
        self.saved: list[Eveniment] = []

    def save(self, eveniment: Eveniment) -> Eveniment:
        eveniment.id = len(self.saved) + 1
        self.saved.append(eveniment)
        return eveniment


def _valid_payload() -> dict[str, Any]:
    future_dt = (datetime.now() + timedelta(days=7)).isoformat()
    return {
        "titlu": "Hackathon UniConnect",
        "descriere": "Competiție de programare pentru studenți.",
        "categorie": "IT",
        "data_ora": future_dt,
        "loc": "Cluj-Napoca, FSEGA",
        "locuri": 150,
    }


def test_create_eveniment_success_and_ignores_spoofed_ids() -> None:
    repo = MockEvenimentRepository()
    service = EvenimentService(repo, creator_id=10, organizatie_id=25)

    payload = _valid_payload()
    payload["organizatie_id"] = 999
    payload["creator_id"] = 888
    payload["status"] = "inactiv"

    result = service.create_eveniment(payload)
    assert result["code"] == 201
    ev = result["eveniment"]
    assert ev["id"] == 1
    assert ev["organizatie_id"] == 25
    assert ev["creator_id"] == 10
    assert ev["status"] == "activ"
    assert ev["locuri"] == 150
    assert ev["numar_locuri"] == 150


def test_create_eveniment_validation_errors() -> None:
    repo = MockEvenimentRepository()
    service = EvenimentService(repo, creator_id=1, organizatie_id=1)

    past_dt = (datetime.now() - timedelta(days=1)).isoformat()
    invalid_payload: dict[str, Any] = {
        "titlu": "",
        "descriere": "x" * 2001,
        "categorie": "categorie_inexistenta",
        "data_ora": past_dt,
        "loc": "   ",
        "numar_locuri": 10001,
    }

    result = service.create_eveniment(invalid_payload)
    assert result["code"] == 400
    errors = result["errors"]
    assert "titlu" in errors
    assert "descriere" in errors
    assert "categorie" in errors
    assert "data_ora" in errors
    assert "loc" in errors
    assert "numar_locuri" in errors


def test_api_evenimente_requires_organizator_role(monkeypatch: Any) -> None:
    app = api_index.app
    app.config["TESTING"] = True

    participant = User(
        id=2,
        email="student@ubbcluj.ro",
        password_hash=generate_password_hash("Parola123!"),
        first_name="Ion",
        last_name="Pop",
        role="participant",
        status="activ",
    )
    organizator = User(
        id=3,
        email="org@ubbcluj.ro",
        password_hash=generate_password_hash("Parola123!"),
        first_name="Ana",
        last_name="Org",
        role="organizator",
        status="activ",
    )
    users_by_id = {2: participant, 3: organizator}
    users_by_email = {participant.email: participant, organizator.email: organizator}

    class FakeUserRepo:
        def __init__(self, _db: Any = None) -> None:
            pass

        def get_by_id(self, uid: int) -> User | None:
            return users_by_id.get(int(uid))

        def get_by_email(self, email: str) -> User | None:
            return users_by_email.get(email)

    monkeypatch.setattr("backend.api.index.UserRepository", FakeUserRepo)
    monkeypatch.setattr("backend.server.routes.auth.UserRepository", FakeUserRepo)
    monkeypatch.setattr(api_index, "supabase_client", None, raising=False)
    monkeypatch.setattr(api_index, "supabase", None, raising=False)

    client = app.test_client()

    # 1. Neautentificat -> 401
    res_unauth = client.post("/api/evenimente", json=_valid_payload())
    assert res_unauth.status_code == 401

    # 2. Autentificat ca participant -> 403
    client.post(
        "/api/auth/login",
        json={"email": "student@ubbcluj.ro", "password": "Parola123!"},
    )
    res_forbidden = client.post("/api/evenimente", json=_valid_payload())
    assert res_forbidden.status_code == 403
    client.post("/api/auth/logout")

    # 3. Autentificat ca organizator -> 201
    client.post(
        "/api/auth/login",
        json={"email": "org@ubbcluj.ro", "password": "Parola123!"},
    )
    payload = _valid_payload()
    payload["creator_id"] = 999
    payload["organizatie_id"] = 999
    res_ok = client.post("/api/evenimente", json=payload)
    assert res_ok.status_code == 201
    data = res_ok.get_json()
    assert data["id"] is not None
    assert data["creator_id"] == 3
    assert data["organizatie_id"] == 3
    assert data["status"] == "activ"


def test_get_eveniment_by_id_calculates_locuri_ramase_only_from_activa() -> None:
    from backend.infrastructure.evenimente_repository import EvenimentRepository

    repo = EvenimentRepository(supabase_client=None)
    ev = Eveniment(
        id=1,
        titlu="Hackathon UniConnect",
        descriere="Competiție de programare pentru studenți.",
        categorie="tehnologie",
        data_ora="2026-12-01T18:00:00+02:00",
        loc="Cluj-Napoca, FSEGA",
        numar_locuri=10,
        organizatie_id=3,
        creator_id=3,
        poza="https://example.com/cover.webp",
    )
    repo.save(ev)

    # Adăugăm înscrieri cu diverse statusuri: doar cele cu status "activa" scad locurile rămase
    repo.add_inscriere({"id": 101, "event_id": 1, "user_id": 2, "status": "activa"})
    repo.add_inscriere({"id": 102, "event_id": 1, "user_id": 4, "status": "activa"})
    repo.add_inscriere({"id": 103, "event_id": 1, "user_id": 5, "status": "anulata"})
    repo.add_inscriere({"id": 104, "event_id": 1, "user_id": 6, "status": "inactiva"})

    service = EvenimentService(eveniment_repository=repo)

    # Vizitator / utilizator neînscris
    res_guest = service.get_eveniment_by_id(1)
    assert res_guest["code"] == 200
    data_guest = res_guest["eveniment"]
    assert data_guest["titlu"] == "Hackathon UniConnect"
    assert data_guest["locuri_ramase"] == 8
    assert data_guest["este_inscris"] is False
    assert data_guest["bilet_id"] is None

    # Utilizator deja înscris cu status activa (user_id=2)
    res_enrolled = service.get_eveniment_by_id(1, user_id=2)
    assert res_enrolled["code"] == 200
    assert res_enrolled["eveniment"]["este_inscris"] is True
    assert res_enrolled["eveniment"]["bilet_id"] == 101

    # Utilizator cu înscriere anulată (user_id=5) nu este considerat înscris activ
    res_cancelled = service.get_eveniment_by_id(1, user_id=5)
    assert res_cancelled["code"] == 200
    assert res_cancelled["eveniment"]["este_inscris"] is False
    assert res_cancelled["eveniment"]["bilet_id"] is None


def test_get_eveniment_by_id_nonexistent_returns_404(monkeypatch: Any) -> None:
    from backend.infrastructure.evenimente_repository import EvenimentRepository

    app = api_index.app
    app.config["TESTING"] = True

    repo = EvenimentRepository(supabase_client=None)
    ev = Eveniment(
        id=1,
        titlu="Workshop Python",
        descriere="Introducere în Flask.",
        categorie="workshop",
        data_ora="2026-12-10T14:00:00+02:00",
        loc="FSEGA, Sala 101",
        numar_locuri=30,
        organizatie_id=3,
        creator_id=3,
    )
    repo.save(ev)
    repo.add_inscriere({"id": 201, "event_id": 1, "user_id": 2, "status": "activa"})
    repo.add_inscriere({"id": 202, "event_id": 1, "user_id": 3, "status": "anulata"})

    monkeypatch.setattr(
        "backend.server.routes.evenimente.EvenimentRepository", lambda _db=None: repo
    )
    monkeypatch.setattr(api_index, "supabase_client", None, raising=False)
    monkeypatch.setattr(api_index, "supabase", None, raising=False)

    client = app.test_client()

    # ID existent -> 200 și locuri_ramase = 29 (doar înscrierea activa este numărată)
    res_ok = client.get("/api/evenimente/1")
    assert res_ok.status_code == 200
    body = res_ok.get_json()
    assert body["id"] == 1
    assert body["titlu"] == "Workshop Python"
    assert body["locuri_ramase"] == 29

    # ID inexistent -> 404
    res_not_found = client.get("/api/evenimente/9999")
    assert res_not_found.status_code == 404
    assert "error" in res_not_found.get_json()

    res_not_found_en = client.get("/api/events/9999")
    assert res_not_found_en.status_code == 404
    assert "error" in res_not_found_en.get_json()

    res_invalid_id = client.get("/api/evenimente/inexistent")
    assert res_invalid_id.status_code == 404


def test_categorii_evenimente_list_and_validation() -> None:
    from backend.application.evenimente.validator import (
        CATEGORII_PRINCIPALE,
        EvenimentValidator,
    )

    assert CATEGORII_PRINCIPALE == [
        "sport",
        "IT",
        "cultură",
        "petreceri",
        "voluntariat",
        "educație",
        "altele",
    ]

    for cat in CATEGORII_PRINCIPALE:
        payload = _valid_payload()
        payload["categorie"] = cat
        assert EvenimentValidator.validate(payload) == {}

    for invalid_cat in ("workshop", "concert", "career", "tech", "academic"):
        payload = _valid_payload()
        payload["categorie"] = invalid_cat
        assert "categorie" in EvenimentValidator.validate(payload)

    app = api_index.app
    app.config["TESTING"] = True
    client = app.test_client()
    res = client.get("/api/categorii")
    assert res.status_code == 200
    assert res.get_json() == CATEGORII_PRINCIPALE


def test_repository_maps_eveniment_to_events_table_columns() -> None:
    from backend.infrastructure.evenimente_repository import EvenimentRepository

    ev = Eveniment(
        id=None,
        titlu="Hackathon UniConnect",
        descriere="Competiție de programare pentru studenți.",
        categorie="IT",
        data_ora="2026-12-01T18:00:00+02:00",
        loc="Cluj-Napoca, FSEGA",
        numar_locuri=150,
        organizatie_id=3,
        creator_id=3,
        poza="https://example.com/cover.webp",
    )

    assert EvenimentRepository.TABLE == "events"
    assert EvenimentRepository.to_row(ev) == {
        "title": "Hackathon UniConnect",
        "description": "Competiție de programare pentru studenți.",
        "category": "IT",
        "start_time": "2026-12-01T18:00:00+02:00",
        "location": "Cluj-Napoca, FSEGA",
        "capacity": 150,
        "organizer_id": 3,
        "status": "activ",
        "image_url": "https://example.com/cover.webp",
    }


# ---------- Anulare eveniment ----------


def _viitor() -> str:
    return (datetime.now() + timedelta(days=7)).isoformat()


def _trecut() -> str:
    return (datetime.now() - timedelta(days=1)).isoformat()


def _eveniment(data_ora: str, status: str = "activ", creator_id: int = 3) -> Eveniment:
    return Eveniment(
        id=None,
        titlu="Concert de toamnă",
        descriere="Concert organizat de studenți.",
        categorie="cultură",
        data_ora=data_ora,
        loc="Cluj-Napoca",
        numar_locuri=50,
        organizatie_id=creator_id,
        creator_id=creator_id,
        status=status,
    )


def _repo(*evenimente: Eveniment) -> Any:
    from backend.infrastructure.evenimente_repository import EvenimentRepository

    repo = EvenimentRepository(supabase_client=None)
    for ev in evenimente:
        repo.save(ev)
    return repo


def test_anuleaza_eveniment_de_catre_creator() -> None:
    repo = _repo(_eveniment(_viitor()))
    service = EvenimentService(repo)

    result = service.anuleaza_eveniment(1, user_id=3, user_role="organizator")

    assert result["code"] == 200
    assert result["eveniment"]["status"] == "anulat"
    stored = repo.get_by_id(1)
    assert stored is not None and stored.status == "anulat"


def test_anuleaza_eveniment_de_catre_admin() -> None:
    repo = _repo(_eveniment(_viitor(), creator_id=3))

    result = EvenimentService(repo).anuleaza_eveniment(1, user_id=99, user_role="admin")

    assert result["code"] == 200
    assert result["eveniment"]["status"] == "anulat"


def test_anuleaza_eveniment_refuzat_pentru_alt_utilizator() -> None:
    repo = _repo(_eveniment(_viitor(), creator_id=3))
    service = EvenimentService(repo)

    for user_id, role in ((4, "organizator"), (2, "participant"), (None, None)):
        result = service.anuleaza_eveniment(1, user_id=user_id, user_role=role)
        assert result["code"] == 403

    stored = repo.get_by_id(1)
    assert stored is not None and stored.status == "activ"


def test_anuleaza_eveniment_trecut_sau_deja_anulat_este_refuzat() -> None:
    repo = _repo(_eveniment(_trecut()), _eveniment(_viitor(), status="anulat"))
    service = EvenimentService(repo)

    trecut = service.anuleaza_eveniment(1, user_id=3, user_role="organizator")
    deja_anulat = service.anuleaza_eveniment(2, user_id=3, user_role="organizator")

    assert trecut["code"] == 409
    assert deja_anulat["code"] == 409


def test_anuleaza_eveniment_inexistent_returns_404() -> None:
    service = EvenimentService(_repo(_eveniment(_viitor())))

    for event_id in (999, 0, -1, "abc", True):
        result = service.anuleaza_eveniment(event_id, user_id=3, user_role="admin")
        assert result["code"] == 404


def test_list_evenimente_exclude_evenimentele_anulate() -> None:
    repo = _repo(_eveniment(_viitor()), _eveniment(_viitor(), status="anulat"))

    rezultat = EvenimentService(repo).list_evenimente()

    assert [e["id"] for e in rezultat] == [1]


def test_detalii_eveniment_anulat_raman_accesibile() -> None:
    repo = _repo(_eveniment(_viitor(), status="anulat"))

    result = EvenimentService(repo).get_eveniment_by_id(1)

    assert result["code"] == 200
    assert result["eveniment"]["status"] == "anulat"


def _client_cu_utilizatori(monkeypatch: Any, repo: Any) -> Any:
    app = api_index.app
    app.config["TESTING"] = True

    def _user(uid: int, email: str, role: str) -> User:
        return User(
            id=uid,
            email=email,
            password_hash=generate_password_hash("Parola123!"),
            first_name="Test",
            last_name=role.capitalize(),
            role=role,
            status="activ",
        )

    users = [
        _user(2, "student@ubbcluj.ro", "participant"),
        _user(3, "org@ubbcluj.ro", "organizator"),
        _user(4, "alt.org@ubbcluj.ro", "organizator"),
        _user(5, "admin@ubbcluj.ro", "admin"),
    ]
    users_by_id = {u.id: u for u in users}
    users_by_email = {u.email: u for u in users}

    class FakeUserRepo:
        def __init__(self, _db: Any = None) -> None:
            pass

        def get_by_id(self, uid: int) -> User | None:
            return users_by_id.get(int(uid))

        def get_by_email(self, email: str) -> User | None:
            return users_by_email.get(email)

    monkeypatch.setattr("backend.api.index.UserRepository", FakeUserRepo)
    monkeypatch.setattr("backend.server.routes.auth.UserRepository", FakeUserRepo)
    monkeypatch.setattr(
        "backend.server.routes.evenimente.EvenimentRepository", lambda _db=None: repo
    )
    monkeypatch.setattr(api_index, "supabase_client", None, raising=False)
    monkeypatch.setattr(api_index, "supabase", None, raising=False)
    return app.test_client()


def _login(client: Any, email: str) -> None:
    client.post("/api/auth/login", json={"email": email, "password": "Parola123!"})


def test_api_anulare_eveniment_permisiuni(monkeypatch: Any) -> None:
    repo = _repo(_eveniment(_viitor(), creator_id=3), _eveniment(_trecut(), creator_id=3))
    client = _client_cu_utilizatori(monkeypatch, repo)

    # 1. Neautentificat -> 401
    assert client.post("/api/evenimente/1/anulare").status_code == 401

    # 2. Participant -> 403
    _login(client, "student@ubbcluj.ro")
    assert client.post("/api/evenimente/1/anulare").status_code == 403
    client.post("/api/auth/logout")

    # 3. Alt organizator -> 403, evenimentul rămâne activ
    _login(client, "alt.org@ubbcluj.ro")
    assert client.post("/api/evenimente/1/anulare").status_code == 403
    client.post("/api/auth/logout")
    stored = repo.get_by_id(1)
    assert stored is not None and stored.status == "activ"

    # 4. Creatorul -> 200 și status "anulat"
    _login(client, "org@ubbcluj.ro")
    res_ok = client.post("/api/evenimente/1/anulare")
    assert res_ok.status_code == 200
    assert res_ok.get_json()["status"] == "anulat"

    # 5. A doua anulare -> 409; eveniment trecut -> 409; inexistent -> 404
    assert client.post("/api/evenimente/1/anulare").status_code == 409
    assert client.post("/api/evenimente/2/anulare").status_code == 409
    assert client.post("/api/evenimente/9999/anulare").status_code == 404


def test_api_anulare_eveniment_de_catre_admin(monkeypatch: Any) -> None:
    repo = _repo(_eveniment(_viitor(), creator_id=3))
    client = _client_cu_utilizatori(monkeypatch, repo)

    _login(client, "admin@ubbcluj.ro")
    res = client.post("/api/evenimente/1/anulare")

    assert res.status_code == 200
    assert res.get_json()["status"] == "anulat"


def test_api_eveniment_anulat_nu_apare_in_lista_dar_are_pagina(monkeypatch: Any) -> None:
    repo = _repo(_eveniment(_viitor(), creator_id=3), _eveniment(_viitor(), creator_id=3))
    client = _client_cu_utilizatori(monkeypatch, repo)

    _login(client, "org@ubbcluj.ro")
    assert client.post("/api/evenimente/1/anulare").status_code == 200

    lista = client.get("/api/evenimente").get_json()
    assert [e["id"] for e in lista] == [2]

    detalii = client.get("/api/evenimente/1")
    assert detalii.status_code == 200
    assert detalii.get_json()["status"] == "anulat"
