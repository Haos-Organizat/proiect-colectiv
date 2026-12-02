from typing import Any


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
