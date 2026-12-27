"""KAN-72 (#54) In-app notifications tests."""

from datetime import datetime, timedelta
from typing import Any

import backend.api.index as api_index
from backend.application.cereri_organizator.service import CereriOrganizatorService
from backend.application.evenimente.service import EvenimentService
from backend.application.notificari.service import NotificariService
from backend.domain.eveniment import Eveniment
from backend.domain.user import User
from backend.infrastructure.evenimente_repository import EvenimentRepository
from backend.infrastructure.notificari_repository import NotificariRepository
from werkzeug.security import generate_password_hash


def _viitor(days: int = 10, hour: int = 18) -> str:
    dt = (datetime.now() + timedelta(days=days)).replace(
        hour=hour, minute=0, second=0, microsecond=0
    )
    return dt.strftime("%Y-%m-%dT%H:%M:%S+00:00")


def _make_user(uid: int, email: str, role: str, first: str = "Test", last: str = "User") -> User:
    return User(
        id=uid,
        email=email,
        password_hash=generate_password_hash("Parola123!"),
        first_name=first,
        last_name=last,
        role=role,
        status="activ",
    )


def _client_cu_notificari(
    monkeypatch: Any,
    ev_repo: EvenimentRepository,
    notif_repo: NotificariRepository,
) -> Any:
    app = api_index.app
    app.config["TESTING"] = True

    users = [
        _make_user(2, "student@ubbcluj.ro", "participant", "Ana", "Student"),
        _make_user(3, "org@ubbcluj.ro", "organizator", "Vlad", "Org"),
        _make_user(4, "other@ubbcluj.ro", "participant", "Ion", "Other"),
        _make_user(5, "admin@ubbcluj.ro", "admin", "Maria", "Admin"),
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
        "backend.server.routes.evenimente.EvenimentRepository", lambda _db=None: ev_repo
    )
    monkeypatch.setattr(
        "backend.server.routes.evenimente.NotificariRepository", lambda _db=None: notif_repo
    )
    monkeypatch.setattr("backend.server.routes.organizer_edit._repo", lambda: ev_repo)
    monkeypatch.setattr(
        "backend.server.routes.organizer_edit.NotificariRepository", lambda _db=None: notif_repo
    )
    monkeypatch.setattr(
        "backend.server.routes.notificari.NotificariRepository", lambda _db=None: notif_repo
    )
    monkeypatch.setattr("backend.application.evenimente.service.send_email", lambda **_kwargs: None)
    monkeypatch.setattr(api_index, "supabase_client", None, raising=False)
    monkeypatch.setattr(api_index, "supabase", None, raising=False)
    return app.test_client()


def _login(client: Any, email: str) -> None:
    res = client.post("/api/auth/login", json={"email": email, "password": "Parola123!"})
    assert res.status_code == 200


class FakeCereriRepo:
    def __init__(self) -> None:
        self.cereri: dict[int, dict[str, Any]] = {}
        self._next_id = 1

    def ultima_cerere(self, user_id: int) -> dict[str, Any] | None:
        matching = [c for c in self.cereri.values() if int(c["user_id"]) == int(user_id)]
        return matching[-1] if matching else None

    def nume_organizatie_folosit(self, nume: str) -> bool:
        return any(
            c["organization_name"].lower() == nume.lower() and c["status"] != "respinsa"
            for c in self.cereri.values()
        )

    def creeaza(self, user_id: int, nume: str, mesaj: str | None) -> dict[str, Any]:
        cid = self._next_id
        self._next_id += 1
        row = {
            "id": cid,
            "user_id": int(user_id),
            "organization_name": nume,
            "message": mesaj,
            "status": "in_asteptare",
            "rejection_reason": None,
            "created_at": datetime.now().isoformat(),
        }
        self.cereri[cid] = row
        return dict(row)

    def lista(self, status: str) -> list[dict[str, Any]]:
        return [dict(c) for c in self.cereri.values() if c["status"] == status]

    def utilizatori(self, _ids: list[int]) -> dict[int, dict[str, Any]]:
        return {}

    def numar_in_asteptare(self) -> int:
        return sum(1 for c in self.cereri.values() if c["status"] == "in_asteptare")

    def gaseste(self, cerere_id: int) -> dict[str, Any] | None:
        row = self.cereri.get(int(cerere_id))
        return dict(row) if row is not None else None

    def aproba(self, cerere_id: int) -> str:
        row = self.cereri.get(int(cerere_id))
        if row is None:
            return "negasita"
        if row["status"] != "in_asteptare":
            return "deja_rezolvata"
        row["status"] = "aprobata"
        return "aprobata"

    def respinge(self, cerere_id: int, motiv: str | None) -> bool:
        row = self.cereri.get(int(cerere_id))
        if row is None or row["status"] != "in_asteptare":
            return False
        row["status"] = "respinsa"
        row["rejection_reason"] = motiv
        return True


def test_api_notificari_requires_auth(monkeypatch: Any) -> None:
    client = _client_cu_notificari(monkeypatch, EvenimentRepository(), NotificariRepository())

    assert client.get("/api/notificari").status_code == 401
    assert client.patch("/api/notificari/1/citita").status_code == 401
    assert client.post("/api/notificari/citeste-toate").status_code == 401


def test_api_notificari_isolation_empty_and_persistence(monkeypatch: Any) -> None:
    notif_repo = NotificariRepository()
    client = _client_cu_notificari(monkeypatch, EvenimentRepository(), notif_repo)

    # Empty state for authenticated user
    _login(client, "student@ubbcluj.ro")
    empty = client.get("/api/notificari")
    assert empty.status_code == 200
    assert empty.get_json() == {"notificari": [], "necitite": 0}
    client.post("/api/auth/logout")

    # Create notifications for user 2 and user 4
    notif_repo.create_many(
        [
            {
                "user_id": 2,
                "type": "eveniment_modificat",
                "message": "First for Ana",
                "link": "/events/10",
            },
            {
                "user_id": 2,
                "type": "eveniment_anulat",
                "message": "Second for Ana",
                "link": "/events/11",
            },
            {
                "user_id": 4,
                "type": "cerere_aprobata",
                "message": "Only for Ion",
                "link": "/profile",
            },
        ]
    )

    # User 2 sees only own notifications, newest first (id=2 before id=1)
    _login(client, "student@ubbcluj.ro")
    res_ana = client.get("/api/notificari").get_json()
    assert res_ana["necitite"] == 2
    assert [n["id"] for n in res_ana["notificari"]] == [2, 1]
    assert [n["mesaj"] for n in res_ana["notificari"]] == ["Second for Ana", "First for Ana"]

    # User 2 cannot mark user 4's notification (id=3) as read
    assert client.patch("/api/notificari/3/citita").status_code == 404

    # Mark one read and verify it persists across logout/login
    mark = client.patch("/api/notificari/2/citita")
    assert mark.status_code == 200
    assert mark.get_json()["citita"] is True
    client.post("/api/auth/logout")

    _login(client, "student@ubbcluj.ro")
    after_relogin = client.get("/api/notificari").get_json()
    assert after_relogin["necitite"] == 1
    assert after_relogin["notificari"][0]["id"] == 2
    assert after_relogin["notificari"][0]["citita"] is True
    assert after_relogin["notificari"][1]["citita"] is False

    # Mark all read only affects user 2, not user 4
    mark_all = client.post("/api/notificari/citeste-toate")
    assert mark_all.status_code == 200
    assert mark_all.get_json() == {"actualizate": 1, "necitite": 0}
    client.post("/api/auth/logout")

    _login(client, "other@ubbcluj.ro")
    res_ion = client.get("/api/notificari").get_json()
    assert res_ion["necitite"] == 1
    assert [n["mesaj"] for n in res_ion["notificari"]] == ["Only for Ion"]


def test_cereri_organizator_create_approve_reject_notifications() -> None:
    cereri_repo = FakeCereriRepo()
    notif_repo = NotificariRepository()
    notif_repo.set_local_admins([5, 6])
    notif_service = NotificariService(notif_repo)
    service = CereriOrganizatorService(cereri_repo, notificari_service=notif_service)

    participant = _make_user(2, "student@ubbcluj.ro", "participant", "Ana", "Pop")

    # 1. Submit request -> active admins receive cerere_noua linking to /admin/cereri
    created = service.trimite_cerere(
        participant, {"organization_name": "Club AI", "message": "Vrem sa organizam workshop-uri."}
    )
    assert created["code"] == 201
    for admin_id in (5, 6):
        admin_notifs = notif_repo.list_by_user(admin_id)
        assert len(admin_notifs) == 1
        assert admin_notifs[0]["type"] == "cerere_noua"
        assert admin_notifs[0]["link"] == "/admin/cereri"
        assert "Club AI" in admin_notifs[0]["message"]
        assert "Ana Pop" in admin_notifs[0]["message"]

    # 2. Approve request -> requester receives cerere_aprobata linking to /profile
    approved = service.aproba(created["cerere"]["id"])
    assert approved["code"] == 200
    user_notifs = notif_repo.list_by_user(2)
    assert len(user_notifs) == 1
    assert user_notifs[0]["type"] == "cerere_aprobata"
    assert user_notifs[0]["link"] == "/profile"
    assert "Club AI" in user_notifs[0]["message"]

    # 3. Second request rejected with reason -> requester receives cerere_respinsa with reason
    created2 = service.trimite_cerere(participant, {"organization_name": "Club Robotics"})
    assert created2["code"] == 201
    rejected = service.respinge(
        created2["cerere"]["id"], {"motiv": "Lipseste descrierea activitatii."}
    )
    assert rejected["code"] == 200
    user_notifs_after = notif_repo.list_by_user(2)
    assert user_notifs_after[0]["type"] == "cerere_respinsa"
    assert user_notifs_after[0]["link"] == "/profile"
    assert "Club Robotics" in user_notifs_after[0]["message"]
    assert "Lipseste descrierea activitatii." in user_notifs_after[0]["message"]


def test_eveniment_edit_and_cancel_notifications_via_api(monkeypatch: Any) -> None:
    initial_iso = _viitor(days=10, hour=18)
    new_iso = _viitor(days=12, hour=20)

    ev_repo = EvenimentRepository()
    ev_repo.save(
        Eveniment(
            id=None,
            titlu="Tech Summit",
            descriere="Initial description.",
            categorie="IT",
            data_ora=initial_iso,
            loc="FSEGA Room 1, Cluj-Napoca",
            numar_locuri=100,
            organizatie_id=3,
            creator_id=3,
            status="activ",
        )
    )
    ev_repo.save(
        Eveniment(
            id=None,
            titlu="Music Night",
            descriere="Second event.",
            categorie="cultură",
            data_ora=initial_iso,
            loc="Central Park, Cluj-Napoca",
            numar_locuri=100,
            organizatie_id=3,
            creator_id=3,
            status="activ",
        )
    )
    # Active ticket for user 2, cancelled ticket for user 4 on both events
    for event_id in (1, 2):
        ev_repo.add_inscriere({"event_id": event_id, "user_id": 2, "status": "activa"})
        ev_repo.add_inscriere({"event_id": event_id, "user_id": 4, "status": "anulata"})

    notif_repo = NotificariRepository()
    client = _client_cu_notificari(monkeypatch, ev_repo, notif_repo)

    _login(client, "org@ubbcluj.ro")

    # Description-only edit -> no notifications
    res_desc = client.patch(
        "/api/organizer/events/1", json={"description": "Updated description only."}
    )
    assert res_desc.status_code == 200
    assert notif_repo.list_by_user(2) == []
    assert notif_repo.list_by_user(4) == []

    # Location + date edit -> only active user 2 gets notification with /events/1
    res_edit = client.patch(
        "/api/organizer/events/1",
        json={"startsAt": new_iso, "venue": "Main Hall", "city": "Cluj-Napoca"},
    )
    assert res_edit.status_code == 200
    ana_notifs = notif_repo.list_by_user(2)
    assert len(ana_notifs) == 1
    assert ana_notifs[0]["type"] == "eveniment_modificat"
    assert ana_notifs[0]["link"] == "/events/1"
    assert "Main Hall, Cluj-Napoca" in ana_notifs[0]["message"]
    assert notif_repo.list_by_user(4) == []

    # Cancel event 1 via POST /api/evenimente/1/anulare
    res_cancel1 = client.post("/api/evenimente/1/anulare")
    assert res_cancel1.status_code == 200
    ana_notifs_after = notif_repo.list_by_user(2)
    assert len(ana_notifs_after) == 2
    assert ana_notifs_after[0]["type"] == "eveniment_anulat"
    assert ana_notifs_after[0]["link"] == "/events/1"
    assert "Tech Summit" in ana_notifs_after[0]["message"]
    assert notif_repo.list_by_user(4) == []

    # Cancel event 2 via PATCH /api/organizer/events/2 {status: "cancelled"}
    res_cancel2 = client.patch("/api/organizer/events/2", json={"status": "cancelled"})
    assert res_cancel2.status_code == 200
    ana_notifs_final = notif_repo.list_by_user(2)
    assert len(ana_notifs_final) == 3
    assert ana_notifs_final[0]["type"] == "eveniment_anulat"
    assert ana_notifs_final[0]["link"] == "/events/2"
    assert "Music Night" in ana_notifs_final[0]["message"]
    assert notif_repo.list_by_user(4) == []


def test_notifications_failures_are_non_blocking() -> None:
    class FailingNotifRepo(NotificariRepository):
        def get_admin_ids(self) -> list[int]:
            raise RuntimeError("DB down")

        def create_many(self, _rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
            raise RuntimeError("DB down")

    notif_service = NotificariService(FailingNotifRepo())

    # Organizer request flows remain unaffected
    cereri_repo = FakeCereriRepo()
    cereri_service = CereriOrganizatorService(cereri_repo, notificari_service=notif_service)
    participant = _make_user(2, "student@ubbcluj.ro", "participant")
    created = cereri_service.trimite_cerere(participant, {"organization_name": "Safe Org"})
    assert created["code"] == 201
    assert cereri_service.aproba(created["cerere"]["id"])["code"] == 200

    # Event edit/cancel flows remain unaffected
    ev_repo = EvenimentRepository()
    ev_repo.save(
        Eveniment(
            id=None,
            titlu="Resilient Event",
            descriere="Desc",
            categorie="IT",
            data_ora=_viitor(),
            loc="Cluj-Napoca",
            numar_locuri=20,
            organizatie_id=3,
            creator_id=3,
            status="activ",
        )
    )
    ev_repo.add_inscriere({"event_id": 1, "user_id": 2, "status": "activa"})
    ev_service = EvenimentService(
        ev_repo, email_sender=lambda **_k: None, notificari_service=notif_service
    )
    assert (
        ev_service.update_eveniment(1, {"loc": "New Place"}, user_id=3, user_role="organizator")[
            "code"
        ]
        == 200
    )
    assert ev_service.anuleaza_eveniment(1, user_id=3, user_role="organizator")["code"] == 200


def test_repository_get_participanti_activi_ids_queries_supabase_and_deduplicates() -> None:
    captured: dict[str, Any] = {}

    class FakeQuery:
        def select(self, cols: str) -> "FakeQuery":
            captured["select"] = cols
            return self

        def eq(self, col: str, val: Any) -> "FakeQuery":
            captured["eq"] = (col, val)
            return self

        def in_(self, col: str, vals: list[str]) -> "FakeQuery":
            captured["in_"] = (col, vals)
            return self

        def execute(self) -> Any:
            class Resp:
                def __init__(self) -> None:
                    self.data = [
                        {"user_id": 10, "status": "activa"},
                        {"user_id": 10, "status": "folosita"},
                        {"user_id": 11, "status": "utilizata"},
                        {"user_id": 12, "status": "anulata"},
                    ]

            return Resp()

    class FakeSupabase:
        def table(self, name: str) -> FakeQuery:
            captured["table"] = name
            return FakeQuery()

    repo = EvenimentRepository(FakeSupabase())
    ids = repo.get_participanti_activi_ids(77)

    assert captured["table"] == "tickets"
    assert captured["eq"] == ("event_id", 77)
    assert captured["in_"] == ("status", ["activa", "folosita", "utilizata"])
    assert ids == [10, 11]
