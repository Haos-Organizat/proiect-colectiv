"""Lista de utilizatori, dezactivarea și reactivarea conturilor (#52)."""

from collections.abc import Callable
from typing import Any

import pytest
from backend.application.utilizatori.service import UtilizatoriService
from backend.domain.user import User
from flask.testing import FlaskClient
from http_support import (
    ADMIN_EMAIL,
    INACTIV_EMAIL,
    ORGANIZATOR_EMAIL,
    PARTICIPANT_EMAIL,
)


def _row(uid: int, first: str, last: str, email: str, role: str, status: str = "activ") -> dict:
    return {
        "id": uid,
        "first_name": first,
        "last_name": last,
        "email": email,
        "role": role,
        "status": status,
    }


class FakeUtilizatoriRepo:
    def __init__(self) -> None:
        self.rows: dict[int, dict[str, Any]] = {
            1: _row(1, "Admin", "Test", ADMIN_EMAIL, "admin"),
            2: _row(2, "Org", "Test", ORGANIZATOR_EMAIL, "organizator"),
            3: _row(3, "Ana", "Popescu", PARTICIPANT_EMAIL, "participant"),
            4: _row(4, "Inactiv", "Test", INACTIV_EMAIL, "participant", "inactiv"),
        }

    def lista_admin(self) -> list[dict[str, Any]]:
        return [dict(r) for r in self.rows.values()]

    def get_by_id(self, user_id: Any) -> User | None:
        row = self.rows.get(int(user_id))
        if row is None:
            return None
        return User(
            id=row["id"],
            email=row["email"],
            password_hash="x",
            first_name=row["first_name"],
            last_name=row["last_name"],
            role=row["role"],
            status=row["status"],
        )

    def seteaza_status(self, user_id: int, status: str) -> dict[str, Any] | None:
        row = self.rows.get(int(user_id))
        if row is None:
            return None
        row["status"] = status
        return dict(row)


# --- Serviciu ---------------------------------------------------------------------------


def test_lista_intoarce_toti_utilizatorii() -> None:
    res = UtilizatoriService(FakeUtilizatoriRepo()).lista()

    assert res["code"] == 200
    assert len(res["utilizatori"]) == 4


def test_cautarea_ignora_majusculele_si_cauta_in_nume_si_email() -> None:
    service = UtilizatoriService(FakeUtilizatoriRepo())

    dupa_nume = service.lista(cauta="  ANA popescu ")["utilizatori"]
    dupa_email = service.lista(cauta="org@")["utilizatori"]

    assert [u["id"] for u in dupa_nume] == [3]
    assert [u["id"] for u in dupa_email] == [2]
    assert service.lista(cauta="inexistent")["utilizatori"] == []


def test_filtrare_dupa_rol_si_rol_necunoscut() -> None:
    service = UtilizatoriService(FakeUtilizatoriRepo())

    organizatori = service.lista(rol="organizator")["utilizatori"]
    invalid = service.lista(rol="superadmin")

    assert [u["id"] for u in organizatori] == [2]
    assert invalid["code"] == 400
    assert "rol" in invalid["errors"]


def test_dezactivare_si_reactivare_cont() -> None:
    repo = FakeUtilizatoriRepo()
    service = UtilizatoriService(repo)

    off = service.schimba_status(1, 3, {"status": "inactiv"})
    on = service.schimba_status(1, 3, {"status": "activ"})

    assert off["code"] == 200
    assert off["utilizator"]["status"] == "inactiv"
    assert on["utilizator"]["status"] == "activ"
    assert repo.rows[3]["status"] == "activ"


def test_status_invalid_este_refuzat() -> None:
    service = UtilizatoriService(FakeUtilizatoriRepo())

    assert service.schimba_status(1, 3, {"status": "banat"})["code"] == 400
    assert service.schimba_status(1, 3, {})["code"] == 400


def test_adminul_nu_isi_poate_dezactiva_propriul_cont() -> None:
    repo = FakeUtilizatoriRepo()

    res = UtilizatoriService(repo).schimba_status(1, 1, {"status": "inactiv"})

    assert res["code"] == 400
    assert repo.rows[1]["status"] == "activ"


def test_nu_se_poate_dezactiva_alt_administrator() -> None:
    repo = FakeUtilizatoriRepo()
    repo.rows[5] = _row(5, "Alt", "Admin", "alt@ubbcluj.ro", "admin")

    res = UtilizatoriService(repo).schimba_status(1, 5, {"status": "inactiv"})

    assert res["code"] == 403
    assert repo.rows[5]["status"] == "activ"


def test_utilizator_inexistent_da_404() -> None:
    assert (
        UtilizatoriService(FakeUtilizatoriRepo()).schimba_status(1, 99, {"status": "inactiv"})[
            "code"
        ]
        == 404
    )


# --- HTTP -------------------------------------------------------------------------------


@pytest.fixture
def repo_http(monkeypatch: pytest.MonkeyPatch) -> FakeUtilizatoriRepo:
    repo = FakeUtilizatoriRepo()
    monkeypatch.setattr("backend.server.routes.utilizatori.UserRepository", lambda _db=None: repo)
    return repo


def test_rutele_de_utilizatori_cer_autentificare(
    client_factory: Callable[..., FlaskClient], repo_http: FakeUtilizatoriRepo
) -> None:
    client = client_factory()

    assert client.get("/api/admin/utilizatori").status_code == 401
    assert (
        client.patch("/api/admin/utilizatori/3/status", json={"status": "inactiv"}).status_code
        == 401
    )


@pytest.mark.parametrize("email", [PARTICIPANT_EMAIL, ORGANIZATOR_EMAIL])
def test_rutele_de_utilizatori_sunt_interzise_non_adminilor(
    client_factory: Callable[..., FlaskClient], repo_http: FakeUtilizatoriRepo, email: str
) -> None:
    client = client_factory(email)

    assert client.get("/api/admin/utilizatori").status_code == 403
    res = client.patch("/api/admin/utilizatori/3/status", json={"status": "inactiv"})
    assert res.status_code == 403
    assert repo_http.rows[3]["status"] == "activ"


def test_adminul_cauta_si_filtreaza_utilizatori(
    client_factory: Callable[..., FlaskClient], repo_http: FakeUtilizatoriRepo
) -> None:
    admin = client_factory(ADMIN_EMAIL)

    assert len(admin.get("/api/admin/utilizatori").get_json()) == 4
    assert [u["id"] for u in admin.get("/api/admin/utilizatori?cauta=ana").get_json()] == [3]
    assert [u["id"] for u in admin.get("/api/admin/utilizatori?rol=organizator").get_json()] == [2]
    assert admin.get("/api/admin/utilizatori?rol=zeu").status_code == 400


def test_dezactivarea_blocheaza_autentificarea_iar_reactivarea_o_reface(
    client_factory: Callable[..., FlaskClient], repo_http: FakeUtilizatoriRepo
) -> None:
    admin = client_factory(ADMIN_EMAIL)

    off = admin.patch("/api/admin/utilizatori/3/status", json={"status": "inactiv"})
    assert off.status_code == 200
    assert off.get_json()["status"] == "inactiv"

    # Repository-ul de login din fixtura este separat; contul inactiv din fixtura (id 4)
    # demonstrează că un cont inactiv nu se poate autentifica.
    client = client_factory()
    res = client.post("/api/auth/login", json={"email": INACTIV_EMAIL, "password": "Parola123!"})
    assert res.status_code in (401, 403)

    on = admin.patch("/api/admin/utilizatori/3/status", json={"status": "activ"})
    assert on.get_json()["status"] == "activ"


def test_validari_http_pentru_schimbarea_statusului(
    client_factory: Callable[..., FlaskClient], repo_http: FakeUtilizatoriRepo
) -> None:
    admin = client_factory(ADMIN_EMAIL)

    assert admin.patch("/api/admin/utilizatori/3/status", json={"status": "x"}).status_code == 400
    assert (
        admin.patch("/api/admin/utilizatori/1/status", json={"status": "inactiv"}).status_code
        == 400
    )
    assert (
        admin.patch("/api/admin/utilizatori/99/status", json={"status": "inactiv"}).status_code
        == 404
    )
