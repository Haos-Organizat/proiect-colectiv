"""Cererea de cont de organizator și aprobarea/respingerea ei de către admin (#52)."""

from collections.abc import Callable
from typing import Any

import pytest
from backend.application.cereri_organizator.service import (
    MAX_MESAJ,
    MAX_NUME_ORGANIZATIE,
    CereriOrganizatorService,
)
from backend.domain.user import User
from flask.testing import FlaskClient
from http_support import ADMIN_EMAIL, ORGANIZATOR_EMAIL, PARTICIPANT_EMAIL


class FakeCereriRepo:
    """Repository în memorie care respectă protocolul CereriRepository."""

    def __init__(self) -> None:
        self.cereri: list[dict[str, Any]] = []
        self.utilizatori_db: dict[int, dict[str, Any]] = {
            3: {"id": 3, "first_name": "Ana", "last_name": "Test", "email": PARTICIPANT_EMAIL}
        }

    def ultima_cerere(self, user_id: int) -> dict[str, Any] | None:
        proprii = [c for c in self.cereri if c["user_id"] == user_id]
        return proprii[-1] if proprii else None

    def nume_organizatie_folosit(self, nume: str) -> bool:
        return any(
            c["organization_name"].casefold() == nume.casefold() and c["status"] != "respinsa"
            for c in self.cereri
        )

    def creeaza(self, user_id: int, nume: str, mesaj: str | None) -> dict[str, Any]:
        cerere = {
            "id": len(self.cereri) + 1,
            "user_id": user_id,
            "organization_name": nume,
            "message": mesaj,
            "status": "in_asteptare",
            "rejection_reason": None,
            "created_at": "2026-12-01T10:00:00+00:00",
        }
        self.cereri.append(cerere)
        return cerere

    def lista(self, status: str) -> list[dict[str, Any]]:
        return [c for c in self.cereri if c["status"] == status]

    def utilizatori(self, ids: list[int]) -> dict[int, dict[str, Any]]:
        return {i: self.utilizatori_db[i] for i in ids if i in self.utilizatori_db}

    def numar_in_asteptare(self) -> int:
        return len(self.lista("in_asteptare"))

    def gaseste(self, cerere_id: int) -> dict[str, Any] | None:
        return next((c for c in self.cereri if c["id"] == cerere_id), None)

    def aproba(self, cerere_id: int) -> str:
        cerere = self.gaseste(cerere_id)
        if cerere is None:
            return "negasita"
        if cerere["status"] != "in_asteptare":
            return "rezolvata"
        cerere["status"] = "aprobata"
        return "aprobata"

    def respinge(self, cerere_id: int, motiv: str | None) -> bool:
        cerere = self.gaseste(cerere_id)
        if cerere is None or cerere["status"] != "in_asteptare":
            return False
        cerere["status"] = "respinsa"
        cerere["rejection_reason"] = motiv
        return True


def _participant(uid: int = 3) -> User:
    return User(id=uid, email="p@ubbcluj.ro", password_hash="x", first_name="P", last_name="T")


# --- Serviciu: trimiterea cererii ------------------------------------------------------


def test_participantul_trimite_cerere_valida() -> None:
    repo = FakeCereriRepo()

    res = CereriOrganizatorService(repo).trimite_cerere(
        _participant(), {"organization_name": "  Liga Studenților  ", "message": "Salut"}
    )

    assert res["code"] == 201
    assert res["cerere"]["organization_name"] == "Liga Studenților"
    assert res["cerere"]["status"] == "in_asteptare"
    assert len(repo.cereri) == 1


def test_numele_organizatiei_este_obligatoriu() -> None:
    res = CereriOrganizatorService(FakeCereriRepo()).trimite_cerere(
        _participant(), {"organization_name": "   "}
    )

    assert res["code"] == 400
    assert "organization_name" in res["errors"]


def test_limite_de_lungime_pentru_nume_si_mesaj() -> None:
    res = CereriOrganizatorService(FakeCereriRepo()).trimite_cerere(
        _participant(),
        {"organization_name": "a" * (MAX_NUME_ORGANIZATIE + 1), "message": "m" * (MAX_MESAJ + 1)},
    )

    assert res["code"] == 400
    assert set(res["errors"]) == {"organization_name", "message"}


def test_mesajul_este_optional() -> None:
    repo = FakeCereriRepo()

    res = CereriOrganizatorService(repo).trimite_cerere(_participant(), {"organization_name": "X"})

    assert res["code"] == 201
    assert repo.cereri[0]["message"] is None


@pytest.mark.parametrize("rol", ["organizator", "admin"])
def test_doar_participantii_pot_cere_cont_de_organizator(rol: str) -> None:
    user = _participant()
    user.role = rol

    res = CereriOrganizatorService(FakeCereriRepo()).trimite_cerere(
        user, {"organization_name": "X"}
    )

    assert res["code"] == 409


def test_nu_poti_avea_doua_cereri_in_asteptare() -> None:
    service = CereriOrganizatorService(FakeCereriRepo())
    assert service.trimite_cerere(_participant(), {"organization_name": "A"})["code"] == 201

    res = service.trimite_cerere(_participant(), {"organization_name": "B"})

    assert res["code"] == 409


def test_nume_de_organizatie_duplicat_este_refuzat_dar_reutilizabil_dupa_respingere() -> None:
    repo = FakeCereriRepo()
    service = CereriOrganizatorService(repo)
    assert service.trimite_cerere(_participant(3), {"organization_name": "Liga"})["code"] == 201

    duplicat = service.trimite_cerere(_participant(4), {"organization_name": "liga"})
    assert duplicat["code"] == 409
    assert "organization_name" in duplicat["errors"]

    service.respinge(1, {})
    assert service.trimite_cerere(_participant(4), {"organization_name": "liga"})["code"] == 201


def test_dupa_respingere_utilizatorul_poate_trimite_o_noua_cerere() -> None:
    service = CereriOrganizatorService(FakeCereriRepo())
    service.trimite_cerere(_participant(), {"organization_name": "A"})
    service.respinge(1, {"motiv": "Incomplet"})

    assert service.trimite_cerere(_participant(), {"organization_name": "B"})["code"] == 201


def test_cererea_mea_intoarce_ultima_cerere_sau_none() -> None:
    service = CereriOrganizatorService(FakeCereriRepo())
    assert service.cererea_mea(3) is None

    service.trimite_cerere(_participant(), {"organization_name": "A"})

    assert service.cererea_mea(3)["organization_name"] == "A"


# --- Serviciu: lista, aprobare, respingere ----------------------------------------------


def test_lista_admin_filtreaza_dupa_status_si_ataseaza_solicitantul() -> None:
    repo = FakeCereriRepo()
    service = CereriOrganizatorService(repo)
    service.trimite_cerere(_participant(), {"organization_name": "A"})

    asteptare = service.lista_pentru_admin("in_asteptare")
    aprobate = service.lista_pentru_admin("aprobata")

    assert asteptare["code"] == 200
    assert asteptare["cereri"][0]["user_name"] == "Ana Test"
    assert asteptare["cereri"][0]["user_email"] == PARTICIPANT_EMAIL
    assert aprobate["cereri"] == []
    assert service.numar_in_asteptare() == 1


def test_lista_admin_refuza_status_necunoscut() -> None:
    assert CereriOrganizatorService(FakeCereriRepo()).lista_pentru_admin("x")["code"] == 400


def test_aprobarea_marcheaza_cererea_aprobata() -> None:
    repo = FakeCereriRepo()
    service = CereriOrganizatorService(repo)
    service.trimite_cerere(_participant(), {"organization_name": "A"})

    res = service.aproba(1)

    assert res["code"] == 200
    assert res["cerere"]["status"] == "aprobata"
    assert service.numar_in_asteptare() == 0


def test_aprobarea_si_respingerea_unei_cereri_inexistente_dau_404() -> None:
    service = CereriOrganizatorService(FakeCereriRepo())

    assert service.aproba(99)["code"] == 404
    assert service.respinge(99, {})["code"] == 404


def test_o_cerere_rezolvata_nu_mai_poate_fi_aprobata_sau_respinsa() -> None:
    service = CereriOrganizatorService(FakeCereriRepo())
    service.trimite_cerere(_participant(), {"organization_name": "A"})
    service.aproba(1)

    assert service.aproba(1)["code"] == 409
    assert service.respinge(1, {})["code"] == 409


def test_respingerea_salveaza_motivul() -> None:
    service = CereriOrganizatorService(FakeCereriRepo())
    service.trimite_cerere(_participant(), {"organization_name": "A"})

    res = service.respinge(1, {"motiv": "  Date incomplete  "})

    assert res["code"] == 200
    assert res["cerere"]["status"] == "respinsa"
    assert res["cerere"]["rejection_reason"] == "Date incomplete"


def test_motivul_respingerii_are_limita_de_lungime() -> None:
    service = CereriOrganizatorService(FakeCereriRepo())
    service.trimite_cerere(_participant(), {"organization_name": "A"})

    res = service.respinge(1, {"motiv": "m" * (MAX_MESAJ + 1)})

    assert res["code"] == 400
    assert "motiv" in res["errors"]


# --- HTTP: autentificare, permisiuni, flux complet ---------------------------------------


@pytest.fixture
def repo_http(monkeypatch: pytest.MonkeyPatch) -> FakeCereriRepo:
    repo = FakeCereriRepo()
    monkeypatch.setattr(
        "backend.server.routes.cereri_organizator.CereriOrganizatorRepository",
        lambda _db=None: repo,
    )
    return repo


def test_cererile_cer_autentificare(
    client_factory: Callable[..., FlaskClient], repo_http: FakeCereriRepo
) -> None:
    client = client_factory()

    assert client.get("/api/cereri-organizator/mea").status_code == 401
    assert client.post("/api/cereri-organizator", json={}).status_code == 401
    assert client.get("/api/admin/cereri-organizator").status_code == 401
    assert client.get("/api/admin/cereri-organizator/numar").status_code == 401
    assert client.post("/api/admin/cereri-organizator/1/aproba").status_code == 401
    assert client.post("/api/admin/cereri-organizator/1/respinge", json={}).status_code == 401


@pytest.mark.parametrize("email", [PARTICIPANT_EMAIL, ORGANIZATOR_EMAIL])
def test_rutele_de_admin_sunt_interzise_non_adminilor(
    client_factory: Callable[..., FlaskClient], repo_http: FakeCereriRepo, email: str
) -> None:
    client = client_factory(email)

    assert client.get("/api/admin/cereri-organizator").status_code == 403
    assert client.get("/api/admin/cereri-organizator/numar").status_code == 403
    assert client.post("/api/admin/cereri-organizator/1/aproba").status_code == 403
    assert client.post("/api/admin/cereri-organizator/1/respinge", json={}).status_code == 403


def test_fluxul_complet_cerere_aprobare(
    client_factory: Callable[..., FlaskClient], repo_http: FakeCereriRepo
) -> None:
    participant = client_factory(PARTICIPANT_EMAIL)
    assert participant.get("/api/cereri-organizator/mea").get_json() == {"cerere": None}

    creat = participant.post(
        "/api/cereri-organizator", json={"organization_name": "Liga", "message": "Salut"}
    )
    assert creat.status_code == 201
    assert (
        participant.post("/api/cereri-organizator", json={"organization_name": "Alta"}).status_code
        == 409
    )
    assert participant.get("/api/cereri-organizator/mea").get_json()["cerere"]["status"] == (
        "in_asteptare"
    )

    admin = client_factory(ADMIN_EMAIL)
    assert admin.get("/api/admin/cereri-organizator/numar").get_json() == {"in_asteptare": 1}
    lista = admin.get("/api/admin/cereri-organizator").get_json()
    assert [c["organization_name"] for c in lista] == ["Liga"]

    aprobat = admin.post(f"/api/admin/cereri-organizator/{lista[0]['id']}/aproba")
    assert aprobat.status_code == 200
    assert aprobat.get_json()["status"] == "aprobata"
    assert admin.post("/api/admin/cereri-organizator/1/aproba").status_code == 409
    assert admin.get("/api/admin/cereri-organizator/numar").get_json() == {"in_asteptare": 0}


def test_fluxul_complet_cerere_respingere(
    client_factory: Callable[..., FlaskClient], repo_http: FakeCereriRepo
) -> None:
    client_factory(PARTICIPANT_EMAIL).post(
        "/api/cereri-organizator", json={"organization_name": "Liga"}
    )
    admin = client_factory(ADMIN_EMAIL)

    res = admin.post("/api/admin/cereri-organizator/1/respinge", json={"motiv": "Nu e clar"})

    assert res.status_code == 200
    assert res.get_json()["status"] == "respinsa"
    assert res.get_json()["rejection_reason"] == "Nu e clar"
    respinse = admin.get("/api/admin/cereri-organizator?status=respinsa").get_json()
    assert len(respinse) == 1


def test_validari_http_pentru_cerere_si_filtru(
    client_factory: Callable[..., FlaskClient], repo_http: FakeCereriRepo
) -> None:
    participant = client_factory(PARTICIPANT_EMAIL)
    invalid = participant.post("/api/cereri-organizator", json={"organization_name": ""})
    assert invalid.status_code == 400
    assert "organization_name" in invalid.get_json()["errors"]

    admin = client_factory(ADMIN_EMAIL)
    assert admin.get("/api/admin/cereri-organizator?status=altceva").status_code == 400
    assert admin.post("/api/admin/cereri-organizator/99/aproba").status_code == 404
    assert admin.post("/api/admin/cereri-organizator/99/respinge", json={}).status_code == 404
