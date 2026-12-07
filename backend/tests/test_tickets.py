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


# --- KAN-60 (#42) Scanarea biletelor la intrare ---------------------------------------


def _scan_repo() -> TicketRepository:
    repo = TicketRepository(supabase_client=None)
    repo.add_local_event(
        {
            "id": 10,
            "title": "Hackathon UniConnect",
            "start_time": FUTURE,
            "location": "FSEGA, Cluj-Napoca",
            "status": "activ",
            "organizer_id": 3,
        }
    )
    repo.add_local_event(
        {
            "id": 20,
            "title": "Alt Eveniment",
            "start_time": FUTURE,
            "location": "Casa de Cultură",
            "status": "activ",
            "organizer_id": 4,
        }
    )
    repo.add_local_user(2, "Maria Popescu")
    repo.add_local_user(6, "Ion Ionescu")
    repo.add_local_user(7, "Elena Rusu")

    repo.add_local(
        {
            "id": 101,
            "user_id": 2,
            "event_id": 10,
            "code": "UC-AAAA-1111-BBBB",
            "status": "activa",
            "purchased_at": "2026-12-01T10:00:00+00:00",
        }
    )
    repo.add_local(
        {
            "id": 102,
            "user_id": 6,
            "event_id": 10,
            "code": "UC-CCCC-2222-DDDD",
            "status": "anulata",
            "purchased_at": "2026-12-01T11:00:00+00:00",
        }
    )
    repo.add_local(
        {
            "id": 103,
            "user_id": 7,
            "event_id": 10,
            "code": "UC-EEEE-3333-FFFF",
            "status": "activa",
            "purchased_at": "2026-12-01T12:00:00+00:00",
        }
    )
    repo.add_local(
        {
            "id": 201,
            "user_id": 2,
            "event_id": 20,
            "code": "UC-XXXX-9999-YYYY",
            "status": "activa",
            "purchased_at": "2026-12-01T13:00:00+00:00",
        }
    )
    return repo


def test_scan_summary_numara_prezenti_si_total_inscrisi_fara_anulate() -> None:
    repo = _scan_repo()
    service = TicketService(repo)

    res = service.get_scan_summary(10, user_id=3, user_role="organizator")

    assert res["code"] == 200
    summary = res["summary"]
    assert summary["event"]["title"] == "Hackathon UniConnect"
    assert summary["checkedIn"] == 0
    # 2 bilete active + 1 anulat -> totalRegistered = 2
    assert summary["totalRegistered"] == 2


def test_scan_toate_cele_5_rezultate_si_normalizare_cod() -> None:
    repo = _scan_repo()
    service = TicketService(repo)

    # 1. Valid (acceptă litere mici și spații introduse manual)
    r_valid = service.scan_ticket(10, "  uc-aaaa-1111-bbbb ", user_id=3, user_role="organizator")
    assert r_valid["code"] == 200
    body_valid = r_valid["result"]
    assert body_valid["outcome"] == "valid"
    assert body_valid["holderName"] == "Maria Popescu"
    assert body_valid["code"] == "UC-AAAA-1111-BBBB"
    assert body_valid["scannedAt"] is not None
    assert body_valid["checkedIn"] == 1
    assert body_valid["totalRegistered"] == 2
    assert repo.get_by_id(101)["status"] == "folosita"

    # 2. Deja folosit -> întoarce ora scanării și nu incrementează contorul
    r_used = service.scan_ticket(10, "UC-AAAA-1111-BBBB", user_id=3, user_role="organizator")
    assert r_used["code"] == 200
    body_used = r_used["result"]
    assert body_used["outcome"] == "already_used"
    assert body_used["holderName"] == "Maria Popescu"
    assert body_used["scannedAt"] == body_valid["scannedAt"]
    assert body_used["checkedIn"] == 1
    assert body_used["totalRegistered"] == 2

    # 3. Anulat
    r_cancelled = service.scan_ticket(10, "UC-CCCC-2222-DDDD", user_id=3, user_role="organizator")
    assert r_cancelled["code"] == 200
    assert r_cancelled["result"]["outcome"] == "cancelled"
    assert r_cancelled["result"]["checkedIn"] == 1

    # 4. Alt eveniment (biletul rămâne nealterat!)
    r_wrong = service.scan_ticket(10, "UC-XXXX-9999-YYYY", user_id=3, user_role="organizator")
    assert r_wrong["code"] == 200
    assert r_wrong["result"]["outcome"] == "wrong_event"
    assert repo.get_by_id(201)["status"] == "activa"

    # 5. Invalid (cod inexistent)
    r_invalid = service.scan_ticket(10, "UC-0000-0000-0000", user_id=3, user_role="organizator")
    assert r_invalid["code"] == 200
    assert r_invalid["result"]["outcome"] == "invalid"

    # 6. Cod gol -> 422
    r_empty = service.scan_ticket(10, "   ", user_id=3, user_role="organizator")
    assert r_empty["code"] == 422


def test_scan_concurent_de_pe_mai_multe_dispozitive_valideaza_o_singura_data() -> None:
    import threading
    from concurrent.futures import ThreadPoolExecutor

    repo = _scan_repo()
    service = TicketService(repo)
    workers = 8
    barrier = threading.Barrier(workers)

    def attempt() -> dict[str, Any]:
        barrier.wait()
        return service.scan_ticket(10, "UC-AAAA-1111-BBBB", user_id=3, user_role="organizator")[
            "result"
        ]

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(lambda _: attempt(), range(workers)))

    valid_results = [r for r in results if r["outcome"] == "valid"]
    used_results = [r for r in results if r["outcome"] == "already_used"]
    assert len(valid_results) == 1
    assert len(used_results) == workers - 1
    scanned_at = valid_results[0]["scannedAt"]
    assert all(r["scannedAt"] == scanned_at for r in used_results)
    assert repo.get_event_for_scan(10)["checked_in"] == 1


def test_api_scan_permisiuni_creator_admin_si_alt_organizator(monkeypatch: Any) -> None:
    app = api_index.app
    app.config["TESTING"] = True

    def make_user(uid: int, email: str, role: str) -> User:
        return User(
            id=uid,
            email=email,
            password_hash=generate_password_hash("Parola123!"),
            first_name=role.capitalize(),
            last_name="Test",
            role=role,
            status="activ",
        )

    users = [
        make_user(2, "student@ubbcluj.ro", "participant"),
        make_user(3, "org@ubbcluj.ro", "organizator"),
        make_user(4, "alt.org@ubbcluj.ro", "organizator"),
        make_user(5, "admin@ubbcluj.ro", "admin"),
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

    repo = _scan_repo()
    monkeypatch.setattr("backend.api.index.UserRepository", FakeUserRepo)
    monkeypatch.setattr("backend.server.routes.auth.UserRepository", FakeUserRepo)
    monkeypatch.setattr("backend.server.routes.organizer.TicketRepository", lambda _db=None: repo)
    monkeypatch.setattr(api_index, "supabase_client", None, raising=False)
    monkeypatch.setattr(api_index, "supabase", None, raising=False)

    client = app.test_client()

    # Neautentificat -> 401
    assert client.get("/api/organizer/events/10/scan").status_code == 401
    assert (
        client.post("/api/organizer/events/10/scan", json={"code": "UC-AAAA-1111-BBBB"}).status_code
        == 401
    )

    # Participant -> 403
    client.post("/api/auth/login", json={"email": "student@ubbcluj.ro", "password": "Parola123!"})
    assert client.get("/api/organizer/events/10/scan").status_code == 403
    assert (
        client.post("/api/organizer/events/10/scan", json={"code": "UC-AAAA-1111-BBBB"}).status_code
        == 403
    )
    client.post("/api/auth/logout")

    # Alt organizator (nu e creatorul evenimentului 10) -> 403
    client.post("/api/auth/login", json={"email": "alt.org@ubbcluj.ro", "password": "Parola123!"})
    assert client.get("/api/organizer/events/10/scan").status_code == 403
    assert (
        client.post("/api/organizer/events/10/scan", json={"code": "UC-AAAA-1111-BBBB"}).status_code
        == 403
    )
    client.post("/api/auth/logout")

    # Creatorul evenimentului -> 200
    client.post("/api/auth/login", json={"email": "org@ubbcluj.ro", "password": "Parola123!"})
    res_summary = client.get("/api/organizer/events/10/scan")
    assert res_summary.status_code == 200
    assert res_summary.get_json()["checkedIn"] == 0
    assert res_summary.get_json()["totalRegistered"] == 2

    res_scan = client.post("/api/organizer/events/10/scan", json={"code": "UC-AAAA-1111-BBBB"})
    assert res_scan.status_code == 200
    assert res_scan.get_json()["outcome"] == "valid"
    assert res_scan.get_json()["checkedIn"] == 1

    # Eveniment inexistent -> 404
    assert client.get("/api/organizer/events/9999/scan").status_code == 404
    client.post("/api/auth/logout")

    # Admin poate scana biletele oricărui eveniment -> 200
    client.post("/api/auth/login", json={"email": "admin@ubbcluj.ro", "password": "Parola123!"})
    res_admin = client.post("/api/organizer/events/10/scan", json={"code": "UC-EEEE-3333-FFFF"})
    assert res_admin.status_code == 200
    assert res_admin.get_json()["outcome"] == "valid"
    assert res_admin.get_json()["holderName"] == "Elena Rusu"
    assert res_admin.get_json()["checkedIn"] == 2


def test_scan_refuzat_pentru_eveniment_anulat(monkeypatch: Any) -> None:
    repo = _scan_repo()
    repo.add_local_event(
        {
            "id": 30,
            "title": "Concert Anulat",
            "start_time": FUTURE,
            "location": "Cluj-Napoca",
            "status": "anulat",
            "organizer_id": 3,
        }
    )
    repo.add_local(
        {
            "id": 301,
            "user_id": 2,
            "event_id": 30,
            "code": "UC-ANUL-3030-ZZZZ",
            "status": "activa",
            "purchased_at": "2026-12-01T10:00:00+00:00",
        }
    )
    service = TicketService(repo)

    # Biletul rămâne cu status 'activa', dar scanarea este refuzată cu 409
    res = service.scan_ticket(30, "UC-ANUL-3030-ZZZZ", user_id=3, user_role="organizator")
    assert res["code"] == 409
    assert res["error"]["code"] == "event_cancelled"
    assert repo.get_by_id(301)["status"] == "activa"
    assert repo.get_event_for_scan(30)["checked_in"] == 0

    # Summary-ul întoarce status == 'cancelled' ca UI-ul să blocheze scanarea
    summary = service.get_scan_summary(30, user_id=3, user_role="organizator")
    assert summary["code"] == 200
    assert summary["summary"]["event"]["status"] == "cancelled"

    # Și prin API HTTP -> 409
    app = api_index.app
    app.config["TESTING"] = True
    org = User(
        id=3,
        email="org@ubbcluj.ro",
        password_hash=generate_password_hash("Parola123!"),
        first_name="Org",
        last_name="Test",
        role="organizator",
        status="activ",
    )

    class FakeUserRepo:
        def __init__(self, _db: Any = None) -> None:
            pass

        def get_by_id(self, uid: int) -> User | None:
            return org if int(uid) == 3 else None

        def get_by_email(self, email: str) -> User | None:
            return org if email == org.email else None

    monkeypatch.setattr("backend.api.index.UserRepository", FakeUserRepo)
    monkeypatch.setattr("backend.server.routes.auth.UserRepository", FakeUserRepo)
    monkeypatch.setattr("backend.server.routes.organizer.TicketRepository", lambda _db=None: repo)
    monkeypatch.setattr(api_index, "supabase_client", None, raising=False)
    monkeypatch.setattr(api_index, "supabase", None, raising=False)

    client = app.test_client()
    client.post("/api/auth/login", json={"email": "org@ubbcluj.ro", "password": "Parola123!"})
    res_http = client.post("/api/organizer/events/30/scan", json={"code": "UC-ANUL-3030-ZZZZ"})
    assert res_http.status_code == 409
    assert res_http.get_json()["error"]["code"] == "event_cancelled"
    assert repo.get_by_id(301)["status"] == "activa"
