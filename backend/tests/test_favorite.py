from datetime import datetime, timedelta
from typing import Any

import backend.api.index as api_index
from backend.application.favorite.service import FavoriteService
from backend.domain.eveniment import Eveniment
from backend.domain.user import User
from backend.infrastructure.evenimente_repository import EvenimentRepository
from backend.infrastructure.favorite_repository import FavoriteRepository
from werkzeug.security import generate_password_hash


def _viitor(days: int = 7) -> str:
    return (datetime.now() + timedelta(days=days)).isoformat()


def _eveniment(
    titlu: str,
    days: int = 7,
    *,
    status: str = "activ",
    pret: float | None = 25.0,
) -> Eveniment:
    return Eveniment(
        id=None,
        titlu=titlu,
        descriere="Descriere eveniment pentru teste favorite.",
        categorie="IT",
        data_ora=_viitor(days),
        loc="Cluj-Napoca, FSEGA",
        numar_locuri=100,
        organizatie_id=3,
        creator_id=3,
        status=status,
        pret=pret,
    )


def _setup_client(monkeypatch: Any) -> tuple[Any, EvenimentRepository, FavoriteRepository]:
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
    alt_participant = User(
        id=4,
        email="maria@ubbcluj.ro",
        password_hash=generate_password_hash("Parola123!"),
        first_name="Maria",
        last_name="Ionescu",
        role="participant",
        status="activ",
    )
    users_by_id = {u.id: u for u in (participant, alt_participant)}
    users_by_email = {u.email: u for u in (participant, alt_participant)}

    class FakeUserRepo:
        def __init__(self, _db: Any = None) -> None:
            pass

        def get_by_id(self, uid: int) -> User | None:
            return users_by_id.get(int(uid))

        def get_by_email(self, email: str) -> User | None:
            return users_by_email.get(email)

    ev_repo = EvenimentRepository(supabase_client=None)
    ev_repo.save(_eveniment("Hackathon UniConnect", days=5, pret=45.0))
    ev_repo.save(_eveniment("Concert de primăvară", days=10, pret=0.0))
    ev_repo.save(_eveniment("Eveniment anulat", days=12, status="anulat", pret=10.0))
    ev_repo.add_inscriere({"id": 1, "event_id": 1, "user_id": 4, "status": "activa"})
    ev_repo.add_inscriere({"id": 2, "event_id": 1, "user_id": 5, "status": "anulata"})
    ev_repo.add_inscriere({"id": 3, "event_id": 1, "user_id": 6, "status": "renuntat"})

    fav_repo = FavoriteRepository(supabase_client=None)

    monkeypatch.setattr("backend.api.index.UserRepository", FakeUserRepo)
    monkeypatch.setattr("backend.server.routes.auth.UserRepository", FakeUserRepo)
    monkeypatch.setattr(
        "backend.server.routes.evenimente.EvenimentRepository", lambda _db=None: ev_repo
    )
    monkeypatch.setattr(
        "backend.server.routes.evenimente.FavoriteRepository", lambda _db=None: fav_repo
    )
    monkeypatch.setattr(
        "backend.server.routes.favorite.EvenimentRepository", lambda _db=None: ev_repo
    )
    monkeypatch.setattr(
        "backend.server.routes.favorite.FavoriteRepository", lambda _db=None: fav_repo
    )
    monkeypatch.setattr(api_index, "supabase_client", None, raising=False)
    monkeypatch.setattr(api_index, "supabase", None, raising=False)

    return app.test_client(), ev_repo, fav_repo


def _login(client: Any, email: str) -> None:
    res = client.post("/api/auth/login", json={"email": email, "password": "Parola123!"})
    assert res.status_code == 200


def test_favorite_service_add_list_duplicate_and_remove() -> None:
    ev_repo = EvenimentRepository(supabase_client=None)
    ev_repo.save(_eveniment("Hackathon UniConnect", pret=45.0))
    ev_repo.save(_eveniment("Seară de film", pret=0.0))
    fav_repo = FavoriteRepository(supabase_client=None)
    service = FavoriteService(favorite_repository=fav_repo, eveniment_repository=ev_repo)

    # Adăugare validă
    added = service.add_favorite(user_id=2, event_id=1)
    assert added["code"] == 201
    assert added["favorite"] == {"event_id": 1, "este_favorit": True}

    # Același eveniment nu poate fi salvat de două ori -> 409
    duplicate = service.add_favorite(user_id=2, event_id=1)
    assert duplicate["code"] == 409
    assert "error" in duplicate

    # Alt utilizator poate salva același eveniment
    other_user = service.add_favorite(user_id=4, event_id=1)
    assert other_user["code"] == 201

    # Eveniment inexistent sau ID invalid -> 404
    for bad_id in (999, 0, -5, "abc", True):
        res_bad = service.add_favorite(user_id=2, event_id=bad_id)
        assert res_bad["code"] == 404

    # Listare favorite pentru user 2 (include pret și price formatat)
    saved = service.list_favorite_events(user_id=2)
    assert [e["id"] for e in saved] == [1]
    assert saved[0]["este_favorit"] is True
    assert saved[0]["price"] == {"amount": 4500, "currency": "RON"}

    # Eliminare din favorite
    removed = service.remove_favorite(user_id=2, event_id=1)
    assert removed["code"] == 200
    assert removed["favorite"] == {"event_id": 1, "este_favorit": False}

    # Eliminare din nou -> 404
    removed_again = service.remove_favorite(user_id=2, event_id=1)
    assert removed_again["code"] == 404

    # Lista user 2 este goală, dar user 4 încă are evenimentul la favorite
    assert service.list_favorite_events(user_id=2) == []
    assert [e["id"] for e in service.list_favorite_events(user_id=4)] == [1]


def test_api_favorites_requires_authentication(monkeypatch: Any) -> None:
    client, _, _ = _setup_client(monkeypatch)

    assert client.get("/api/me/favorites").status_code == 401
    assert client.get("/api/favorite").status_code == 401
    assert client.post("/api/me/favorites/1").status_code == 401
    assert client.post("/api/favorite", json={"event_id": 1}).status_code == 401
    assert client.delete("/api/me/favorites/1").status_code == 401


def test_api_favorites_full_flow_and_isolation(monkeypatch: Any) -> None:
    client, _, _ = _setup_client(monkeypatch)

    _login(client, "student@ubbcluj.ro")

    # Inițial lista e goală
    res_empty = client.get("/api/me/favorites")
    assert res_empty.status_code == 200
    assert res_empty.get_json() == []

    # Adaugă evenimentul 1 la favorite
    res_add = client.post("/api/me/favorites/1")
    assert res_add.status_code == 201
    assert res_add.get_json() == {"event_id": 1, "este_favorit": True}

    # Încercare de salvare dublă -> 409 Conflict
    res_dup = client.post("/api/me/favorites/1")
    assert res_dup.status_code == 409
    assert "error" in res_dup.get_json()

    # Adaugă evenimentul 2 prin POST cu body
    res_add2 = client.post("/api/favorite", json={"eventId": 2})
    assert res_add2.status_code == 201

    # Pagina de detalii reflectă este_favorit=True
    res_detail = client.get("/api/evenimente/1")
    assert res_detail.status_code == 200
    assert res_detail.get_json()["este_favorit"] is True

    # Lista „Favorite” conține ambele evenimente cu locuri_ramase și price corecte
    res_list = client.get("/api/me/favorites")
    assert res_list.status_code == 200
    items = res_list.get_json()
    assert {e["id"] for e in items} == {1, 2}
    ev1 = next(e for e in items if e["id"] == 1)
    assert ev1["locuri_ramase"] == 99
    assert ev1["este_favorit"] is True
    assert ev1["price"] == {"amount": 4500, "currency": "RON"}

    # Elimină evenimentul 1 din favorite
    res_del = client.delete("/api/me/favorites/1")
    assert res_del.status_code == 200
    assert res_del.get_json() == {"event_id": 1, "este_favorit": False}

    # Eliminare repetată -> 404
    assert client.delete("/api/me/favorites/1").status_code == 404

    # Detalii eveniment 1 reflectă acum este_favorit=False
    res_detail_after = client.get("/api/evenimente/1")
    assert res_detail_after.status_code == 200
    assert res_detail_after.get_json()["este_favorit"] is False

    # Eveniment anulat salvat la favorite apare cu status=anulat și poate fi eliminat
    res_cancelled = client.post("/api/me/favorites/3")
    assert res_cancelled.status_code == 201
    saved_with_cancelled = client.get("/api/me/favorites").get_json()
    ev3 = next(e for e in saved_with_cancelled if e["id"] == 3)
    assert ev3["status"] == "anulat"
    assert client.delete("/api/me/favorites/3").status_code == 200

    # Alt utilizator nu vede favoritele primului utilizator
    client.post("/api/auth/logout")
    _login(client, "maria@ubbcluj.ro")
    res_other = client.get("/api/me/favorites")
    assert res_other.status_code == 200
    assert res_other.get_json() == []

    # Eveniment inexistent -> 404
    assert client.post("/api/me/favorites/9999").status_code == 404
