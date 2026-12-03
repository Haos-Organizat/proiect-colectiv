from typing import Any

# tickets.status in the database -> Ticket.status in the API. Anything else counts as cancelled.
TICKET_STATUS: dict[str, str] = {"activa": "valid", "folosita": "used", "utilizata": "used"}

# Outcome of renunta_la_inscriere -> (HTTP status, message). "anulat" means it worked.
RENUNTARE_ERORI: dict[str, tuple[int, str]] = {
    "negasit": (404, "Biletul nu a fost găsit."),
    "folosit": (409, "Biletul a fost deja folosit la intrare, nu mai poți renunța."),
    "deja_anulat": (409, "Ai renunțat deja la această înscriere."),
    "eveniment_anulat": (409, "Evenimentul a fost anulat de organizator."),
    "trecut": (409, "Nu poți renunța la un eveniment care a început sau s-a terminat."),
}


class TicketService:
    def __init__(self, ticket_repository: Any) -> None:
        self.ticket_repository = ticket_repository

    def list_my_tickets(self, user_id: int | None, holder_name: str = "") -> dict[str, Any]:
        if user_id is None:
            return {"error": "Neautentificat", "code": 401}

        rows = self.ticket_repository.list_by_user(user_id)
        tickets = [
            self._to_ticket(row, holder_name) for row in rows if isinstance(row.get("events"), dict)
        ]
        # ISO timestamps from the database share one format, so sorting the text sorts the dates.
        tickets.sort(key=lambda t: t["event"]["startsAt"])
        return {"tickets": tickets, "code": 200}

    def renunta(self, user_id: int | None, ticket_id: int, holder_name: str = "") -> dict[str, Any]:
        """Cancels the user's registration: the seat frees up and the ticket stops being valid.

        Only the owner can cancel, and only an unused ticket for an event that has not started.
        """
        if user_id is None:
            return {"error": "Neautentificat", "code": 401}

        rezultat = self.ticket_repository.renunta(user_id, ticket_id)
        if rezultat in RENUNTARE_ERORI:
            code, message = RENUNTARE_ERORI[rezultat]
            return {"error": message, "code": code}

        row = self.ticket_repository.get_by_id(ticket_id)
        if row is None or not isinstance(row.get("events"), dict):
            return {"error": "Biletul nu a fost găsit.", "code": 404}
        return {"ticket": self._to_ticket(row, holder_name), "code": 200}

    @staticmethod
    def _to_ticket(row: dict[str, Any], holder_name: str) -> dict[str, Any]:
        ev = row["events"]
        code = str(row.get("code", ""))
        ticket_status = str(row.get("status", "")).strip().lower()
        event_cancelled = str(ev.get("status", "")).strip().lower() == "anulat"
        return {
            "id": str(row["id"]),
            "code": code,
            # No signed QR payload yet (docs/api-contract.md, section 5): the code is the QR for now.
            "qrPayload": code,
            "status": TICKET_STATUS.get(ticket_status, "cancelled"),
            "holderName": holder_name,
            "purchasedAt": str(row.get("purchased_at", "")),
            "event": {
                "id": str(ev["id"]),
                "slug": str(ev["id"]),
                "title": ev.get("title", ""),
                "startsAt": str(ev.get("start_time", "")),
                "venue": ev.get("location") or "",
                "city": "",
                "imageUrl": ev.get("image_url") or "",
                "status": "cancelled" if event_cancelled else "published",
            },
        }
