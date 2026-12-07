from datetime import UTC, datetime
from typing import Any


class FavoriteAlreadyExistsError(Exception):
    """Raised when a user tries to favorite the same event more than once."""


class FavoriteRepository:
    """Persists user event favorites in the `event_favorites` table."""

    TABLE = "event_favorites"

    def __init__(self, supabase_client: Any = None) -> None:
        self.supabase = supabase_client
        self._local_favorites: list[dict[str, Any]] = []

    def list_event_ids_by_user(self, user_id: int) -> list[int]:
        if self.supabase is not None:
            response = (
                self.supabase.table(self.TABLE)
                .select("event_id")
                .eq("user_id", int(user_id))
                .order("created_at", desc=True)
                .execute()
            )
            rows = getattr(response, "data", None) or []
            return [int(row["event_id"]) for row in rows if row.get("event_id") is not None]

        user_rows = [row for row in self._local_favorites if int(row["user_id"]) == int(user_id)]
        user_rows.sort(key=lambda row: str(row.get("created_at", "")), reverse=True)
        return [int(row["event_id"]) for row in user_rows]

    def is_favorite(self, user_id: int, event_id: int) -> bool:
        if self.supabase is not None:
            response = (
                self.supabase.table(self.TABLE)
                .select("id")
                .eq("user_id", int(user_id))
                .eq("event_id", int(event_id))
                .limit(1)
                .execute()
            )
            rows = getattr(response, "data", None) or []
            return bool(rows)

        return any(
            int(row["user_id"]) == int(user_id) and int(row["event_id"]) == int(event_id)
            for row in self._local_favorites
        )

    def add(self, user_id: int, event_id: int) -> dict[str, Any]:
        uid = int(user_id)
        eid = int(event_id)

        if self.supabase is not None:
            try:
                response = (
                    self.supabase.table(self.TABLE)
                    .insert({"user_id": uid, "event_id": eid})
                    .execute()
                )
            except Exception as exc:
                err_text = str(exc).lower()
                if (
                    "23505" in err_text
                    or "duplicate" in err_text
                    or "unique_user_event_favorite" in err_text
                ):
                    raise FavoriteAlreadyExistsError("Evenimentul este deja la favorite.") from exc
                raise
            rows = getattr(response, "data", None) or []
            return dict(rows[0]) if rows else {"user_id": uid, "event_id": eid}

        if self.is_favorite(uid, eid):
            raise FavoriteAlreadyExistsError("Evenimentul este deja la favorite.")

        record = {
            "id": len(self._local_favorites) + 1,
            "user_id": uid,
            "event_id": eid,
            "created_at": datetime.now(UTC).isoformat(),
        }
        self._local_favorites.append(record)
        return dict(record)

    def remove(self, user_id: int, event_id: int) -> bool:
        uid = int(user_id)
        eid = int(event_id)

        if self.supabase is not None:
            response = (
                self.supabase.table(self.TABLE)
                .delete()
                .eq("user_id", uid)
                .eq("event_id", eid)
                .execute()
            )
            rows = getattr(response, "data", None) or []
            return bool(rows)

        before = len(self._local_favorites)
        self._local_favorites = [
            row
            for row in self._local_favorites
            if not (int(row["user_id"]) == uid and int(row["event_id"]) == eid)
        ]
        return len(self._local_favorites) < before
