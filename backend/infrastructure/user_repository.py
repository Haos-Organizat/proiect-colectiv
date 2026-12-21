from datetime import UTC, datetime
from typing import Any

from backend.domain.user import User


class UserRepository:
    def __init__(self, supabase_client: Any) -> None:
        self.supabase: Any = supabase_client

    def get_by_email(self, email: str) -> User | None:
        if not email or not self.supabase:
            return None

        response: Any = (
            self.supabase.table("users").select("*").eq("email", email.strip().lower()).execute()
        )

        if response.data and len(response.data) > 0:
            u: Any = response.data[0]
            return User(
                id=u["id"],
                email=u["email"],
                password_hash=u["password_hash"],
                first_name=u["first_name"],
                last_name=u["last_name"],
                birth_date=u.get("birth_date"),
                phone=u.get("phone"),
                role=u.get("role", "participant"),
                status=u.get("status", "activ"),
                email_verified=bool(u.get("email_verified", True)),
            )
        return None

    def get_by_id(self, user_id: Any) -> User | None:
        if user_id is None or not self.supabase:
            return None

        response: Any = self.supabase.table("users").select("*").eq("id", int(user_id)).execute()

        if response.data and len(response.data) > 0:
            u: Any = response.data[0]
            return User(
                id=u["id"],
                email=u["email"],
                password_hash=u["password_hash"],
                first_name=u["first_name"],
                last_name=u["last_name"],
                birth_date=u.get("birth_date"),
                phone=u.get("phone"),
                role=u.get("role", "participant"),
                status=u.get("status", "activ"),
                email_verified=bool(u.get("email_verified", True)),
            )
        return None

    def save(self, user: User) -> User:
        user_data: dict[str, Any] = {
            "email": user.email,
            "password_hash": user.password_hash,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "birth_date": str(user.birth_date) if user.birth_date else None,
            "phone": user.phone,
            "role": user.role,
            "status": user.status,
            "email_verified": bool(user.email_verified),
        }

        response: Any = self.supabase.table("users").insert(user_data).select().execute()

        if response.data and len(response.data) > 0:
            user.id = response.data[0]["id"]

        return user

    def update(self, user: User) -> User:
        if not self.supabase or user.id is None:
            return user

        user_data: dict[str, Any] = {
            "first_name": user.first_name,
            "last_name": user.last_name,
        }
        self.supabase.table("users").update(user_data).eq("id", int(user.id)).execute()
        return user

    def mark_email_verified(self, user_id: int) -> User | None:
        if not self.supabase:
            return None
        self.supabase.table("users").update(
            {
                "email_verified": True,
                "email_verified_at": datetime.now(UTC).isoformat(),
            }
        ).eq("id", int(user_id)).execute()
        return self.get_by_id(user_id)

    def lista_admin(self) -> list[dict[str, Any]]:
        response: Any = (
            self.supabase.table("users")
            .select("id, first_name, last_name, email, role, status, created_at")
            .order("created_at", desc=True)
            .execute()
        )
        return list(response.data or [])

    def seteaza_status(self, user_id: int, status: str) -> dict[str, Any] | None:
        response: Any = (
            self.supabase.table("users").update({"status": status}).eq("id", int(user_id)).execute()
        )
        if not response.data:
            return None
        u: Any = response.data[0]
        return {
            "id": u["id"],
            "first_name": u["first_name"],
            "last_name": u["last_name"],
            "email": u["email"],
            "role": u["role"],
            "status": u["status"],
            "created_at": u.get("created_at"),
        }
