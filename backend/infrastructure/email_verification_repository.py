from datetime import UTC, datetime
from typing import Any


class EmailVerificationRepository:
    """Stores single-use, hashed email verification tokens (KAN-75 / #57)."""

    TABLE = "email_verification_tokens"
    COLUMNS = "id, user_id, token_hash, expires_at, used_at, created_at"

    def __init__(self, supabase_client: Any = None) -> None:
        self.supabase = supabase_client
        self._local_tokens: list[dict[str, Any]] = []

    def create_token(
        self,
        user_id: int,
        token_hash: str,
        expires_at: datetime,
        created_at: datetime | None = None,
    ) -> dict[str, Any]:
        now_dt = created_at or datetime.now(UTC)
        payload = {
            "user_id": int(user_id),
            "token_hash": str(token_hash),
            "expires_at": expires_at.astimezone(UTC).isoformat(),
            "created_at": now_dt.astimezone(UTC).isoformat(),
        }

        if self.supabase is not None:
            response = self.supabase.table(self.TABLE).insert(payload).execute()
            rows = getattr(response, "data", None) or []
            return dict(rows[0]) if rows else dict(payload)

        record = {
            "id": len(self._local_tokens) + 1,
            **payload,
            "used_at": None,
        }
        self._local_tokens.append(record)
        return dict(record)

    def delete_token(self, token_id: Any) -> None:
        if token_id is None:
            return
        if self.supabase is not None:
            self.supabase.table(self.TABLE).delete().eq("id", int(token_id)).execute()
            return

        self._local_tokens = [
            t for t in self._local_tokens if int(t.get("id", -1)) != int(token_id)
        ]

    def get_by_hash(self, token_hash: str) -> dict[str, Any] | None:
        if self.supabase is not None:
            response = (
                self.supabase.table(self.TABLE)
                .select(self.COLUMNS)
                .eq("token_hash", str(token_hash))
                .limit(1)
                .execute()
            )
            rows = getattr(response, "data", None) or []
            return dict(rows[0]) if rows else None

        for t in self._local_tokens:
            if t.get("token_hash") == str(token_hash):
                return dict(t)
        return None

    def get_latest_by_user(self, user_id: int) -> dict[str, Any] | None:
        if self.supabase is not None:
            response = (
                self.supabase.table(self.TABLE)
                .select(self.COLUMNS)
                .eq("user_id", int(user_id))
                .order("created_at", desc=True)
                .order("id", desc=True)
                .limit(1)
                .execute()
            )
            rows = getattr(response, "data", None) or []
            return dict(rows[0]) if rows else None

        matching = [
            dict(t) for t in self._local_tokens if int(t.get("user_id", -1)) == int(user_id)
        ]
        if not matching:
            return None
        matching.sort(
            key=lambda t: (str(t.get("created_at") or ""), int(t.get("id") or 0)),
            reverse=True,
        )
        return matching[0]

    def consume_token(self, token_hash: str, used_at: datetime) -> dict[str, Any] | None:
        used_iso = used_at.astimezone(UTC).isoformat()
        if self.supabase is not None:
            response = (
                self.supabase.table(self.TABLE)
                .update({"used_at": used_iso})
                .eq("token_hash", str(token_hash))
                .is_("used_at", "null")
                .execute()
            )
            rows = getattr(response, "data", None) or []
            return dict(rows[0]) if rows else None

        for t in self._local_tokens:
            if t.get("token_hash") == str(token_hash) and t.get("used_at") is None:
                t["used_at"] = used_iso
                return dict(t)
        return None
