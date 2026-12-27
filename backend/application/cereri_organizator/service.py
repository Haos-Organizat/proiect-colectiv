from typing import Any, Protocol

MAX_NUME_ORGANIZATIE = 60
MAX_MESAJ = 300

STATUSURI = {"in_asteptare", "aprobata", "respinsa"}


class CereriRepository(Protocol):
    def ultima_cerere(self, user_id: int) -> dict[str, Any] | None: ...
    def nume_organizatie_folosit(self, nume: str) -> bool: ...
    def creeaza(self, user_id: int, nume: str, mesaj: str | None) -> dict[str, Any]: ...
    def lista(self, status: str) -> list[dict[str, Any]]: ...
    def utilizatori(self, ids: list[int]) -> dict[int, dict[str, Any]]: ...
    def numar_in_asteptare(self) -> int: ...
    def gaseste(self, cerere_id: int) -> dict[str, Any] | None: ...
    def aproba(self, cerere_id: int) -> str: ...
    def respinge(self, cerere_id: int, motiv: str | None) -> bool: ...


def cerere_publica(cerere: dict[str, Any] | None) -> dict[str, Any] | None:
    if cerere is None:
        return None
    return {
        "id": cerere["id"],
        "organization_name": cerere["organization_name"],
        "message": cerere.get("message"),
        "status": cerere["status"],
        "rejection_reason": cerere.get("rejection_reason"),
        "created_at": cerere.get("created_at"),
    }


class CereriOrganizatorService:
    def __init__(self, repository: CereriRepository, notificari_service: Any = None) -> None:
        self.repo = repository
        self.notificari_service = notificari_service

    def cererea_mea(self, user_id: int) -> dict[str, Any] | None:
        return cerere_publica(self.repo.ultima_cerere(user_id))

    def trimite_cerere(self, user: Any, data: dict[str, Any]) -> dict[str, Any]:
        """Validează și salvează cererea. Întoarce {"cerere", "code"} sau {"errors"/"error", "code"}."""
        if getattr(user, "role", None) != "participant":
            return {"error": "Doar participanții pot cere un cont de organizator.", "code": 409}

        ultima = self.repo.ultima_cerere(user.id)
        if ultima is not None and ultima["status"] == "in_asteptare":
            return {"error": "Ai deja o cerere în așteptare.", "code": 409}

        nume = str(data.get("organization_name") or "").strip()
        mesaj_brut = data.get("message")
        mesaj = str(mesaj_brut).strip() if mesaj_brut is not None else ""

        errors: dict[str, str] = {}
        if not nume:
            errors["organization_name"] = "Numele organizației este obligatoriu."
        elif len(nume) > MAX_NUME_ORGANIZATIE:
            errors["organization_name"] = (
                f"Numele organizației poate avea maximum {MAX_NUME_ORGANIZATIE} de caractere."
            )
        if len(mesaj) > MAX_MESAJ:
            errors["message"] = f"Mesajul poate avea maximum {MAX_MESAJ} de caractere."
        if errors:
            return {"errors": errors, "code": 400}

        if self.repo.nume_organizatie_folosit(nume):
            return {
                "errors": {"organization_name": "Există deja o organizație cu acest nume."},
                "code": 409,
            }

        cerere = self.repo.creeaza(user.id, nume, mesaj or None)
        if self.notificari_service is not None:
            requester_name = (
                f"{getattr(user, 'first_name', '')} {getattr(user, 'last_name', '')}"
            ).strip()
            self.notificari_service.notifica_cerere_noua(
                organization_name=nume,
                requester_name=requester_name,
            )
        return {"cerere": cerere_publica(cerere), "code": 201}

    def lista_pentru_admin(self, status: str) -> dict[str, Any]:
        if status not in STATUSURI:
            return {"error": "Status invalid.", "code": 400}

        cereri = self.repo.lista(status)
        utilizatori = self.repo.utilizatori(sorted({c["user_id"] for c in cereri}))

        rezultat = []
        for cerere in cereri:
            u = utilizatori.get(cerere["user_id"], {})
            nume = f"{u.get('first_name', '')} {u.get('last_name', '')}".strip()
            rezultat.append(
                {**(cerere_publica(cerere) or {}), "user_name": nume, "user_email": u.get("email")}
            )
        return {"cereri": rezultat, "code": 200}

    def numar_in_asteptare(self) -> int:
        return self.repo.numar_in_asteptare()

    def _verifica_in_asteptare(self, cerere_id: int) -> dict[str, Any] | None:

        cerere = self.repo.gaseste(cerere_id)
        if cerere is None:
            return {"error": "Cererea nu există.", "code": 404}
        if cerere["status"] != "in_asteptare":
            return {"error": "Cererea a fost deja rezolvată.", "code": 409}
        return None

    def aproba(self, cerere_id: int) -> dict[str, Any]:
        eroare = self._verifica_in_asteptare(cerere_id)
        if eroare:
            return eroare

        rezultat = self.repo.aproba(cerere_id)
        if rezultat == "negasita":
            return {"error": "Cererea nu există.", "code": 404}
        if rezultat != "aprobata":
            return {"error": "Cererea a fost deja rezolvată.", "code": 409}
        cerere_actualizata = self.repo.gaseste(cerere_id)
        if self.notificari_service is not None and cerere_actualizata is not None:
            self.notificari_service.notifica_cerere_aprobata(
                user_id=int(cerere_actualizata["user_id"]),
                organization_name=str(cerere_actualizata["organization_name"]),
            )
        return {"cerere": cerere_publica(cerere_actualizata), "code": 200}

    def respinge(self, cerere_id: int, data: dict[str, Any]) -> dict[str, Any]:
        motiv_brut = data.get("motiv")
        motiv = str(motiv_brut).strip() if motiv_brut is not None else ""
        if len(motiv) > MAX_MESAJ:
            return {
                "errors": {"motiv": f"Motivul poate avea maximum {MAX_MESAJ} de caractere."},
                "code": 400,
            }

        eroare = self._verifica_in_asteptare(cerere_id)
        if eroare:
            return eroare

        if not self.repo.respinge(cerere_id, motiv or None):
            return {"error": "Cererea a fost deja rezolvată.", "code": 409}
        cerere_actualizata = self.repo.gaseste(cerere_id)
        if self.notificari_service is not None and cerere_actualizata is not None:
            self.notificari_service.notifica_cerere_respinsa(
                user_id=int(cerere_actualizata["user_id"]),
                organization_name=str(cerere_actualizata["organization_name"]),
                reason=motiv or None,
            )
        return {"cerere": cerere_publica(cerere_actualizata), "code": 200}
