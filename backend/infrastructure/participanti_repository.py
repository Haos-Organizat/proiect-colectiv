from typing import Any

# A registration is active unless the participant cancelled it ('anulata' / 'cancelled').
# Checked-in tickets ('folosita' / 'utilizata') are still active registrations.
ACTIVE_REGISTRATION_STATUSES: tuple[str, ...] = ("activa", "folosita", "utilizata")


class ParticipantiRepository:
    """Reads event ownership and active participant registrations from Supabase or memory."""

    def __init__(self, supabase_client: Any = None) -> None:
        self.supabase = supabase_client
        self._local_events: dict[int, dict[str, Any]] = {}
        self._local_tickets: list[dict[str, Any]] = []
        self._local_users: dict[int, dict[str, str]] = {}

    def add_local_event(self, event: dict[str, Any]) -> None:
        """In-memory event store for unit and route tests without Supabase."""
        self._local_events[int(event["id"])] = dict(event)

    def add_local_user(
        self,
        user_id: int,
        first_name: str,
        last_name: str,
        email: str,
    ) -> None:
        """In-memory user store for unit and route tests without Supabase."""
        self._local_users[int(user_id)] = {
            "first_name": first_name,
            "last_name": last_name,
            "email": email,
        }

    def add_local_ticket(self, ticket: dict[str, Any]) -> None:
        """In-memory ticket store for unit and route tests without Supabase."""
        self._local_tickets.append(dict(ticket))

    def get_event(self, event_id: int) -> dict[str, Any] | None:
        """Return minimal event info needed for authorization."""
        if self.supabase is not None:
            response = (
                self.supabase.table("events")
                .select("id, organizer_id, title")
                .eq("id", int(event_id))
                .execute()
            )
            rows = getattr(response, "data", None) or []
            return dict(rows[0]) if rows else None

        ev = self._local_events.get(int(event_id))
        return dict(ev) if ev is not None else None

    def list_active_participants(self, event_id: int) -> list[dict[str, Any]]:
        """Return active registration rows (excluding cancelled) joined with user info."""
        if self.supabase is not None:
            response = (
                self.supabase.table("tickets")
                .select("id, code, status, purchased_at, users(first_name, last_name, email)")
                .eq("event_id", int(event_id))
                .in_("status", list(ACTIVE_REGISTRATION_STATUSES))
                .order("purchased_at", desc=True)
                .execute()
            )
            return list(getattr(response, "data", None) or [])

        rows: list[dict[str, Any]] = []
        for ticket in self._local_tickets:
            row_event_id = ticket.get("event_id")
            if row_event_id is None or int(row_event_id) != int(event_id):
                continue
            status = str(ticket.get("status", "")).strip().lower()
            if status not in ACTIVE_REGISTRATION_STATUSES:
                continue

            row = dict(ticket)
            if not isinstance(row.get("users"), dict):
                uid = row.get("user_id")
                if uid is not None and int(uid) in self._local_users:
                    row["users"] = dict(self._local_users[int(uid)])
            rows.append(row)

        rows.sort(
            key=lambda r: (str(r.get("purchased_at") or ""), int(r.get("id") or 0)),
            reverse=True,
        )
        return rows
