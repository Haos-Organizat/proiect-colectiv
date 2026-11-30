"""
Blueprint: /api/organizer/* (event editing)

Handles fetching a single organizer event for pre-filling the edit form
and updating an event. All routes require the caller to be authenticated
and to hold the 'organizator' (or 'admin') role.
"""

from collections.abc import Callable
from datetime import datetime, timedelta
from functools import wraps
from typing import Any

from backend.infrastructure.evenimente_repository import EvenimentRepository
from flask import Blueprint, jsonify, request
from flask_login import current_user

organizer_bp = Blueprint("organizer", __name__)

# ---------------------------------------------------------------------------
# Auth helpers
# ---------------------------------------------------------------------------


def _require_organizer_or_admin() -> Any:
    """Return the current user or raise 401/403."""
    if not getattr(current_user, "is_authenticated", False):
        return None, (
            jsonify({"error": {"code": "unauthenticated", "message": "Log in to continue."}}),
            401,
        )
    role = getattr(current_user, "role", None)
    is_active = getattr(current_user, "is_active", True)
    if not is_active or role not in ("organizator", "admin"):
        return None, (
            jsonify(
                {"error": {"code": "forbidden", "message": "Only organizer accounts can do this."}}
            ),
            403,
        )
    return current_user, None


def organizer_required(f: Callable[..., Any]) -> Callable[..., Any]:
    @wraps(f)
    def decorated(*args: Any, **kwargs: Any) -> Any:
        _user, err = _require_organizer_or_admin()
        if err:
            return err
        return f(*args, **kwargs)

    return decorated


# ---------------------------------------------------------------------------
# Repository factory (avoids circular imports)
# ---------------------------------------------------------------------------


def _repo() -> EvenimentRepository:
    import backend.api.index as api_index

    supabase_obj: Any = getattr(api_index, "supabase_client", getattr(api_index, "supabase", None))
    return EvenimentRepository(supabase_obj)


# ---------------------------------------------------------------------------
# Serialisation helpers
# ---------------------------------------------------------------------------

_STATUS_MAP = {
    "activ": "published",
    "draft": "draft",
    "anulat": "cancelled",
    "cancelled": "cancelled",
    "published": "published",
}

_CATEGORY_TO_FRONTEND = {
    "sport": "sport",
    "it": "tech",
    "tehnologie": "tech",
    "tech": "tech",
    "cultura": "culture",
    "cultură": "culture",
    "cultural": "culture",
    "culture": "culture",
    "petrecere": "party",
    "petreceri": "party",
    "party": "party",
    "voluntariat": "volunteering",
    "volunteering": "volunteering",
    "educatie": "education",
    "educație": "education",
    "education": "education",
    "altele": "other",
    "other": "other",
    "muzica": "other",
    "muzică": "other",
    "concert": "other",
    "cariera": "other",
    "carieră": "other",
    "career": "other",
    "workshop": "other",
}


def _category_to_frontend(raw: str) -> str:
    return _CATEGORY_TO_FRONTEND.get((raw or "").strip().lower(), "other")


def _to_organizer_event(row: dict[str, Any]) -> dict[str, Any]:
    """
    Convert a raw DB row (events table) to the OrganizerEvent shape the
    frontend expects (api-contract.md / frontend/src/types/api.ts).
    """
    raw_status = row.get("status", "activ")
    frontend_status = _STATUS_MAP.get(raw_status, "published")

    capacity: int = row.get("capacity") or 0
    tickets_sold: int = row.get("tickets_sold") or 0
    price_amount: int = round(float(row.get("price") or 0) * 100)

    start_time = str(row.get("start_time") or "")
    end_time = row.get("end_time")
    if not end_time and start_time:
        try:
            s_dt = datetime.fromisoformat(start_time)
            end_time = (s_dt + timedelta(hours=3)).isoformat()
        except Exception:  # noqa: BLE001
            end_time = start_time
    elif not end_time:
        end_time = start_time

    organizer_id = row.get("organizer_id")

    raw_loc = row.get("location") or row.get("venue") or ""
    venue = raw_loc
    city = row.get("city") or ""
    if not city and ", " in raw_loc:
        parts = raw_loc.rsplit(", ", 1)
        venue = parts[0]
        city = parts[1]

    return {
        # EventSummary fields
        "id": str(row.get("id", "")),
        "slug": row.get("slug") or str(row.get("id", "")),
        "title": row.get("title", ""),
        "category": _category_to_frontend(row.get("category", "")),
        "startsAt": start_time,
        "endsAt": end_time,
        "venue": venue,
        "city": city or "Cluj-Napoca",
        "imageUrl": row.get("image_url") or "/mock/events/hero.webp",
        "price": {"amount": price_amount, "currency": "RON"},
        "ticketsLeft": max(0, capacity - tickets_sold),
        # EventDetail extras
        "description": row.get("description", ""),
        "organizer": {
            "id": str(organizer_id) if organizer_id else "",
            "name": row.get("organizer_name", ""),
        },
        "capacity": capacity,
        "maxPerOrder": row.get("max_per_order") or 10,
        # OrganizerEvent extras
        "status": frontend_status,
        "ticketsSold": tickets_sold,
        "revenue": {"amount": price_amount * tickets_sold, "currency": "RON"},
    }


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@organizer_bp.route("/api/organizer/events/<int:event_id>", methods=["GET"])
@organizer_required
def get_organizer_event(event_id: int) -> tuple[Any, int]:
    """
    GET /api/organizer/events/<id>
    Returns a single event. Only the creator or an admin may access it.
    """
    repo = _repo()
    user_id = getattr(current_user, "id", None)
    role = getattr(current_user, "role", "")

    if repo.supabase is not None:
        response = repo.supabase.table("events").select("*").eq("id", event_id).execute()
        rows = getattr(response, "data", None) or []
        if not rows:
            return jsonify({"error": {"code": "not_found", "message": "Event not found."}}), 404
        row = rows[0]
        if role != "admin" and str(row.get("organizer_id")) != str(user_id):
            return jsonify({"error": {"code": "forbidden", "message": "Access denied."}}), 403

        # Numărăm înscrișii activi pentru acest eveniment
        try:
            t_resp = (
                repo.supabase.table("tickets")
                .select("id", count="exact")
                .eq("event_id", event_id)
                .neq("status", "cancelled")
                .neq("status", "anulat")
                .execute()
            )
            row["tickets_sold"] = (
                t_resp.count
                if t_resp.count is not None
                else len(getattr(t_resp, "data", None) or [])
            )
        except Exception:  # noqa: BLE001
            row["tickets_sold"] = 0

        return jsonify(_to_organizer_event(row)), 200

    # In-memory fallback
    ev = repo.get_by_id(event_id)
    if not ev:
        return jsonify({"error": {"code": "not_found", "message": "Event not found."}}), 404
    if role != "admin" and ev.creator_id != user_id:
        return jsonify({"error": {"code": "forbidden", "message": "Access denied."}}), 403
    row = repo.to_row(ev)
    row["id"] = ev.id
    return jsonify(_to_organizer_event(row)), 200


@organizer_bp.route("/api/organizer/events/<int:event_id>", methods=["PATCH", "PUT"])
@organizer_bp.route("/api/evenimente/<int:event_id>", methods=["PATCH", "PUT"])
@organizer_required
def update_organizer_event(event_id: int) -> tuple[Any, int]:
    """
    PATCH /api/organizer/events/<id> sau PATCH /api/evenimente/<id>
    Update an event. Only the creator or an admin may edit.
    Validations:
      - Past or cancelled events cannot be edited.
      - Capacity cannot be reduced below the number of active enrolled participants.
      - Same field validations as on create.
    """
    repo = _repo()
    user_id = getattr(current_user, "id", None)
    role = getattr(current_user, "role", "")

    # 1. Calculăm numărul de înscriși activi
    active_tickets = 0
    if repo.supabase is not None:
        try:
            t_resp = (
                repo.supabase.table("tickets")
                .select("id", count="exact")
                .eq("event_id", event_id)
                .neq("status", "cancelled")
                .neq("status", "anulat")
                .execute()
            )
            active_tickets = (
                t_resp.count
                if t_resp.count is not None
                else len(getattr(t_resp, "data", None) or [])
            )
        except Exception:  # noqa: BLE001
            active_tickets = 0

    data: dict[str, Any] = request.get_json(silent=True) or {}

    from backend.application.evenimente.service import EvenimentService

    service = EvenimentService(repo)
    result = service.update_eveniment(
        event_id=event_id,
        data=data,
        user_id=user_id,
        user_role=role,
        active_tickets=active_tickets,
    )

    if "error" in result:
        err_msg = result["error"]
        return (
            jsonify(
                {"error": {"code": "validation_error", "message": err_msg}, "message": err_msg}
            ),
            int(result["code"]),
        )
    if "errors" in result:
        return (
            jsonify(
                {
                    "error": {
                        "code": "validation_error",
                        "message": "Check the highlighted fields.",
                        "fields": result["errors"],
                    },
                    "errors": result["errors"],
                }
            ),
            int(result["code"]),
        )

    ev_dict = result.get("eveniment", {})

    # Dacă suntem pe Supabase, sincronizăm și câmpurile adiționale dacă există
    if repo.supabase is not None:
        refreshed = repo.supabase.table("events").select("*").eq("id", event_id).execute()
        refreshed_rows = getattr(refreshed, "data", None) or []
        if refreshed_rows:
            refreshed_rows[0]["tickets_sold"] = active_tickets
            return jsonify(_to_organizer_event(refreshed_rows[0])), 200

    ev_dict["tickets_sold"] = active_tickets
    ev_row = {
        "id": ev_dict.get("id"),
        "title": ev_dict.get("titlu"),
        "description": ev_dict.get("descriere"),
        "category": ev_dict.get("categorie"),
        "start_time": ev_dict.get("data_ora"),
        "location": ev_dict.get("loc"),
        "capacity": ev_dict.get("numar_locuri"),
        "status": ev_dict.get("status"),
        "image_url": ev_dict.get("poza"),
        "price": ev_dict.get("pret", 0),
        "organizer_id": ev_dict.get("creator_id"),
        "tickets_sold": active_tickets,
    }
    return jsonify(_to_organizer_event(ev_row)), 200
