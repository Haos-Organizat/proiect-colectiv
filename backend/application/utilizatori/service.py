from typing import Any, Protocol

from backend.domain.user import User

ROLURI = ("participant", "organizator", "admin")
STATUSURI = ("activ", "inactiv")


class UtilizatoriRepository(Protocol):
    def lista_admin(self) -> list[dict[str, Any]]: ...

    def get_by_id(self, user_id: Any) -> User | None: ...

    def seteaza_status(self, user_id: int, status: str) -> dict[str, Any] | None: ...


class UtilizatoriService:
    def __init__(self, repo: UtilizatoriRepository) -> None:
        self.repo = repo

    def lista(self, cauta: str = "", rol: str = "") -> dict[str, Any]:
        rol = (rol or "").strip()
        if rol and rol not in ROLURI:
            return {"errors": {"rol": "Rol necunoscut."}, "code": 400}

        text = (cauta or "").strip().casefold()
        utilizatori = []
        for u in self.repo.lista_admin():
            if rol and u.get("role") != rol:
                continue
            if text:
                nume = f"{u.get('first_name') or ''} {u.get('last_name') or ''}".casefold()
                email = (u.get("email") or "").casefold()
                if text not in nume and text not in email:
                    continue
            utilizatori.append(u)
        return {"utilizatori": utilizatori, "code": 200}

    def schimba_status(self, admin_id: Any, user_id: int, data: dict[str, Any]) -> dict[str, Any]:
        status = data.get("status")
        if status not in STATUSURI:
            return {"errors": {"status": "Statusul trebuie să fie activ sau inactiv."}, "code": 400}

        if str(user_id) == str(admin_id):
            return {"error": "Nu îți poți dezactiva propriul cont.", "code": 400}

        tinta = self.repo.get_by_id(user_id)
        if tinta is None:
            return {"error": "Utilizatorul nu există.", "code": 404}
        if tinta.role == "admin":
            return {"error": "Nu poți dezactiva contul unui alt administrator.", "code": 403}

        utilizator = self.repo.seteaza_status(user_id, status)
        if utilizator is None:
            return {"error": "Utilizatorul nu există.", "code": 404}
        return {"utilizator": utilizator, "code": 200}
