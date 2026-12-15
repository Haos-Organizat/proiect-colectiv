"""KAN-71 (#53) Ciorne de evenimente."""

from datetime import datetime, timedelta
from typing import Any

import backend.api.index as api_index
from backend.application.evenimente.service import EvenimentService
from backend.application.favorite.service import FavoriteService
from backend.application.statistici.service import calculeaza_statistici
from backend.domain.eveniment import Eveniment
from backend.domain.user import User
from backend.infrastructure.evenimente_repository import EvenimentRepository
from backend.infrastructure.favorite_repository import FavoriteRepository
from backend.server.routes.organizer import _to_organizer_event
from werkzeug.security import generate_password_hash


def _viitor() -> str:
    return (datetime.now() + timedelta(days=7)).isoformat()


def _payload(**extra: Any) -> dict[str, Any]:
    return {
        "titlu": "Hackathon UniConnect",
        "descriere": "Competiție de programare pentru studenți.",
        "categorie": "IT",
        "data_ora": _viitor(),
        "loc": "Cluj-Napoca, FSEGA",
        "locuri": 50,
        **extra,
    }


def _eveniment(status: str = "activ", creator_id: int = 3) -> Eveniment:
    return Eveniment(
        id=None,
        titlu="Concert de iarnă",
        descriere="Concert organizat de studenți.",
        categorie="cultură",
        data_ora=_viitor(),
        loc="Cluj-Napoca",
        numar_locuri=50,
        organizatie_id=creator_id,
        creator_id=creator_id,
        status=status,
    )


def _repo(*evenimente: Eveniment) -> EvenimentRepository:
    repo = EvenimentRepository(supabase_client=None)
    for ev in evenimente:
        repo.save(ev)
    return repo


def _client(monkeypatch: Any, repo: EvenimentRepository) -> Any:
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
    by_id = {u.id: u for u in users}
    by_email = {u.email: u for u in users}

    class FakeUserRepo:
        def __init__(self, _db: Any = None) -> None:
            pass

        def get_by_id(self, uid: int) -> User | None:
            return by_id.get(int(uid))

        def get_by_email(self, email: str) -> User | None:
            return by_email.get(email)

    monkeypatch.setattr("backend.api.index.UserRepository", FakeUserRepo)
    monkeypatch.setattr("backend.server.routes.auth.UserRepository", FakeUserRepo)
    monkeypatch.setattr(
        "backend.server.routes.evenimente.EvenimentRepository", lambda _db=None: repo
    )
    monkeypatch.setattr("backend.server.routes.organizer_edit._repo", lambda: repo)
    monkeypatch.setattr(api_index, "supabase_client", None, raising=False)
    monkeypatch.setattr(api_index, "supabase", None, raising=False)
    return app.test_client()


def _login(client: Any, email: str) -> None:
    client.post("/api/auth/login", json={"email": email, "password": "Parola123!"})


def test_salvare_ca_ciorna_si_publicare_implicita() -> None:
    repo = _repo()
    service = EvenimentService(repo, creator_id=3)

    ciorna = service.create_eveniment(_payload(status="draft"))
    publicat = service.create_eveniment(_payload(status="published"))
    fara_status = service.create_eveniment(_payload())

    assert ciorna["code"] == 201 and ciorna["eveniment"]["status"] == "ciorna"
    assert publicat["eveniment"]["status"] == "activ"
    assert fara_status["eveniment"]["status"] == "activ"


def test_ciorna_cere_aceleasi_validari_ca_la_creare() -> None:
    service = EvenimentService(_repo(), creator_id=3)

    result = service.create_eveniment(_payload(status="draft", titlu=""))

    assert result["code"] == 400
    assert "titlu" in result["errors"]


def test_ciornele_nu_apar_in_lista_publica() -> None:
    repo = _repo(_eveniment(), _eveniment(status="ciorna"))
    service = EvenimentService(repo)

    lista = service.list_evenimente()

    assert isinstance(lista, list)
    assert [e["id"] for e in lista] == [1]


def test_nimeni_nu_se_poate_inscrie_la_o_ciorna() -> None:
    repo = _repo(_eveniment(status="ciorna"))
    service = EvenimentService(repo)

    result = service.inscrie(1, user_id=2)

    assert result == {
        "error": "Evenimentul nu este încă publicat. Înscrierile nu sunt posibile.",
        "code": 409,
    }
    assert repo.get_inscrieri_by_eveniment(1) == []


def test_publicarea_unei_ciorne() -> None:
    repo = _repo(_eveniment(status="ciorna"))
    service = EvenimentService(repo)

    result = service.update_eveniment(
        1, {"status": "published"}, user_id=3, user_role="organizator"
    )

    assert result["code"] == 200
    assert result["eveniment"]["status"] == "activ"
    lista = service.list_evenimente()
    assert isinstance(lista, list) and len(lista) == 1


def test_publicat_cu_inscrisi_nu_mai_poate_deveni_ciorna() -> None:
    repo = _repo(_eveniment(), _eveniment())
    service = EvenimentService(repo)

    refuzat = service.update_eveniment(
        1, {"status": "draft"}, user_id=3, user_role="organizator", active_tickets=2
    )
    permis = service.update_eveniment(
        2, {"status": "draft"}, user_id=3, user_role="organizator", active_tickets=0
    )

    assert refuzat == {
        "error": "Evenimentul are deja înscriși și nu mai poate fi trecut în ciornă.",
        "code": 409,
    }
    stored = repo.get_by_id(1)
    assert stored is not None and stored.status == "activ"
    assert permis["code"] == 200 and permis["eveniment"]["status"] == "ciorna"


def test_statusurile_necunoscute_sunt_ignorate_la_editare() -> None:
    repo = _repo(_eveniment())
    service = EvenimentService(repo)

    result = service.update_eveniment(1, {"status": "orice"}, user_id=3, user_role="organizator")

    assert result["code"] == 200
    assert result["eveniment"]["status"] == "activ"


def test_ciorna_apare_ca_draft_in_panoul_organizatorului() -> None:
    assert _to_organizer_event({"id": 1, "status": "ciorna"})["status"] == "draft"


def test_ciornele_nu_pot_fi_salvate_la_favorite() -> None:
    ev_repo = _repo(_eveniment(), _eveniment(status="ciorna"))
    fav_repo = FavoriteRepository(supabase_client=None)
    service = FavoriteService(favorite_repository=fav_repo, eveniment_repository=ev_repo)

    assert service.add_favorite(user_id=2, event_id=2)["code"] == 404
    assert service.add_favorite(user_id=2, event_id=1)["code"] == 201

    # Un eveniment favorit trecut înapoi în ciornă dispare din lista de favorite.
    ev_repo.update_status(1, "ciorna")
    assert service.list_favorite_events(user_id=2) == []


def test_api_ciorna_vizibila_doar_creatorului_si_adminului(monkeypatch: Any) -> None:
    repo = _repo(_eveniment(status="ciorna", creator_id=3))
    client = _client(monkeypatch, repo)

    # Vizitator, participant și alt organizator: evenimentul „nu există”.
    assert client.get("/api/evenimente/1").status_code == 404
    for email in ("student@ubbcluj.ro", "alt.org@ubbcluj.ro"):
        _login(client, email)
        assert client.get("/api/evenimente/1").status_code == 404
        client.post("/api/auth/logout")

    # Creatorul și adminul o văd.
    for email in ("org@ubbcluj.ro", "admin@ubbcluj.ro"):
        _login(client, email)
        res = client.get("/api/evenimente/1")
        assert res.status_code == 200
        assert res.get_json()["status"] == "ciorna"
        client.post("/api/auth/logout")

    # Nici lista publică nu o conține.
    assert client.get("/api/evenimente").get_json() == []


def test_api_creare_ciorna_si_publicare(monkeypatch: Any) -> None:
    repo = _repo()
    client = _client(monkeypatch, repo)
    _login(client, "org@ubbcluj.ro")

    creat = client.post("/api/evenimente", json=_payload(status="draft"))
    assert creat.status_code == 201
    assert creat.get_json()["status"] == "ciorna"
    assert client.get("/api/evenimente").get_json() == []

    # Alt organizator nu o poate publica.
    client.post("/api/auth/logout")
    _login(client, "alt.org@ubbcluj.ro")
    assert client.patch("/api/organizer/events/1", json={"status": "published"}).status_code == 403
    client.post("/api/auth/logout")

    _login(client, "org@ubbcluj.ro")
    publicat = client.patch("/api/organizer/events/1", json={"status": "published"})
    assert publicat.status_code == 200
    assert publicat.get_json()["status"] == "published"
    assert len(client.get("/api/evenimente").get_json()) == 1


def test_ciornele_nu_apar_in_statisticile_organizatorului() -> None:
    events = [
        {"id": 1, "title": "Publicat", "status": "activ", "start_time": _viitor()},
        {"id": 2, "title": "Ciornă", "status": "ciorna", "start_time": _viitor()},
    ]

    rezultat = calculeaza_statistici(events, tickets=[])

    assert [e["id"] for e in rezultat["events"]] == ["1"]
    assert rezultat["totals"]["events"] == 1


def test_o_ciorna_nu_poate_fi_anulata() -> None:
    repo = _repo(_eveniment(status="ciorna"))
    service = EvenimentService(repo)
    mesaj = "O ciornă nu poate fi anulată. O poți edita sau publica."

    prin_anulare = service.anuleaza_eveniment(1, user_id=3, user_role="organizator")
    prin_editare = service.update_eveniment(
        1, {"status": "cancelled"}, user_id=3, user_role="organizator"
    )

    assert prin_anulare == {"error": mesaj, "code": 409}
    assert prin_editare == {"error": mesaj, "code": 409}
    stored = repo.get_by_id(1)
    assert stored is not None and stored.status == "ciorna"


def test_refuzul_din_baza_de_date_pentru_ciorna_are_mesaj_clar() -> None:
    # Evenimentul devine ciornă exact în timpul înscrierii: aplicația îl vede încă publicat,
    # dar funcția SQL îl refuză cu rezultatul "ciorna".
    repo = _repo(_eveniment())

    def inscrie_refuzat(_event_id: int, _user_id: int, _cod: str) -> dict[str, Any]:
        return {"rezultat": "ciorna"}

    repo.inscrie = inscrie_refuzat  # type: ignore[method-assign]
    service = EvenimentService(repo)

    assert service.inscrie(1, user_id=2) == {
        "error": "Evenimentul nu este încă publicat. Înscrierile nu sunt posibile.",
        "code": 409,
    }
