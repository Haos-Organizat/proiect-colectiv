from typing import Any

import backend.api.index as api_index
from backend.application.tickets.service import TicketService
from backend.domain.user import User
from backend.infrastructure.tickets_repository import TicketRepository
from werkzeug.security import generate_password_hash

FUTURE = "2099-01-01T18:00:00+00:00"
PAST = "2020-01-01T18:00:00+00:00"


def _row(
    ticket_id: int,
    user_id: int,
    start: str = FUTURE,
    status: str = "activa",
    event_status: str = "activ",
) -> dict[str, Any]:
    return {
        "id": ticket_id,
        "user_id": user_id,
        "code": f"UC-TEST-{ticket_id:04d}",
        "status": status,
        "purchased_at": "2026-11-01T10:00:00+00:00",
        "events": {
            "id": ticket_id,
            "title": f"Eveniment {ticket_id}",
            "start_time": start,
            "location": "Cluj-Napoca, FSEGA",
            "image_url": None,
            "status": event_status,
        },
    }


def _repo(*rows: dict[str, Any]) -> TicketRepository:
    repo = TicketRepository(supabase_client=None)
    for row in rows:
        repo.add_local(row)
    return repo


def test_utilizatorul_vede_doar_biletele_lui_sortate_dupa_data() -> None:
    repo = _repo(_row(1, 3, FUTURE), _row(2, 4, FUTURE), _row(3, 3, PAST))

    result = TicketService(repo).list_my_tickets(3, "Ana Org")

    assert result["code"] == 200
    assert [t["id"] for t in result["tickets"]] == ["3", "1"]
    first = result["tickets"][0]
    assert first["holderName"] == "Ana Org"
    assert first["code"] == "UC-TEST-0003"
    assert first["event"]["title"] == "Eveniment 3"
    assert first["event"]["venue"] == "Cluj-Napoca, FSEGA"


def test_eveniment_anulat_este_marcat() -> None:
    repo = _repo(_row(1, 3, event_status="anulat"), _row(2, 3))

    tickets = TicketService(repo).list_my_tickets(3)["tickets"]

    assert tickets[0]["event"]["status"] == "cancelled"
    assert tickets[1]["event"]["status"] == "published"


def test_statusul_biletului_este_tradus() -> None:
    repo = _repo(
        _row(1, 3, status="activa"),
        _row(2, 3, status="folosita"),
        _row(3, 3, status="anulata"),
    )

    statuses = [t["status"] for t in TicketService(repo).list_my_tickets(3)["tickets"]]

    assert statuses == ["valid", "used", "cancelled"]


def test_lista_goala_si_utilizator_neautentificat() -> None:
    service = TicketService(_repo(_row(1, 4)))

    assert service.list_my_tickets(3) == {"tickets": [], "code": 200}
    assert service.list_my_tickets(None)["code"] == 401


def test_api_me_tickets_cere_autentificare_si_returneaza_doar_biletele_proprii(
    monkeypatch: Any,
) -> None:
    app = api_index.app
    app.config["TESTING"] = True

    def make_user(uid: int, email: str, first_name: str) -> User:
        return User(
            id=uid,
            email=email,
            password_hash=generate_password_hash("Parola123!"),
            first_name=first_name,
            last_name="Test",
            role="participant",
            status="activ",
        )

    users = [make_user(2, "ana@ubbcluj.ro", "Ana"), make_user(3, "ion@ubbcluj.ro", "Ion")]
    users_by_id = {u.id: u for u in users}
    users_by_email = {u.email: u for u in users}

    class FakeUserRepo:
        def __init__(self, _db: Any = None) -> None:
            pass

        def get_by_id(self, uid: int) -> User | None:
            return users_by_id.get(int(uid))

        def get_by_email(self, email: str) -> User | None:
            return users_by_email.get(email)

    repo = _repo(_row(1, 2), _row(2, 3))
    monkeypatch.setattr("backend.api.index.UserRepository", FakeUserRepo)
    monkeypatch.setattr("backend.server.routes.auth.UserRepository", FakeUserRepo)
    monkeypatch.setattr("backend.server.routes.tickets.TicketRepository", lambda _db=None: repo)
    monkeypatch.setattr(api_index, "supabase_client", None, raising=False)
    monkeypatch.setattr(api_index, "supabase", None, raising=False)
    client = app.test_client()

    assert client.get("/api/me/tickets").status_code == 401

    client.post("/api/auth/login", json={"email": "ana@ubbcluj.ro", "password": "Parola123!"})
    res = client.get("/api/me/tickets")

    assert res.status_code == 200
    body = res.get_json()
    assert [t["id"] for t in body] == ["1"]
    assert body[0]["holderName"] == "Ana Test"


# --- KAN-49 (#35) Renunțare la înscriere ----------------------------------------------


def test_renuntare_anuleaza_biletul_si_il_marcheaza_invalid() -> None:
    repo = _repo(_row(1, 3))

    result = TicketService(repo).renunta(3, 1, "Ana Org")

    assert result["code"] == 200
    assert result["ticket"]["status"] == "cancelled"
    assert repo.get_by_id(1)["status"] == "anulata"
    assert repo.get_by_id(1)["cancelled_at"]


def test_renuntare_doar_proprietarul_poate_renunta() -> None:
    repo = _repo(_row(1, 3))

    result = TicketService(repo).renunta(4, 1)

    assert result["code"] == 404
    assert repo.get_by_id(1)["status"] == "activa"


def test_renuntare_refuzata_pentru_bilet_folosit() -> None:
    repo = _repo(_row(1, 3, status="folosita"))

    result = TicketService(repo).renunta(3, 1)

    assert result["code"] == 409
    assert "folosit" in result["error"]


def test_renuntare_refuzata_pentru_eveniment_trecut() -> None:
    repo = _repo(_row(1, 3, start=PAST))

    result = TicketService(repo).renunta(3, 1)

    assert result["code"] == 409
    assert repo.get_by_id(1)["status"] == "activa"


def test_renuntare_refuzata_a_doua_oara() -> None:
    repo = _repo(_row(1, 3))
    service = TicketService(repo)

    assert service.renunta(3, 1)["code"] == 200
    assert service.renunta(3, 1)["code"] == 409


def test_renuntare_refuzata_pentru_eveniment_anulat() -> None:
    repo = _repo(_row(1, 3, event_status="anulat"))

    assert TicketService(repo).renunta(3, 1)["code"] == 409


def test_renuntare_cere_autentificare() -> None:
    client = api_index.app.test_client()

    res = client.post("/api/me/tickets/1/renuntare")

    assert res.status_code == 401
