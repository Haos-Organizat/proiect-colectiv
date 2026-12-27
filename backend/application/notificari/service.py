"""In-app notifications service (KAN-72 / #54).

Handles listing, unread counts, read-state updates, and non-blocking creation
of notifications for organizer requests and event updates/cancellations.
"""

import logging
from collections.abc import Sequence
from typing import Any

from backend.application.evenimente.notification_emails import format_event_datetime

logger = logging.getLogger(__name__)


def _serialize(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "tip": row.get("type", ""),
        "mesaj": row.get("message", ""),
        "link": row.get("link") or "/",
        "citita": bool(row.get("is_read", False)),
        "created_at": str(row.get("created_at") or ""),
    }


def _dedupe_ids(user_ids: Sequence[int]) -> list[int]:
    result: list[int] = []
    seen: set[int] = set()
    for raw_id in user_ids:
        uid = int(raw_id)
        if uid not in seen:
            seen.add(uid)
            result.append(uid)
    return result


class NotificariService:
    def __init__(self, repository: Any) -> None:
        self.repo = repository

    def lista_pentru_utilizator(self, user_id: int) -> dict[str, Any]:
        rows = self.repo.list_by_user(int(user_id))
        unread = self.repo.count_unread(int(user_id))
        return {
            "notificari": [_serialize(r) for r in rows],
            "necitite": int(unread),
            "code": 200,
        }

    def marcheaza_citita(self, user_id: int, notification_id: Any) -> dict[str, Any]:
        if isinstance(notification_id, bool):
            return {"error": "Notificarea nu a fost găsită.", "code": 404}
        try:
            parsed_id = int(notification_id)
        except (ValueError, TypeError):
            return {"error": "Notificarea nu a fost găsită.", "code": 404}
        if parsed_id <= 0:
            return {"error": "Notificarea nu a fost găsită.", "code": 404}

        updated = self.repo.mark_read(parsed_id, int(user_id))
        if updated is None:
            return {"error": "Notificarea nu a fost găsită.", "code": 404}
        return {"notificare": _serialize(updated), "code": 200}

    def marcheaza_toate_citite(self, user_id: int) -> dict[str, Any]:
        count = int(self.repo.mark_all_read(int(user_id)))
        return {"actualizate": count, "necitite": 0, "code": 200}

    def _safe_create(self, rows: list[dict[str, Any]], context: str) -> int:
        if not rows:
            return 0
        try:
            created = self.repo.create_many(rows)
            return len(created)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Failed to create %s notification(s): %s", context, exc)
            return 0

    def notifica_cerere_noua(self, organization_name: str, requester_name: str = "") -> int:
        try:
            admin_ids = self.repo.get_admin_ids()
        except Exception as exc:  # noqa: BLE001
            logger.warning("Failed to fetch admin IDs for notification: %s", exc)
            return 0

        org = (organization_name or "").strip() or "Unknown organization"
        requester = (requester_name or "").strip()
        if requester:
            message = f'New organizer request from {requester} for "{org}".'
        else:
            message = f'New organizer request for "{org}".'

        rows = [
            {
                "user_id": uid,
                "type": "cerere_noua",
                "message": message,
                "link": "/admin/cereri",
                "is_read": False,
            }
            for uid in _dedupe_ids(admin_ids)
        ]
        return self._safe_create(rows, "cerere_noua")

    def notifica_cerere_aprobata(self, user_id: int, organization_name: str) -> int:
        org = (organization_name or "").strip() or "your organization"
        row = {
            "user_id": int(user_id),
            "type": "cerere_aprobata",
            "message": f'Your organizer account request for "{org}" has been approved.',
            "link": "/profile",
            "is_read": False,
        }
        return self._safe_create([row], "cerere_aprobata")

    def notifica_cerere_respinsa(
        self,
        user_id: int,
        organization_name: str,
        reason: str | None = None,
    ) -> int:
        org = (organization_name or "").strip() or "your organization"
        clean_reason = (reason or "").strip()
        if clean_reason:
            message = (
                f'Your organizer account request for "{org}" was rejected. Reason: {clean_reason}'
            )
        else:
            message = f'Your organizer account request for "{org}" was rejected.'
        row = {
            "user_id": int(user_id),
            "type": "cerere_respinsa",
            "message": message,
            "link": "/profile",
            "is_read": False,
        }
        return self._safe_create([row], "cerere_respinsa")

    def notifica_eveniment_modificat(
        self,
        user_ids: Sequence[int],
        event_id: int,
        event_title: str,
        *,
        old_date: str,
        new_date: str,
        old_location: str,
        new_location: str,
        date_changed: bool,
        location_changed: bool,
    ) -> int:
        if not user_ids or (not date_changed and not location_changed):
            return 0

        title = (event_title or "").strip() or "UniConnect Event"
        old_date_fmt = format_event_datetime(old_date)
        new_date_fmt = format_event_datetime(new_date)
        old_loc = (old_location or "").strip()
        new_loc = (new_location or "").strip()

        if date_changed and location_changed:
            message = f'"{title}" was updated: new date {new_date_fmt}, new location {new_loc}.'
        elif date_changed:
            message = f'"{title}" changed date/time from {old_date_fmt} to {new_date_fmt}.'
        else:
            message = f'"{title}" changed location from {old_loc} to {new_loc}.'

        link = f"/events/{int(event_id)}"
        rows = [
            {
                "user_id": uid,
                "type": "eveniment_modificat",
                "message": message,
                "link": link,
                "is_read": False,
            }
            for uid in _dedupe_ids(user_ids)
        ]
        return self._safe_create(rows, "eveniment_modificat")

    def notifica_eveniment_anulat(
        self,
        user_ids: Sequence[int],
        event_id: int,
        event_title: str,
    ) -> int:
        if not user_ids:
            return 0

        title = (event_title or "").strip() or "UniConnect Event"
        link = f"/events/{int(event_id)}"
        rows = [
            {
                "user_id": uid,
                "type": "eveniment_anulat",
                "message": f'The event "{title}" has been cancelled.',
                "link": link,
                "is_read": False,
            }
            for uid in _dedupe_ids(user_ids)
        ]
        return self._safe_create(rows, "eveniment_anulat")
