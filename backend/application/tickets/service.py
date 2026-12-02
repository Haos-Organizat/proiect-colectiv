from typing import Any

# tickets.status in the database -> Ticket.status in the API. Anything else counts as cancelled.
TICKET_STATUS: dict[str, str] = {"activa": "valid", "folosita": "used", "utilizata": "used"}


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
