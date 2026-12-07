import threading
from datetime import UTC, datetime
from typing import Any

USED_STATUSES = ("folosita", "utilizata")
REGISTERED_STATUSES = ("activa", "folosita", "utilizata")


class TicketRepository:
    """Reads and updates tickets in the `tickets` table, joined with the event they are for."""

    TABLE = "tickets"
    COLUMNS = (
        "id, user_id, code, status, purchased_at, "
        "events(id, title, start_time, location, image_url, status)"
    )

    def __init__(self, supabase_client: Any = None) -> None:
        self.supabase = supabase_client
        self._local_tickets: list[dict[str, Any]] = []
        self._local_events: dict[int, dict[str, Any]] = {}
        self._local_users: dict[int, str] = {}
        self._scan_lock = threading.Lock()

    def add_local(self, row: dict[str, Any]) -> None:
        """In-memory stand-in for an insert; only used when there is no Supabase client."""
        self._local_tickets.append(row)

    def add_local_event(self, event: dict[str, Any]) -> None:
        """In-memory event store for unit tests without a Supabase client."""
        self._local_events[int(event["id"])] = dict(event)

    def add_local_user(self, user_id: int, full_name: str) -> None:
        """In-memory user name lookup for unit tests without a Supabase client."""
        self._local_users[int(user_id)] = full_name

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

    def _local_event_counts(self, event_id: int) -> tuple[int, int]:
        checked_in = 0
        total_registered = 0
        for row in self._local_tickets:
            row_event_id = row.get("event_id")
            if row_event_id is None and isinstance(row.get("events"), dict):
                row_event_id = row["events"].get("id")
            if row_event_id is None or int(row_event_id) != int(event_id):
                continue
            status = str(row.get("status", "")).strip().lower()
            if status in REGISTERED_STATUSES:
                total_registered += 1
            if status in USED_STATUSES:
                checked_in += 1
        return checked_in, total_registered

    def get_event_for_scan(self, event_id: int) -> dict[str, Any] | None:
        """Returns event metadata plus checked-in / total-registered counts for door scanning."""
        if self.supabase is not None:
            ev_resp = (
                self.supabase.table("events")
                .select("id, title, start_time, location, status, organizer_id")
                .eq("id", int(event_id))
                .execute()
            )
            ev_rows = getattr(ev_resp, "data", None) or []
            if not ev_rows:
                return None
            event = dict(ev_rows[0])
            t_resp = (
                self.supabase.table(self.TABLE)
                .select("status")
                .eq("event_id", int(event_id))
                .execute()
            )
            tickets = getattr(t_resp, "data", None) or []
            checked_in = sum(
                1 for t in tickets if str(t.get("status", "")).strip().lower() in USED_STATUSES
            )
            total_registered = sum(
                1
                for t in tickets
                if str(t.get("status", "")).strip().lower() in REGISTERED_STATUSES
            )
            event["checked_in"] = checked_in
            event["total_registered"] = total_registered
            return event

        ev = self._local_events.get(int(event_id))
        if ev is None:
            return None
        checked_in, total_registered = self._local_event_counts(event_id)
        return {**ev, "checked_in": checked_in, "total_registered": total_registered}

    def _supabase_event_counts(self, event_id: int) -> tuple[int, int]:
        t_resp = (
            self.supabase.table(self.TABLE).select("status").eq("event_id", int(event_id)).execute()
        )
        tickets = getattr(t_resp, "data", None) or []
        checked_in = sum(
            1 for t in tickets if str(t.get("status", "")).strip().lower() in USED_STATUSES
        )
        total_registered = sum(
            1 for t in tickets if str(t.get("status", "")).strip().lower() in REGISTERED_STATUSES
        )
        return checked_in, total_registered

    def _scaneaza_fallback(self, event_id: int, code: str) -> dict[str, Any]:
        """Atomic conditional-UPDATE fallback when scaneaza_bilet RPC is not yet migrated."""
        normalized = code.strip().upper()
        checked_in, total_registered = self._supabase_event_counts(event_id)
        ev_resp = self.supabase.table("events").select("status").eq("id", int(event_id)).execute()
        ev_rows = getattr(ev_resp, "data", None) or []
        if ev_rows and str(ev_rows[0].get("status", "")).strip().lower() in ("anulat", "cancelled"):
            return {
                "rezultat": "eveniment_anulat",
                "checked_in": checked_in,
                "total_registered": total_registered,
            }
        if not normalized:
            return {
                "rezultat": "invalid",
                "checked_in": checked_in,
                "total_registered": total_registered,
            }

        resp = (
            self.supabase.table(self.TABLE)
            .select("id, user_id, event_id, code, status, users(first_name, last_name)")
            .ilike("code", normalized)
            .execute()
        )
        rows = getattr(resp, "data", None) or []
        if not rows:
            return {
                "rezultat": "invalid",
                "checked_in": checked_in,
                "total_registered": total_registered,
            }

        row = rows[0]
        if int(row.get("event_id", -1)) != int(event_id):
            return {
                "rezultat": "alt_eveniment",
                "code": str(row.get("code", "")),
                "checked_in": checked_in,
                "total_registered": total_registered,
            }

        user_info = row.get("users") or {}
        holder_name = (
            f"{user_info.get('first_name', '')} {user_info.get('last_name', '')}"
        ).strip()
        status = str(row.get("status", "")).strip().lower()

        if status in USED_STATUSES:
            return {
                "rezultat": "deja_folosit",
                "ticket_id": row.get("id"),
                "code": str(row.get("code", "")),
                "holder_name": holder_name,
                "scanned_at": row.get("scanned_at"),
                "checked_in": checked_in,
                "total_registered": total_registered,
            }

        if status != "activa":
            return {
                "rezultat": "anulat",
                "ticket_id": row.get("id"),
                "code": str(row.get("code", "")),
                "holder_name": holder_name,
                "checked_in": checked_in,
                "total_registered": total_registered,
            }

        # Conditional UPDATE guarantees only one concurrent scan wins the transition.
        now_iso = datetime.now(UTC).isoformat()
        try:
            upd = (
                self.supabase.table(self.TABLE)
                .update({"status": "folosita", "scanned_at": now_iso})
                .eq("id", int(row["id"]))
                .eq("status", "activa")
                .execute()
            )
        except Exception:  # noqa: BLE001
            upd = (
                self.supabase.table(self.TABLE)
                .update({"status": "folosita"})
                .eq("id", int(row["id"]))
                .eq("status", "activa")
                .execute()
            )

        updated_rows = getattr(upd, "data", None) or []
        checked_in, total_registered = self._supabase_event_counts(event_id)
        if not updated_rows:
            return {
                "rezultat": "deja_folosit",
                "ticket_id": row.get("id"),
                "code": str(row.get("code", "")),
                "holder_name": holder_name,
                "scanned_at": None,
                "checked_in": checked_in,
                "total_registered": total_registered,
            }

        return {
            "rezultat": "valid",
            "ticket_id": row.get("id"),
            "code": str(row.get("code", "")),
            "holder_name": holder_name,
            "scanned_at": updated_rows[0].get("scanned_at", now_iso),
            "checked_in": checked_in,
            "total_registered": total_registered,
        }

    def scaneaza(self, event_id: int, code: str) -> dict[str, Any]:
        """Atomically validates and marks a ticket as used at the door.

        Returns a dict with `rezultat` (valid, deja_folosit, anulat, alt_eveniment, invalid),
        plus `checked_in`, `total_registered`, and ticket/holder metadata when applicable.
        """
        if self.supabase is not None:
            try:
                response = self.supabase.rpc(
                    "scaneaza_bilet", {"p_event_id": int(event_id), "p_code": code}
                ).execute()
                data = getattr(response, "data", None) or {}
                return dict(data) if isinstance(data, dict) else {"rezultat": "invalid"}
            except Exception as exc:
                if "PGRST202" in str(exc) or "scaneaza_bilet" in str(exc):
                    return self._scaneaza_fallback(event_id, code)
                raise

        # Thread-safe in-memory twin of scaneaza_bilet for unit and concurrency tests.
        with self._scan_lock:
            normalized = code.strip().upper()
            checked_in, total_registered = self._local_event_counts(event_id)
            local_ev = self._local_events.get(int(event_id))
            if local_ev and str(local_ev.get("status", "")).strip().lower() in (
                "anulat",
                "cancelled",
            ):
                return {
                    "rezultat": "eveniment_anulat",
                    "checked_in": checked_in,
                    "total_registered": total_registered,
                }
            if not normalized:
                return {
                    "rezultat": "invalid",
                    "checked_in": checked_in,
                    "total_registered": total_registered,
                }

            row = next(
                (
                    t
                    for t in self._local_tickets
                    if str(t.get("code", "")).strip().upper() == normalized
                ),
                None,
            )
            if row is None:
                return {
                    "rezultat": "invalid",
                    "checked_in": checked_in,
                    "total_registered": total_registered,
                }

            row_event_id = row.get("event_id")
            if row_event_id is None and isinstance(row.get("events"), dict):
                row_event_id = row["events"].get("id")
            if row_event_id is None or int(row_event_id) != int(event_id):
                return {
                    "rezultat": "alt_eveniment",
                    "code": str(row.get("code", "")),
                    "checked_in": checked_in,
                    "total_registered": total_registered,
                }

            holder_name = str(
                row.get("holder_name") or self._local_users.get(int(row.get("user_id", -1)), "")
            ).strip()
            status = str(row.get("status", "")).strip().lower()

            if status in USED_STATUSES:
                return {
                    "rezultat": "deja_folosit",
                    "ticket_id": row.get("id"),
                    "code": str(row.get("code", "")),
                    "holder_name": holder_name,
                    "scanned_at": row.get("scanned_at"),
                    "checked_in": checked_in,
                    "total_registered": total_registered,
                }

            if status != "activa":
                return {
                    "rezultat": "anulat",
                    "ticket_id": row.get("id"),
                    "code": str(row.get("code", "")),
                    "holder_name": holder_name,
                    "checked_in": checked_in,
                    "total_registered": total_registered,
                }

            scanned_at = datetime.now(UTC).isoformat()
            row["status"] = "folosita"
            row["scanned_at"] = scanned_at
            checked_in, total_registered = self._local_event_counts(event_id)
            return {
                "rezultat": "valid",
                "ticket_id": row.get("id"),
                "code": str(row.get("code", "")),
                "holder_name": holder_name,
                "scanned_at": scanned_at,
                "checked_in": checked_in,
                "total_registered": total_registered,
            }
