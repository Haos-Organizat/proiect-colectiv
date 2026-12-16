"""KAN / #36 Lista participantilor pentru organizator si admin."""

import unicodedata
from typing import Any

from backend.infrastructure.participanti_repository import ACTIVE_REGISTRATION_STATUSES


def _normalize_text(value: str) -> str:
    """Lowercase and strip diacritics so Romanian search works with or without accents."""
    decomposed = unicodedata.normalize("NFD", value.strip().lower())
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def _extract_user_info(row: dict[str, Any]) -> dict[str, Any]:
    raw_user = row.get("users")
    if isinstance(raw_user, dict):
        return raw_user
    if isinstance(raw_user, list) and raw_user and isinstance(raw_user[0], dict):
        return raw_user[0]
    return {}


class ParticipantiService:
    """Use-case service for listing active participants of an event (#36)."""

    def __init__(self, repository: Any) -> None:
        self.repository = repository

    def list_participants(
        self,
        event_id: int,
        user_id: int | None,
        user_role: str | None,
        search: str = "",
    ) -> dict[str, Any]:
        """Return active participants for an event.

        Only the event creator and administrators have access.
        Cancelled registrations ('anulata' / 'cancelled') are excluded.
        """
        if user_id is None:
            return {
                "error": {
                    "code": "unauthenticated",
                    "message": "Autentifică-te pentru a continua.",
                },
                "code": 401,
            }

        if user_role not in ("organizator", "admin"):
            return {
                "error": {
                    "code": "forbidden",
                    "message": "Doar creatorul evenimentului și adminul au acces.",
                },
                "code": 403,
            }

        event = self.repository.get_event(event_id)
        if event is None:
            return {
                "error": {"code": "not_found", "message": "Evenimentul nu a fost găsit."},
                "code": 404,
            }

        if user_role != "admin" and str(event.get("organizer_id")) != str(user_id):
            return {
                "error": {
                    "code": "forbidden",
                    "message": "Doar creatorul evenimentului și adminul au acces.",
                },
                "code": 403,
            }

        rows = self.repository.list_active_participants(event_id)
        normalized_query = _normalize_text(search) if isinstance(search, str) else ""

        participants: list[dict[str, str]] = []
        for row in rows:
            status = str(row.get("status", "")).strip().lower()
            if status not in ACTIVE_REGISTRATION_STATUSES:
                continue

            user_info = _extract_user_info(row)
            first_name = str(user_info.get("first_name") or "").strip()
            last_name = str(user_info.get("last_name") or "").strip()
            holder_name = f"{first_name} {last_name}".strip()
            email = str(user_info.get("email") or "").strip()

            if normalized_query:
                haystack = _normalize_text(
                    f"{first_name} {last_name} {last_name} {first_name} {email}"
                )
                if normalized_query not in haystack:
                    continue

            participants.append(
                {
                    "ticketId": str(row.get("id", "")),
                    "code": str(row.get("code") or ""),
                    "status": str(row.get("status") or ""),
                    "purchasedAt": str(row.get("purchased_at") or ""),
                    "firstName": first_name,
                    "lastName": last_name,
                    "holderName": holder_name,
                    "email": email,
                }
            )

        return {"participants": participants, "code": 200}
