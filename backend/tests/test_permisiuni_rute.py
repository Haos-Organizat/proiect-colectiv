"""Verificarea permisiunilor pe toate rutele protejate, pe roluri (#52).

Matricea acoperă: anonim -> 401, rol insuficient -> 403, cont dezactivat -> sesiune invalidă.
Verificările de acces se fac înainte de orice acces la baza de date.
"""

from collections.abc import Callable

import pytest
from flask.testing import FlaskClient
from http_support import (
    ADMIN_EMAIL,
    INACTIV_EMAIL,
    ORGANIZATOR_EMAIL,
    PARAMETRU_PAROLA,
    PARTICIPANT_EMAIL,
)

Ruta = tuple[str, str]

RUTE_DOAR_AUTENTIFICAT: list[Ruta] = [
    ("GET", "/api/auth/me"),
    ("GET", "/api/auth/profile"),
    ("PUT", "/api/auth/profile"),
    ("POST", "/api/auth/logout"),
    ("GET", "/api/me/tickets"),
    ("POST", "/api/me/tickets/1/renuntare"),
    ("GET", "/api/me/favorites"),
    ("POST", "/api/me/favorites/1"),
    ("DELETE", "/api/me/favorites/1"),
    ("GET", "/api/cereri-organizator/mea"),
    ("POST", "/api/cereri-organizator"),
    ("POST", "/api/evenimente/1/inscriere"),
]

RUTE_ORGANIZATOR: list[Ruta] = [
    ("POST", "/api/evenimente"),
    ("POST", "/api/evenimente/1/anulare"),
    ("GET", "/api/organizer/events"),
    ("GET", "/api/organizer/events/1/participants"),
    ("GET", "/api/organizer/events/1/scan"),
    ("POST", "/api/organizer/events/1/scan"),
    ("POST", "/api/organizer/uploads"),
    ("GET", "/api/organizer/statistici"),
    ("PATCH", "/api/organizer/events/1"),
]

RUTE_ADMIN: list[Ruta] = [
    ("GET", "/api/admin/utilizatori"),
    ("PATCH", "/api/admin/utilizatori/3/status"),
    ("GET", "/api/admin/cereri-organizator"),
    ("GET", "/api/admin/cereri-organizator/numar"),
    ("POST", "/api/admin/cereri-organizator/1/aproba"),
    ("POST", "/api/admin/cereri-organizator/1/respinge"),
]

RUTE_PUBLICE: list[Ruta] = [
    ("GET", "/api/health"),
    ("GET", "/api/categorii"),
]


def _cheama(client: FlaskClient, metoda: str, url: str) -> int:
    return client.open(url, method=metoda, json={}).status_code


@pytest.mark.parametrize(("metoda", "url"), RUTE_DOAR_AUTENTIFICAT + RUTE_ORGANIZATOR + RUTE_ADMIN)
def test_anonimul_primeste_401_pe_rutele_protejate(
    client_factory: Callable[..., FlaskClient], metoda: str, url: str
) -> None:
    assert _cheama(client_factory(), metoda, url) == 401


@pytest.mark.parametrize(("metoda", "url"), RUTE_PUBLICE)
def test_rutele_publice_nu_cer_autentificare(
    client_factory: Callable[..., FlaskClient], metoda: str, url: str
) -> None:
    assert _cheama(client_factory(), metoda, url) == 200


@pytest.mark.parametrize(("metoda", "url"), RUTE_ADMIN)
@pytest.mark.parametrize("email", [PARTICIPANT_EMAIL, ORGANIZATOR_EMAIL])
def test_rutele_de_admin_sunt_interzise_non_adminilor(
    client_factory: Callable[..., FlaskClient], email: str, metoda: str, url: str
) -> None:
    assert _cheama(client_factory(email), metoda, url) == 403


@pytest.mark.parametrize(
    ("metoda", "url"),
    [
        ("POST", "/api/evenimente"),
        ("POST", "/api/evenimente/1/anulare"),
        ("GET", "/api/organizer/events"),
        ("GET", "/api/organizer/events/1/participants"),
        ("POST", "/api/organizer/events/1/scan"),
        ("POST", "/api/organizer/uploads"),
    ],
)
def test_participantul_nu_are_acces_la_rutele_de_organizator(
    client_factory: Callable[..., FlaskClient], metoda: str, url: str
) -> None:
    assert _cheama(client_factory(PARTICIPANT_EMAIL), metoda, url) == 403


def test_contul_inactiv_nu_se_poate_autentifica(
    client_factory: Callable[..., FlaskClient],
) -> None:
    res = client_factory().post(
        "/api/auth/login", json={"email": INACTIV_EMAIL, "password": PARAMETRU_PAROLA}
    )

    assert res.status_code in (401, 403)


def test_parola_gresita_si_cont_inexistent_dau_401(
    client_factory: Callable[..., FlaskClient],
) -> None:
    client = client_factory()

    gresita = client.post("/api/auth/login", json={"email": ADMIN_EMAIL, "password": "gresita"})
    inexistent = client.post(
        "/api/auth/login", json={"email": "nimeni@ubbcluj.ro", "password": PARAMETRU_PAROLA}
    )

    assert gresita.status_code == 401
    assert inexistent.status_code == 401
    assert client.get("/api/auth/me").status_code == 401


def test_logout_inchide_sesiunea(client_factory: Callable[..., FlaskClient]) -> None:
    client = client_factory(PARTICIPANT_EMAIL)
    assert client.get("/api/auth/me").status_code == 200

    assert client.post("/api/auth/logout").status_code == 200

    assert client.get("/api/auth/me").status_code == 401


@pytest.mark.parametrize(
    ("email", "rol"),
    [
        (ADMIN_EMAIL, "admin"),
        (ORGANIZATOR_EMAIL, "organizator"),
        (PARTICIPANT_EMAIL, "participant"),
    ],
)
def test_me_returneaza_rolul_contului(
    client_factory: Callable[..., FlaskClient], email: str, rol: str
) -> None:
    body = client_factory(email).get("/api/auth/me").get_json()

    assert body["role"] == rol
    assert body["email"] == email
    assert "password_hash" not in body
