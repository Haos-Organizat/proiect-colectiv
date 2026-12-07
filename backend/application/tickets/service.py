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

# Outcome of scaneaza_bilet -> API outcome code.
SCAN_OUTCOMES: dict[str, str] = {
    "valid": "valid",
    "deja_folosit": "already_used",
    "anulat": "cancelled",
    "alt_eveniment": "wrong_event",
    "invalid": "invalid",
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

    def _authorize_scan(
        self, event_id: int, user_id: int | None, user_role: str | None
    ) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
        if user_id is None:
            return None, {
                "error": {"code": "unauthenticated", "message": "Log in to continue."},
                "code": 401,
            }
        if user_role not in ("organizator", "admin"):
            return None, {
                "error": {
                    "code": "forbidden",
                    "message": "Only organizer accounts can scan tickets.",
                },
                "code": 403,
            }
        event = self.ticket_repository.get_event_for_scan(event_id)
        if event is None:
            return None, {
                "error": {"code": "not_found", "message": "Event not found."},
                "code": 404,
            }
        if user_role != "admin" and str(event.get("organizer_id")) != str(user_id):
            return None, {
                "error": {
                    "code": "forbidden",
                    "message": "Only the event creator or an admin can scan tickets for this event.",
                },
                "code": 403,
            }
        return event, None

    def get_scan_summary(
        self, event_id: int, user_id: int | None, user_role: str | None
    ) -> dict[str, Any]:
        """Returns event info and live checked-in / total-registered counts for the scanner page."""
        event, err = self._authorize_scan(event_id, user_id, user_role)
        if err is not None or event is None:
            return err or {
                "error": {"code": "not_found", "message": "Event not found."},
                "code": 404,
            }

        event_cancelled = str(event.get("status", "")).strip().lower() == "anulat"
        return {
            "summary": {
                "event": {
                    "id": str(event["id"]),
                    "title": event.get("title", ""),
                    "startsAt": str(event.get("start_time") or ""),
                    "venue": event.get("location") or "",
                    "status": "cancelled" if event_cancelled else "published",
                },
                "checkedIn": int(event.get("checked_in") or 0),
                "totalRegistered": int(event.get("total_registered") or 0),
            },
            "code": 200,
        }

    def scan_ticket(
        self,
        event_id: int,
        raw_code: Any,
        user_id: int | None,
        user_role: str | None,
    ) -> dict[str, Any]:
        """Validates and marks a ticket as used at the door (KAN-60 / #42)."""
        event, err = self._authorize_scan(event_id, user_id, user_role)
        if err is not None or event is None:
            return err or {
                "error": {"code": "not_found", "message": "Event not found."},
                "code": 404,
            }

        if str(event.get("status", "")).strip().lower() in ("anulat", "cancelled"):
            return {
                "error": {
                    "code": "event_cancelled",
                    "message": "This event has been cancelled. Ticket scanning is disabled.",
                },
                "code": 409,
            }

        code = raw_code.strip() if isinstance(raw_code, str) else ""
        if not code:
            return {
                "error": {
                    "code": "validation_error",
                    "message": "Enter a ticket code.",
                    "fields": {"code": "Enter a ticket code."},
                },
                "code": 422,
            }

        raw = self.ticket_repository.scaneaza(event_id, code)
        rezultat = str(raw.get("rezultat", "")).strip().lower()
        if rezultat == "eveniment_anulat":
            return {
                "error": {
                    "code": "event_cancelled",
                    "message": "This event has been cancelled. Ticket scanning is disabled.",
                },
                "code": 409,
            }
        outcome = SCAN_OUTCOMES.get(rezultat, "invalid")
        return {
            "result": {
                "outcome": outcome,
                "code": str(raw.get("code") or code.upper()),
                "holderName": str(raw.get("holder_name") or ""),
                "scannedAt": raw.get("scanned_at"),
                "checkedIn": int(raw.get("checked_in") or 0),
                "totalRegistered": int(raw.get("total_registered") or 0),
            },
            "code": 200,
        }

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
