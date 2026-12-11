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
    monkeypatch.setattr("backend.application.evenimente.service.send_email", lambda **_kwargs: None)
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


# ---------- Filtre după categorie și dată (#23 / KAN-37) ----------


def _ev_cu_detalii(
    titlu: str,
    categorie: str,
    data_ora: str,
    loc: str = "Cluj-Napoca",
    status: str = "activ",
) -> Eveniment:
    return Eveniment(
        id=None,
        titlu=titlu,
        descriere="Descriere eveniment pentru testare filtre.",
        categorie=categorie,
        data_ora=data_ora,
        loc=loc,
        numar_locuri=100,
        organizatie_id=3,
        creator_id=3,
        status=status,
    )


def test_list_evenimente_filtru_perioada_azi_saptamana_luna_oricand() -> None:
    from datetime import timezone

    bucharest_tz = timezone(timedelta(hours=2))
    # Miercuri, 11 noiembrie 2026 (Luni = 9 nov, Duminică = 15 nov)
    ref_wednesday = datetime(2026, 11, 11, 14, 0, tzinfo=bucharest_tz)

    repo = _repo(
        _ev_cu_detalii("Luna trecută", "sport", "2026-10-31T18:00:00+02:00"),
        _ev_cu_detalii("Început de lună", "sport", "2026-11-01T10:00:00+02:00"),
        _ev_cu_detalii("Duminica trecută", "IT", "2026-11-08T18:00:00+02:00"),
        _ev_cu_detalii("Luni săptămâna asta", "IT", "2026-11-09T09:00:00+02:00"),
        _ev_cu_detalii("Azi seara", "cultură", "2026-11-11T20:00:00+02:00"),
        # 22:30 UTC pe 11 nov înseamnă 00:30+02:00 pe 12 nov (joi, nu azi!)
        _ev_cu_detalii("Joi devreme (UTC)", "cultură", "2026-11-11T22:30:00Z"),
        _ev_cu_detalii("Duminică săptămâna asta", "petreceri", "2026-11-15T22:00:00+02:00"),
        _ev_cu_detalii("Luni săptămâna viitoare", "petreceri", "2026-11-16T12:00:00+02:00"),
        _ev_cu_detalii("Final de lună", "educație", "2026-11-30T19:00:00+02:00"),
        _ev_cu_detalii("Luna viitoare", "educație", "2026-12-01T10:00:00+02:00"),
        _ev_cu_detalii("Anul viitor aceeași lună", "altele", "2027-11-11T15:00:00+02:00"),
    )
    service = EvenimentService(repo)

    azi = service.list_evenimente(perioada="azi", now=ref_wednesday)
    assert isinstance(azi, list)
    assert [e["titlu"] for e in azi] == ["Azi seara"]

    saptamana = service.list_evenimente(perioada="săptămâna asta", now=ref_wednesday)
    assert isinstance(saptamana, list)
    assert [e["titlu"] for e in saptamana] == [
        "Luni săptămâna asta",
        "Azi seara",
        "Joi devreme (UTC)",
        "Duminică săptămâna asta",
    ]

    luna = service.list_evenimente(perioada="luna asta", now=ref_wednesday)
    assert isinstance(luna, list)
    assert [e["titlu"] for e in luna] == [
        "Început de lună",
        "Duminica trecută",
        "Luni săptămâna asta",
        "Azi seara",
        "Joi devreme (UTC)",
        "Duminică săptămâna asta",
        "Luni săptămâna viitoare",
        "Final de lună",
    ]

    oricand = service.list_evenimente(perioada="oricând", now=ref_wednesday)
    assert isinstance(oricand, list)
    assert len(oricand) == 11


def test_list_evenimente_saptamana_asta_pe_duminica_si_luni() -> None:
    from datetime import timezone

    bucharest_tz = timezone(timedelta(hours=2))
    repo = _repo(
        _ev_cu_detalii("Duminica anterioară", "sport", "2026-11-08T18:00:00+02:00"),
        _ev_cu_detalii("Luni", "sport", "2026-11-09T09:00:00+02:00"),
        _ev_cu_detalii("Duminică", "sport", "2026-11-15T20:00:00+02:00"),
        _ev_cu_detalii("Luni următoare", "sport", "2026-11-16T09:00:00+02:00"),
    )
    service = EvenimentService(repo)

    # Pe luni: săptămâna este Luni 9 nov -> Duminică 15 nov
    on_monday = datetime(2026, 11, 9, 8, 0, tzinfo=bucharest_tz)
    res_mon = service.list_evenimente(perioada="week", now=on_monday)
    assert isinstance(res_mon, list)
    assert [e["titlu"] for e in res_mon] == ["Luni", "Duminică"]

    # Pe duminică: săptămâna este tot Luni 9 nov -> Duminică 15 nov
    on_sunday = datetime(2026, 11, 15, 21, 0, tzinfo=bucharest_tz)
    res_sun = service.list_evenimente(perioada="week", now=on_sunday)
    assert isinstance(res_sun, list)
    assert [e["titlu"] for e in res_sun] == ["Luni", "Duminică"]


def test_list_evenimente_filtre_combinate_categorie_perioada_cautare_si_paginare() -> None:
    from datetime import timezone

    bucharest_tz = timezone(timedelta(hours=2))
    ref_now = datetime(2026, 11, 11, 12, 0, tzinfo=bucharest_tz)

    repo = _repo(
        _ev_cu_detalii("Hackathon FSEGA", "IT", "2026-11-11T18:00:00+02:00", loc="FSEGA"),
        _ev_cu_detalii("Hackathon Poli", "IT", "2026-11-13T18:00:00+02:00", loc="Observator"),
        _ev_cu_detalii("Workshop Python", "IT", "2026-11-25T18:00:00+02:00", loc="FSEGA"),
        _ev_cu_detalii("Concert FSEGA", "cultură", "2026-11-11T20:00:00+02:00", loc="FSEGA"),
        _ev_cu_detalii(
            "Hackathon Anulat", "IT", "2026-11-11T19:00:00+02:00", loc="FSEGA", status="anulat"
        ),
    )
    service = EvenimentService(repo)

    # Categorie IT + săptămâna asta + căutare "hackathon"
    combined = service.list_evenimente(
        categorie="tech", perioada="week", query="hackathon", now=ref_now
    )
    assert isinstance(combined, list)
    assert [e["titlu"] for e in combined] == ["Hackathon FSEGA", "Hackathon Poli"]

    # Categorie IT + azi + căutare "fsega"
    narrow = service.list_evenimente(categorie="IT", perioada="today", query="fsega", now=ref_now)
    assert isinstance(narrow, list)
    assert [e["titlu"] for e in narrow] == ["Hackathon FSEGA"]

    # Fără rezultate
    empty = service.list_evenimente(
        categorie="sport", perioada="today", query="hackathon", now=ref_now
    )
    assert empty == []

    # Paginare păstrează filtrele
    paged = service.list_evenimente(
        categorie="IT", perioada="month", page=1, per_page=2, now=ref_now
    )
    assert isinstance(paged, dict)
    assert paged["total"] == 3
    assert paged["total_pages"] == 2
    assert [e["titlu"] for e in paged["items"]] == ["Hackathon FSEGA", "Hackathon Poli"]


def test_api_events_filtre_categorie_perioada_si_cautare(monkeypatch: Any) -> None:
    now_local = datetime.now().astimezone()
    today_iso = now_local.replace(hour=18, minute=0, second=0, microsecond=0).isoformat()
    next_year_iso = (now_local + timedelta(days=400)).isoformat()

    repo = _repo(
        _ev_cu_detalii("Turneu Baschet Azi", "sport", today_iso, loc="Sala Sporturilor"),
        _ev_cu_detalii("Hackathon Azi", "IT", today_iso, loc="FSEGA"),
        _ev_cu_detalii("Turneu Baschet Viitor", "sport", next_year_iso, loc="Sala Sporturilor"),
    )
    client = _client_cu_utilizatori(monkeypatch, repo)

    res_en = client.get("/api/events?category=sport&period=today&q=baschet")
    assert res_en.status_code == 200
    assert [e["titlu"] for e in res_en.get_json()] == ["Turneu Baschet Azi"]

    res_ro = client.get("/api/evenimente?categorie=IT&perioada=azi")
    assert res_ro.status_code == 200
    assert [e["titlu"] for e in res_ro.get_json()] == ["Hackathon Azi"]

    res_any = client.get("/api/events?category=sport&period=any")
    assert res_any.status_code == 200
    assert [e["titlu"] for e in res_any.get_json()] == [
        "Turneu Baschet Azi",
        "Turneu Baschet Viitor",
    ]

    res_empty = client.get("/api/events?category=volunteering&period=today")
    assert res_empty.status_code == 200
    assert res_empty.get_json() == []


def test_update_eveniment_validations_and_permissions() -> None:
    from backend.infrastructure.evenimente_repository import EvenimentRepository

    repo = EvenimentRepository(supabase_client=None)
    future_dt = (datetime.now() + timedelta(days=5)).isoformat()
    ev = Eveniment(
        id=1,
        titlu="Eveniment Initial",
        descriere="Descriere initiala suficient de lunga pentru test.",
        categorie="IT",
        data_ora=future_dt,
        loc="Cluj-Napoca",
        numar_locuri=50,
        organizatie_id=1,
        creator_id=10,
        status="activ",
    )
    repo._local_storage.append(ev)

    service = EvenimentService(repo)

    # 1. Doar creatorul sau adminul poate edita (creator_id=10, încercăm cu user_id=99)
    res_forbidden = service.update_eveniment(
        event_id=1,
        data={"titlu": "Titlu Nou"},
        user_id=99,
        user_role="organizator",
    )
    assert res_forbidden["code"] == 403

    # 2. Adminul poate edita chiar dacă nu e creatorul
    res_admin = service.update_eveniment(
        event_id=1,
        data={"titlu": "Titlu Modificat de Admin"},
        user_id=99,
        user_role="admin",
    )
    assert res_admin["code"] == 200
    assert res_admin["eveniment"]["titlu"] == "Titlu Modificat de Admin"

    # 3. Numărul de locuri nu poate fi mai mic decât numărul de înscriși activi
    res_cap = service.update_eveniment(
        event_id=1,
        data={"numar_locuri": 20},
        user_id=10,
        user_role="organizator",
        active_tickets=25,
    )
    assert res_cap["code"] == 400
    assert "numar_locuri" in res_cap["errors"]

    # 4. Modificare reusita de catre creator
    res_ok = service.update_eveniment(
        event_id=1,
        data={"numar_locuri": 100, "titlu": "Titlu Actualizat"},
        user_id=10,
        user_role="organizator",
        active_tickets=25,
    )
    assert res_ok["code"] == 200
    assert res_ok["eveniment"]["numar_locuri"] == 100
    assert res_ok["eveniment"]["titlu"] == "Titlu Actualizat"


def test_update_eveniment_past_or_cancelled_cannot_be_edited() -> None:
    from backend.infrastructure.evenimente_repository import EvenimentRepository

    repo = EvenimentRepository(supabase_client=None)
    past_dt = (datetime.now() - timedelta(days=2)).isoformat()
    ev_past = Eveniment(
        id=1,
        titlu="Eveniment Trecut",
        descriere="Descriere eveniment trecut.",
        categorie="IT",
        data_ora=past_dt,
        loc="Cluj-Napoca",
        numar_locuri=50,
        organizatie_id=1,
        creator_id=10,
        status="activ",
    )
    future_dt = (datetime.now() + timedelta(days=5)).isoformat()
    ev_cancelled = Eveniment(
        id=2,
        titlu="Eveniment Anulat",
        descriere="Descriere eveniment anulat.",
        categorie="IT",
        data_ora=future_dt,
        loc="Cluj-Napoca",
        numar_locuri=50,
        organizatie_id=1,
        creator_id=10,
        status="anulat",
    )
    repo._local_storage.extend([ev_past, ev_cancelled])

    service = EvenimentService(repo)

    # Evenimentele trecute nu se mai pot edita
    res_past = service.update_eveniment(
        event_id=1,
        data={"titlu": "Incercare Modificare Trecut"},
        user_id=10,
        user_role="organizator",
    )
    assert res_past["code"] == 400
    assert "trecute" in res_past["error"]

    # Evenimentele anulate nu se mai pot edita
    res_canc = service.update_eveniment(
        event_id=2,
        data={"titlu": "Incercare Modificare Anulat"},
        user_id=10,
        user_role="organizator",
    )
    assert res_canc["code"] == 400
    assert "anulate" in res_canc["error"]


def test_eveniment_pret_platit_si_gratis() -> None:
    from backend.infrastructure.evenimente_repository import EvenimentRepository

    repo = EvenimentRepository(supabase_client=None)
    service = EvenimentService(repo, creator_id=10, organizatie_id=10)

    # 1. Creare eveniment plătit (45.50 RON)
    payload_paid = _valid_payload()
    payload_paid["pret"] = 45.5
    res_paid = service.create_eveniment(payload_paid)
    assert res_paid["code"] == 201
    assert res_paid["eveniment"]["pret"] == 45.5
    assert res_paid["eveniment"]["price"] == {"amount": 4550, "currency": "RON"}

    # 2. Editare din plătit în gratis (amount: 0)
    res_to_free = service.update_eveniment(
        event_id=1,
        data={"price": {"amount": 0, "currency": "RON"}},
        user_id=10,
        user_role="organizator",
    )
    assert res_to_free["code"] == 200
    assert res_to_free["eveniment"]["pret"] == 0.0
    assert res_to_free["eveniment"]["price"] == {"amount": 0, "currency": "RON"}

    # 3. Editare din gratis în plătit (30 RON = 3000 bani)
    res_to_paid = service.update_eveniment(
        event_id=1,
        data={"price": {"amount": 3000, "currency": "RON"}},
        user_id=10,
        user_role="organizator",
    )
    assert res_to_paid["code"] == 200
    assert res_to_paid["eveniment"]["pret"] == 30.0
    assert res_to_paid["eveniment"]["price"] == {"amount": 3000, "currency": "RON"}

    # 4. Preț negativ -> 400
    payload_neg = _valid_payload()
    payload_neg["pret"] = -10
    res_neg = service.create_eveniment(payload_neg)
    assert res_neg["code"] == 400
    assert "pret" in res_neg["errors"]


def test_api_organizer_edit_counts_only_activa_tickets(monkeypatch: Any) -> None:
    repo = _repo(_eveniment(_viitor(), creator_id=3))
    repo.add_inscriere({"id": 1, "event_id": 1, "user_id": 2, "status": "activa"})
    repo.add_inscriere({"id": 2, "event_id": 1, "user_id": 4, "status": "activa"})
    repo.add_inscriere({"id": 3, "event_id": 1, "user_id": 5, "status": "anulata"})
    repo.add_inscriere({"id": 4, "event_id": 1, "user_id": 6, "status": "renuntat"})

    client = _client_cu_utilizatori(monkeypatch, repo)
    monkeypatch.setattr(
        "backend.server.routes.organizer.EvenimentRepository", lambda _db=None: repo
    )
    _login(client, "org@ubbcluj.ro")

    # GET returnează doar cele 2 bilete cu status "activa"
    res_get = client.get("/api/organizer/events/1")
    assert res_get.status_code == 200
    assert res_get.get_json()["ticketsSold"] == 2

    # Capacitate 1 < 2 bilete active -> 400
    res_too_low = client.patch("/api/organizer/events/1", json={"capacity": 1})
    assert res_too_low.status_code == 400

    # Capacitate 2 == 2 bilete active (cele 2 ne-active nu blochează) -> 200
    res_ok = client.patch("/api/organizer/events/1", json={"capacity": 2})
    assert res_ok.status_code == 200
    assert res_ok.get_json()["capacity"] == 2


def test_api_organizer_events_counts_only_activa_tickets_and_no_delete_route(
    monkeypatch: Any,
) -> None:
    repo = _repo(_eveniment(_viitor(), creator_id=3), _eveniment(_viitor(), creator_id=4))
    repo.add_inscriere({"id": 1, "event_id": 1, "user_id": 2, "status": "activa"})
    repo.add_inscriere({"id": 2, "event_id": 1, "user_id": 5, "status": "anulata"})
    repo.add_inscriere({"id": 3, "event_id": 1, "user_id": 6, "status": "renuntat"})
    client = _client_cu_utilizatori(monkeypatch, repo)
    monkeypatch.setattr(
        "backend.server.routes.organizer.EvenimentRepository", lambda _db=None: repo
    )

    _login(client, "org@ubbcluj.ro")

    res = client.get("/api/organizer/events")
    assert res.status_code == 200
    events = res.get_json()
    assert len(events) == 1
    assert events[0]["id"] == "1"
    assert events[0]["ticketsSold"] == 1
    assert events[0]["ticketsLeft"] == 49

    # Ruta DELETE nu există pentru evenimente (405 deoarece ruta există doar pentru GET/PATCH/PUT)
    assert client.delete("/api/organizer/events/1").status_code in (404, 405)


# --- KAN-43 (#29) Înscrieri la evenimente, KAN-46 (#32) Codul unic al unui bilet ---


def test_inscriere_emite_bilet_si_scade_locurile() -> None:
    repo = _repo(_eveniment(_viitor()))
    service = EvenimentService(repo)

    result = service.inscrie(1, user_id=2)

    assert result["code"] == 201
    bilet = result["bilet"]
    assert bilet["cod"].startswith("UC-")
    assert bilet["status"] == "activa"
    assert bilet["eveniment"]["id"] == 1

    detalii = EvenimentService(repo).get_eveniment_by_id(1, user_id=2)["eveniment"]
    assert detalii["locuri_ramase"] == 49
    assert detalii["este_inscris"] is True
    assert detalii["bilet_id"] == bilet["id"]


def test_inscriere_dubla_este_refuzata() -> None:
    repo = _repo(_eveniment(_viitor()))
    service = EvenimentService(repo)

    assert service.inscrie(1, user_id=2)["code"] == 201
    result = service.inscrie(1, user_id=2)

    assert result["code"] == 409
    assert "deja înscris" in result["error"]


def test_inscriere_refuzata_cand_locurile_sunt_epuizate() -> None:
    ev = _eveniment(_viitor())
    ev.numar_locuri = 1
    repo = _repo(ev)
    service = EvenimentService(repo)

    assert service.inscrie(1, user_id=2)["code"] == 201
    result = service.inscrie(1, user_id=4)

    assert result == {"error": "Locuri epuizate.", "code": 409}


def test_inscriere_refuzata_la_eveniment_trecut_anulat_sau_inexistent() -> None:
    repo = _repo(_eveniment(_trecut()), _eveniment(_viitor(), status="anulat"))
    service = EvenimentService(repo)

    assert service.inscrie(1, user_id=2)["code"] == 409
    assert service.inscrie(2, user_id=2)["code"] == 409
    assert service.inscrie(999, user_id=2)["code"] == 404
    assert service.inscrie("abc", user_id=2)["code"] == 404
    assert repo.get_inscrieri_by_eveniment(1) == []
    assert repo.get_inscrieri_by_eveniment(2) == []


def test_inscriere_reincearca_daca_codul_exista_deja() -> None:
    repo = _repo(_eveniment(_viitor()))
    service = EvenimentService(repo)
    coduri = iter(["UC-AAAA-AAAA-AAAA", "UC-AAAA-AAAA-AAAA", "UC-BBBB-BBBB-BBBB"])

    assert service.inscrie(1, user_id=2, genereaza_cod=lambda: next(coduri))["code"] == 201
    result = service.inscrie(1, user_id=4, genereaza_cod=lambda: next(coduri))

    assert result["code"] == 201
    assert result["bilet"]["cod"] == "UC-BBBB-BBBB-BBBB"


def test_repository_inscriere_apeleaza_functia_sql() -> None:
    from backend.infrastructure.evenimente_repository import EvenimentRepository

    apeluri: list[tuple[str, dict[str, Any]]] = []

    class FakeResponse:
        def __init__(self) -> None:
            self.data = {"rezultat": "inscris", "bilet": {"id": 7, "code": "UC-X"}}

        def execute(self) -> "FakeResponse":
            return self

    class FakeSupabase:
        def rpc(self, nume: str, params: dict[str, Any]) -> FakeResponse:
            apeluri.append((nume, params))
            return FakeResponse()

    repo = EvenimentRepository(FakeSupabase())
    result = repo.inscrie(4, 2, "UC-X")

    assert result["rezultat"] == "inscris"
    assert apeluri == [("inscrie_la_eveniment", {"p_user_id": 2, "p_event_id": 4, "p_cod": "UC-X"})]


def test_api_inscriere(monkeypatch: Any) -> None:
    repo = _repo(_eveniment(_viitor()))
    client = _client_cu_utilizatori(monkeypatch, repo)

    # Neautentificat -> 401
    assert client.post("/api/evenimente/1/inscriere").status_code == 401

    # Autentificat -> 201 cu biletul
    _login(client, "student@ubbcluj.ro")
    res = client.post("/api/evenimente/1/inscriere")
    assert res.status_code == 201
    bilet = res.get_json()
    assert bilet["cod"].startswith("UC-")
    assert bilet["email"] == "student@ubbcluj.ro"
    assert bilet["titular"] == "Test Participant"

    # Pagina evenimentului arată că e înscris
    detalii = client.get("/api/evenimente/1").get_json()
    assert detalii["este_inscris"] is True
    assert detalii["bilet_id"] == bilet["id"]

    # A doua oară -> 409; inexistent -> 404
    assert client.post("/api/evenimente/1/inscriere").status_code == 409
    assert client.post("/api/evenimente/999/inscriere").status_code == 404


# --- KAN-69 (#51) Organizatorul nu se poate înscrie la propriile evenimente ---


def test_inscriere_organizator_refuzata_la_propriul_eveniment_dar_permisa_la_altele() -> None:
    repo = _repo(
        _eveniment(_viitor(), creator_id=3),
        _eveniment(_viitor(), creator_id=4),
    )
    service = EvenimentService(repo)

    # Creatorul (user_id=3) nu se poate înscrie la evenimentul 1 și nu se creează bilet
    own = service.inscrie(1, user_id=3)
    assert own["code"] == 403
    assert own["error"] == "Ești organizatorul acestui eveniment."
    assert repo.get_inscrieri_by_eveniment(1) == []

    # Același organizator se poate înscrie la evenimentul 2 (creat de user_id=4)
    other = service.inscrie(2, user_id=3)
    assert other["code"] == 201
    assert other["bilet"]["cod"].startswith("UC-")
    assert len(repo.get_inscrieri_by_eveniment(2)) == 1


def test_api_inscriere_organizator_propriul_eveniment_si_alt_eveniment(
    monkeypatch: Any,
) -> None:
    repo = _repo(
        _eveniment(_viitor(), creator_id=3),
        _eveniment(_viitor(), creator_id=4),
    )
    client = _client_cu_utilizatori(monkeypatch, repo)

    # Organizatorul 3 încearcă direct pe server să se înscrie la propriul eveniment (id=1)
    _login(client, "org@ubbcluj.ro")
    res_own = client.post("/api/evenimente/1/inscriere")
    assert res_own.status_code == 403
    assert res_own.get_json()["error"] == "Ești organizatorul acestui eveniment."
    assert repo.get_inscrieri_by_eveniment(1) == []

    # Același organizator se poate înscrie la evenimentul altui organizator (id=2)
    res_other = client.post("/api/evenimente/2/inscriere")
    assert res_other.status_code == 201
    assert res_other.get_json()["cod"].startswith("UC-")
    assert len(repo.get_inscrieri_by_eveniment(2)) == 1


# --- KAN-54 (#38) Email de confirmare înscriere cu bilet și QR ---


def test_confirmation_email_builder_contains_event_details_qr_png_and_escapes_html() -> None:
    from backend.application.evenimente.confirmation_email import (
        TICKET_QR_CID,
        build_registration_confirmation_email,
    )

    subject, html_body, text_body, inline_images = build_registration_confirmation_email(
        event_title='Hackathon <AI> & "Cloud"',
        event_date="2026-12-18T18:30:00+02:00",
        event_location="FSEGA, Cluj-Napoca",
        ticket_code="UC-7F3K-2Q9M-XH4P",
        holder_name="Ana <Student>",
    )

    assert 'Hackathon <AI> & "Cloud"' in subject
    assert f'src="cid:{TICKET_QR_CID}"' in html_body
    assert "Hackathon &lt;AI&gt; &amp; &quot;Cloud&quot;" in html_body
    assert "Ana &lt;Student&gt;" in html_body
    assert "FSEGA, Cluj-Napoca" in html_body
    assert "UC-7F3K-2Q9M-XH4P" in html_body
    assert "18 DEC 2026, 18:30" in html_body
    # Reguli de brand: fără em-dash și fără caracter bullet U+2022
    assert "\u2014" not in html_body and "\u2022" not in html_body
    assert "\u2014" not in text_body and "\u2022" not in text_body

    assert 'Hackathon <AI> & "Cloud"' in text_body
    assert "FSEGA, Cluj-Napoca" in text_body
    assert "UC-7F3K-2Q9M-XH4P" in text_body
    assert "18 DEC 2026, 18:30" in text_body

    assert len(inline_images) == 1
    qr_img = inline_images[0]
    assert qr_img.cid == TICKET_QR_CID
    assert qr_img.maintype == "image"
    assert qr_img.subtype == "png"
    assert qr_img.content.startswith(b"\x89PNG\r\n\x1a\n")


def test_inscriere_trimite_email_automat_cu_qr_si_nu_blocheaza_la_eroare_smtp() -> None:
    from backend.infrastructure.email_service import EmailDeliveryError

    sent_emails: list[dict[str, Any]] = []

    def fake_sender(**kwargs: Any) -> None:
        sent_emails.append(kwargs)

    repo = _repo(_eveniment(_viitor(), creator_id=3))
    service = EvenimentService(repo, email_sender=fake_sender)

    # 1. Înscriere reușită -> trimite automat email cu detaliile și QR PNG
    res = service.inscrie(
        1,
        user_id=2,
        user_email="student@ubbcluj.ro",
        user_name="Maria Popescu",
    )
    assert res["code"] == 201
    assert res["bilet"]["email_trimis"] is True
    assert len(sent_emails) == 1
    msg = sent_emails[0]
    assert msg["to"] == "student@ubbcluj.ro"
    assert "Concert de toamnă" in msg["subject"]
    assert "Cluj-Napoca" in msg["html"]
    assert res["bilet"]["cod"] in msg["html"]
    assert res["bilet"]["cod"] in msg["text"]
    assert len(msg["inline_images"]) == 1
    assert msg["inline_images"][0].content.startswith(b"\x89PNG\r\n\x1a\n")

    # 2. Înscriere respinsă (deja înscris sau organizator) -> NU se trimite email
    assert service.inscrie(1, user_id=2, user_email="student@ubbcluj.ro")["code"] == 409
    assert service.inscrie(1, user_id=3, user_email="org@ubbcluj.ro")["code"] == 403
    assert len(sent_emails) == 1

    # 3. Eroare SMTP -> înscrierea reușește (201) și biletul este returnat, email_trimis=False
    def failing_sender(**_kwargs: Any) -> None:
        raise EmailDeliveryError("SMTP temporary error")

    service_failing = EvenimentService(repo, email_sender=failing_sender)
    res_fail_email = service_failing.inscrie(
        1,
        user_id=5,
        user_email="alt.student@ubbcluj.ro",
        user_name="Ion Pop",
    )
    assert res_fail_email["code"] == 201
    assert res_fail_email["bilet"]["cod"].startswith("UC-")
    assert res_fail_email["bilet"]["email_trimis"] is False


def test_api_inscriere_trimite_email_confirmare(monkeypatch: Any) -> None:
    sent: list[dict[str, Any]] = []
    repo = _repo(_eveniment(_viitor(), creator_id=3))
    client = _client_cu_utilizatori(monkeypatch, repo)
    monkeypatch.setattr(
        "backend.application.evenimente.service.send_email",
        lambda **kwargs: sent.append(kwargs),
    )

    _login(client, "student@ubbcluj.ro")
    res = client.post("/api/evenimente/1/inscriere")

    assert res.status_code == 201
    body = res.get_json()
    assert body["email_trimis"] is True
    assert len(sent) == 1
    assert sent[0]["to"] == "student@ubbcluj.ro"
    assert body["cod"] in sent[0]["html"]
    assert "Concert de toamnă" in sent[0]["html"]
    assert "Cluj-Napoca" in sent[0]["html"]
    assert sent[0]["inline_images"][0].content.startswith(b"\x89PNG\r\n\x1a\n")
