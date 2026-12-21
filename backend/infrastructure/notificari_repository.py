from datetime import UTC, datetime
from typing import Any


class NotificariRepository:
    """Persists in-app notifications in the `notifications` table (KAN-72 / #54)."""

    TABLE = "notifications"
    COLUMNS = "id, user_id, type, message, link, is_read, created_at"

    def __init__(self, supabase_client: Any = None) -> None:
        self.supabase = supabase_client
        self._local_notifications: list[dict[str, Any]] = []
        self._local_admin_ids: list[int] = []

    def set_local_admins(self, admin_ids: list[int]) -> None:
        """Sets active admin IDs for in-memory tests without Supabase."""
        self._local_admin_ids = [int(uid) for uid in admin_ids]

    def get_admin_ids(self) -> list[int]:
        if self.supabase is not None:
            response = (
                self.supabase.table("users")
                .select("id")
                .eq("role", "admin")
                .eq("status", "activ")
                .execute()
            )
            rows = list(getattr(response, "data", None) or [])
            raw_ids = [r.get("id") for r in rows if isinstance(r, dict) and r.get("id") is not None]
        else:
            raw_ids = list(self._local_admin_ids)

        result: list[int] = []
        seen: set[int] = set()
        for raw_id in raw_ids:
            uid = int(raw_id)
            if uid not in seen:
                seen.add(uid)
                result.append(uid)
        return result

    def create_many(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not rows:
            return []

        payload = [
            {
                "user_id": int(r["user_id"]),
                "type": str(r["type"]),
                "message": str(r["message"]),
                "link": str(r.get("link") or "/"),
                "is_read": bool(r.get("is_read", False)),
            }
            for r in rows
        ]

        if self.supabase is not None:
            response = self.supabase.table(self.TABLE).insert(payload).execute()
            return list(getattr(response, "data", None) or [])

        created: list[dict[str, Any]] = []
        now_iso = datetime.now(UTC).isoformat()
        for item in payload:
            record = {
                "id": len(self._local_notifications) + 1,
                **item,
                "created_at": now_iso,
            }
            self._local_notifications.append(record)
            created.append(dict(record))
        return created

    def list_by_user(self, user_id: int, limit: int = 50) -> list[dict[str, Any]]:
        if self.supabase is not None:
            response = (
                self.supabase.table(self.TABLE)
                .select(self.COLUMNS)
                .eq("user_id", int(user_id))
                .order("created_at", desc=True)
                .order("id", desc=True)
                .limit(limit)
                .execute()
            )
            return list(getattr(response, "data", None) or [])

        items = [
            dict(n) for n in self._local_notifications if int(n.get("user_id", -1)) == int(user_id)
        ]
        items.sort(
            key=lambda n: (str(n.get("created_at") or ""), int(n.get("id") or 0)),
            reverse=True,
        )
        return items[:limit]

    def count_unread(self, user_id: int) -> int:
        if self.supabase is not None:
            response = (
                self.supabase.table(self.TABLE)
                .select("id", count="exact")
                .eq("user_id", int(user_id))
                .eq("is_read", False)
                .limit(1)
                .execute()
            )
            if response.count is not None:
                return int(response.count)
            return len(getattr(response, "data", None) or [])

        return sum(
            1
            for n in self._local_notifications
            if int(n.get("user_id", -1)) == int(user_id) and not n.get("is_read")
        )

    def mark_read(self, notification_id: int, user_id: int) -> dict[str, Any] | None:
        if self.supabase is not None:
            response = (
                self.supabase.table(self.TABLE)
                .update({"is_read": True})
                .eq("id", int(notification_id))
                .eq("user_id", int(user_id))
                .execute()
            )
            rows = getattr(response, "data", None) or []
            return dict(rows[0]) if rows else None

        for n in self._local_notifications:
            if int(n.get("id", -1)) == int(notification_id) and int(n.get("user_id", -1)) == int(
                user_id
            ):
                n["is_read"] = True
                return dict(n)
        return None

    def mark_all_read(self, user_id: int) -> int:
        if self.supabase is not None:
            response = (
                self.supabase.table(self.TABLE)
                .update({"is_read": True})
                .eq("user_id", int(user_id))
                .eq("is_read", False)
                .execute()
            )
            return len(getattr(response, "data", None) or [])

        updated = 0
        for n in self._local_notifications:
            if int(n.get("user_id", -1)) == int(user_id) and not n.get("is_read"):
                n["is_read"] = True
                updated += 1
        return updated
