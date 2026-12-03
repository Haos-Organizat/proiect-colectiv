from datetime import UTC, datetime
from typing import Any

USED_STATUSES = ("folosita", "utilizata")


class TicketRepository:
    """Reads tickets from the `tickets` table, joined with the event they are for."""

    TABLE = "tickets"
    COLUMNS = (
        "id, user_id, code, status, purchased_at, "
        "events(id, title, start_time, location, image_url, status)"
    )

    def __init__(self, supabase_client: Any = None) -> None:
        self.supabase = supabase_client
        self._local_tickets: list[dict[str, Any]] = []

    def add_local(self, row: dict[str, Any]) -> None:
        """In-memory stand-in for an insert; only used when there is no Supabase client."""
        self._local_tickets.append(row)

    def list_by_user(self, user_id: int) -> list[dict[str, Any]]:
        if self.supabase is not None:
            response = (
                self.supabase.table(self.TABLE)
                .select(self.COLUMNS)
                .eq("user_id", int(user_id))
                .execute()
            )
            return list(getattr(response, "data", None) or [])
        return [t for t in self._local_tickets if int(t.get("user_id", -1)) == int(user_id)]

    def get_by_id(self, ticket_id: int) -> dict[str, Any] | None:
        if self.supabase is not None:
            response = (
                self.supabase.table(self.TABLE)
                .select(self.COLUMNS)
                .eq("id", int(ticket_id))
                .execute()
            )
            rows = getattr(response, "data", None) or []
            return rows[0] if rows else None
        return next((t for t in self._local_tickets if int(t["id"]) == int(ticket_id)), None)

    def renunta(self, user_id: int, ticket_id: int) -> str:
        """Cancels the ticket if allowed; returns the outcome code of renunta_la_inscriere.

        One of: anulat, negasit, folosit, deja_anulat, eveniment_anulat, trecut.
        """
        if self.supabase is not None:
            response = self.supabase.rpc(
                "renunta_la_inscriere", {"p_user_id": int(user_id), "p_ticket_id": int(ticket_id)}
            ).execute()
            data = getattr(response, "data", None) or {}
            return str(data.get("rezultat", "negasit"))

        # In-memory twin of the SQL function, for tests without a database.
        row = self.get_by_id(ticket_id)
        if row is None or int(row.get("user_id", -1)) != int(user_id):
            return "negasit"
        status = str(row.get("status", "")).strip().lower()
        if status in USED_STATUSES:
            return "folosit"
        if status != "activa":
            return "deja_anulat"
        event = row.get("events") or {}
        if str(event.get("status", "")).strip().lower() == "anulat":
            return "eveniment_anulat"
        start = datetime.fromisoformat(str(event.get("start_time")))
        if start <= datetime.now(UTC):
            return "trecut"
        row["status"] = "anulata"
        row["cancelled_at"] = datetime.now(UTC).isoformat()
        return "anulat"
