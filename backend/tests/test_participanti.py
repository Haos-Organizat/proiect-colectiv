from typing import Any

import backend.api.index as api_index
from backend.application.participanti.service import ParticipantiService
from backend.domain.user import User
from backend.infrastructure.participanti_repository import ParticipantiRepository
from werkzeug.security import generate_password_hash


def _build_repo() -> ParticipantiRepository:
    repo = ParticipantiRepository(supabase_client=None)
    repo.add_local_event({"id": 10, "organizer_id": 100, "title": "Hackathon Cluj"})
    repo.add_local_event({"id": 11, "organizer_id": 100, "title": "Eveniment Gol"})

    repo.add_local_user(1, "Ana", "Popescu", "ana.popescu@stud.ubbcluj.ro")
    repo.add_local_user(2, "Ștefan", "Ionescu", "stefan.ionescu@stud.ubbcluj.ro")
    repo.add_local_user(3, "Mihai", "Georgescu", "mihai.georgescu@stud.ubbcluj.ro")
    repo.add_local_user(4, "Elena", "Radu", "elena.radu@stud.ubbcluj.ro")

    # Active registration
    repo.add_local_ticket(
        {
            "id": 101,
            "event_id": 10,
            "user_id": 1,
            "code": "UC-AAAA-1111",
            "status": "activa",
            "purchased_at": "2026-11-10T10:00:00+00:00",
        }
    )
    # Checked-in registration (still an active participant, did not cancel)
    repo.add_local_ticket(
        {
            "id": 102,
            "event_id": 10,
            "user_id": 2,
            "code": "UC-BBBB-2222",
            "status": "folosita",
            "purchased_at": "2026-11-11T12:30:00+00:00",
        }
    )
    # Cancelled registration (must NOT appear)
    repo.add_local_ticket(
        {
            "id": 103,
            "event_id": 10,
            "user_id": 3,
            "code": "UC-CCCC-3333",
            "status": "anulata",
            "purchased_at": "2026-11-12T08:00:00+00:00",
        }
    )
    # Registration for another event (must NOT appear on event 10)
    repo.add_local_ticket(
        {
            "id": 104,
            "event_id": 99,
            "user_id": 4,
            "code": "UC-DDDD-4444",
            "status": "activa",
            "purchased_at": "2026-11-12T09:00:00+00:00",
        }
    )
    return repo


def test_creator_vede_doar_inscrierile_active_cu_prenume_nume_email_si_data() -> None:
    service = ParticipantiService(_build_repo())

    result = service.list_participants(10, user_id=100, user_role="organizator")

    assert result["code"] == 200
    participants = result["participants"]
    assert len(participants) == 2
    # Sorted by purchased_at descending
    assert [p["ticketId"] for p in participants] == ["102", "101"]

    first = participants[0]
    assert first["firstName"] == "Ștefan"
    assert first["lastName"] == "Ionescu"
    assert first["holderName"] == "Ștefan Ionescu"
    assert first["email"] == "stefan.ionescu@stud.ubbcluj.ro"
    assert first["purchasedAt"] == "2026-11-11T12:30:00+00:00"

    second = participants[1]
    assert second["firstName"] == "Ana"
    assert second["lastName"] == "Popescu"
    assert second["email"] == "ana.popescu@stud.ubbcluj.ro"


def test_cautare_dupa_nume_prenume_sau_email_fara_diacritice() -> None:
    service = ParticipantiService(_build_repo())

    by_first_no_diacritics = service.list_participants(
        10, user_id=100, user_role="organizator", search="stefan"
    )
    assert [p["ticketId"] for p in by_first_no_diacritics["participants"]] == ["102"]

    by_last = service.list_participants(10, user_id=100, user_role="organizator", search="POPESCU")
    assert [p["ticketId"] for p in by_last["participants"]] == ["101"]

    by_email = service.list_participants(
        10, user_id=100, user_role="organizator", search="ana.popescu@"
    )
    assert [p["ticketId"] for p in by_email["participants"]] == ["101"]

    # Cancelled participant must not match search either
    cancelled_match = service.list_participants(
        10, user_id=100, user_role="organizator", search="Mihai"
    )
    assert cancelled_match["participants"] == []


def test_eveniment_fara_participanti_returneaza_lista_goala() -> None:
    service = ParticipantiService(_build_repo())

    result = service.list_participants(11, user_id=100, user_role="organizator")

    assert result == {"participants": [], "code": 200}


def test_validari_acces_doar_creator_si_admin() -> None:
    service = ParticipantiService(_build_repo())

    # Unauthenticated
    assert service.list_participants(10, user_id=None, user_role=None)["code"] == 401
    # Regular participant
    assert service.list_participants(10, user_id=1, user_role="participant")["code"] == 403
    # Different organizer (not the creator)
    assert service.list_participants(10, user_id=200, user_role="organizator")["code"] == 403
    # Non-existent event
    assert service.list_participants(999, user_id=100, user_role="organizator")["code"] == 404
    # Admin (can view any event)
    admin_res = service.list_participants(10, user_id=999, user_role="admin")
    assert admin_res["code"] == 200
    assert len(admin_res["participants"]) == 2


def test_api_route_participants_acces_si_filtrare(monkeypatch: Any) -> None:
    app = api_index.app
    app.config["TESTING"] = True

    def make_user(uid: int, email: str, role: str) -> User:
        return User(
            id=uid,
            email=email,
            password_hash=generate_password_hash("Parola123!"),
            first_name="Test",
            last_name=role.title(),
            role=role,
            status="activ",
        )

    users = [
        make_user(100, "creator@ubbcluj.ro", "organizator"),
        make_user(200, "alt-org@ubbcluj.ro", "organizator"),
        make_user(300, "student@ubbcluj.ro", "participant"),
        make_user(400, "admin@ubbcluj.ro", "admin"),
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

    repo = _build_repo()
    monkeypatch.setattr("backend.api.index.UserRepository", FakeUserRepo)
    monkeypatch.setattr("backend.server.routes.auth.UserRepository", FakeUserRepo)
    monkeypatch.setattr("backend.server.routes.organizer._participanti_repo", lambda: repo)
    monkeypatch.setattr(api_index, "supabase_client", None, raising=False)
    monkeypatch.setattr(api_index, "supabase", None, raising=False)

    client = app.test_client()

    # Unauthenticated -> 401
    assert client.get("/api/organizer/events/10/participants").status_code == 401

    # Regular participant -> 403
    client.post("/api/auth/login", json={"email": "student@ubbcluj.ro", "password": "Parola123!"})
    assert client.get("/api/organizer/events/10/participants").status_code == 403

    # Other organizer -> 403
    client.post("/api/auth/login", json={"email": "alt-org@ubbcluj.ro", "password": "Parola123!"})
    assert client.get("/api/organizer/events/10/participants").status_code == 403

    # Event creator -> 200 with active participants only
    client.post("/api/auth/login", json={"email": "creator@ubbcluj.ro", "password": "Parola123!"})
    res = client.get("/api/organizer/events/10/participants")
    assert res.status_code == 200
    body = res.get_json()
    assert len(body) == 2
    assert {p["email"] for p in body} == {
        "ana.popescu@stud.ubbcluj.ro",
        "stefan.ionescu@stud.ubbcluj.ro",
    }

    # Search via query param ?q=
    res_q = client.get("/api/organizer/events/10/participants?q=popescu")
    assert res_q.status_code == 200
    assert [p["firstName"] for p in res_q.get_json()] == ["Ana"]

    # Admin -> 200 on another organizer's event
    client.post("/api/auth/login", json={"email": "admin@ubbcluj.ro", "password": "Parola123!"})
    res_admin = client.get("/api/organizer/events/10/participants")
    assert res_admin.status_code == 200
    assert len(res_admin.get_json()) == 2

    # Non-existent event -> 404
    assert client.get("/api/organizer/events/999/participants").status_code == 404
