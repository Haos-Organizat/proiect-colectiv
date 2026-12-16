from typing import Any

from backend.application.evenimente.service import este_ciorna
from backend.infrastructure.favorite_repository import FavoriteAlreadyExistsError


def _parse_event_id(event_id: Any) -> int | None:
    if isinstance(event_id, bool):
        return None
    try:
        parsed = int(event_id)
    except (ValueError, TypeError):
        return None
    return parsed if parsed > 0 else None


class FavoriteService:
    def __init__(self, favorite_repository: Any, eveniment_repository: Any) -> None:
        self.favorite_repository = favorite_repository
        self.eveniment_repository = eveniment_repository

    def list_favorite_events(self, user_id: int) -> list[dict[str, Any]]:
        favorite_ids: list[int] = self.favorite_repository.list_event_ids_by_user(user_id)
        if not favorite_ids:
            return []

        get_by_id_fn = getattr(self.eveniment_repository, "get_by_id", None)
        get_inscrieri_fn = getattr(self.eveniment_repository, "get_inscrieri_by_eveniment", None)

        events: list[dict[str, Any]] = []
        for event_id in favorite_ids:
            ev = get_by_id_fn(event_id) if callable(get_by_id_fn) else None
            # Un eveniment trecut înapoi în ciornă nu mai e public, deci nu apare nici aici.
            if ev is None or este_ciorna(ev.status):
                continue

            inscrieri = get_inscrieri_fn(event_id) if callable(get_inscrieri_fn) else []
            active_count = sum(
                1
                for i in inscrieri
                if isinstance(i, dict) and str(i.get("status", "")).strip().lower() == "activa"
            )
            item = ev.to_dict()
            item["locuri_ramase"] = max(0, ev.numar_locuri - active_count)
            item["este_favorit"] = True
            events.append(item)

        return events

    def add_favorite(self, user_id: int, event_id: Any) -> dict[str, Any]:
        parsed_id = _parse_event_id(event_id)
        if parsed_id is None:
            return {"error": "Evenimentul nu a fost găsit.", "code": 404}

        get_by_id_fn = getattr(self.eveniment_repository, "get_by_id", None)
        ev = get_by_id_fn(parsed_id) if callable(get_by_id_fn) else None
        if ev is None or este_ciorna(ev.status):
            return {"error": "Evenimentul nu a fost găsit.", "code": 404}

        if self.favorite_repository.is_favorite(user_id, parsed_id):
            return {"error": "Evenimentul este deja salvat la favorite.", "code": 409}

        try:
            self.favorite_repository.add(user_id, parsed_id)
        except FavoriteAlreadyExistsError:
            return {"error": "Evenimentul este deja salvat la favorite.", "code": 409}

        return {
            "favorite": {"event_id": parsed_id, "este_favorit": True},
            "code": 201,
        }

    def remove_favorite(self, user_id: int, event_id: Any) -> dict[str, Any]:
        parsed_id = _parse_event_id(event_id)
        if parsed_id is None:
            return {"error": "Evenimentul nu a fost găsit.", "code": 404}

        removed = self.favorite_repository.remove(user_id, parsed_id)
        if not removed:
            return {"error": "Evenimentul nu se află la favorite.", "code": 404}

        return {
            "favorite": {"event_id": parsed_id, "este_favorit": False},
            "code": 200,
        }
