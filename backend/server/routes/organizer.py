"""
Blueprint: /api/organizer/*

Handles organizer-specific event listing and participants.
All routes require the caller to be authenticated and to hold the 'organizator' (or 'admin') role.
"""

from collections.abc import Callable
from datetime import datetime, timedelta
from functools import wraps
from typing import Any

from backend.application.participanti.service import ParticipantiService
from backend.application.tickets.service import TicketService
from backend.infrastructure.evenimente_repository import EvenimentRepository
from backend.infrastructure.image_storage import (
    MAX_IMAGE_BYTES,
    EventImageStorage,
    ImageUploadError,
)
from backend.infrastructure.participanti_repository import ParticipantiRepository
from backend.infrastructure.tickets_repository import TicketRepository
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


def _ticket_repo() -> TicketRepository:
    import backend.api.index as api_index

    supabase_obj: Any = getattr(api_index, "supabase_client", getattr(api_index, "supabase", None))
    return TicketRepository(supabase_obj)


def _participanti_repo() -> ParticipantiRepository:
    import backend.api.index as api_index

    supabase_obj: Any = getattr(api_index, "supabase_client", getattr(api_index, "supabase", None))
    return ParticipantiRepository(supabase_obj)


def _image_storage() -> EventImageStorage:
    import backend.api.index as api_index

    supabase_obj: Any = getattr(api_index, "supabase_client", getattr(api_index, "supabase", None))
    return EventImageStorage(supabase_obj)


# ---------------------------------------------------------------------------
# Serialisation helpers
# ---------------------------------------------------------------------------

_STATUS_MAP = {
    "activ": "published",
    "draft": "draft",
    "ciorna": "draft",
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


@organizer_bp.route("/api/organizer/events", methods=["GET"])
@organizer_required
def list_organizer_events() -> tuple[Any, int]:
    """
    GET /api/organizer/events
    Returns all events created by the logged-in organizer,
    sorted by start_time ascending.
    """
    repo = _repo()
    user_id = getattr(current_user, "id", None)
    role = getattr(current_user, "role", "")

    if repo.supabase is not None:
        stmt = repo.supabase.table("events").select("*")
        if role != "admin":
            stmt = stmt.eq("organizer_id", user_id)
        response = stmt.order("start_time", desc=False).execute()
        rows = getattr(response, "data", None) or []

        # Calculăm numărul de înscriși activi pentru fiecare eveniment
        event_ids = [r["id"] for r in rows if "id" in r]
        sold_map: dict[Any, int] = {}
        if event_ids:
            try:
                t_resp = (
                    repo.supabase.table("tickets")
                    .select("event_id")
                    .in_("event_id", event_ids)
                    .eq("status", "activa")
                    .execute()
                )
                for t in getattr(t_resp, "data", None) or []:
                    eid = t.get("event_id")
                    sold_map[eid] = sold_map.get(eid, 0) + 1
            except Exception:  # noqa: BLE001, S110
                pass

        for r in rows:
            r["tickets_sold"] = sold_map.get(r.get("id"), 0)

        events = [_to_organizer_event(r) for r in rows]
    else:
        # In-memory fallback (tests / no DB)
        all_events = repo.list_all()
        if role != "admin":
            all_events = [e for e in all_events if str(e.creator_id) == str(user_id)]
        events = []
        for e in all_events:
            row = repo.to_row(e)
            row["id"] = e.id
            inscrieri = repo.get_inscrieri_by_eveniment(e.id) if e.id is not None else []
            row["tickets_sold"] = sum(
                1
                for i in inscrieri
                if isinstance(i, dict) and str(i.get("status", "")).strip().lower() == "activa"
            )
            events.append(_to_organizer_event(row))

    return jsonify(events), 200


@organizer_bp.route("/api/organizer/events/<int:event_id>/participants", methods=["GET"])
@organizer_required
def list_participants(event_id: int) -> tuple[Any, int]:
    """
    GET /api/organizer/events/<id>/participants
    Returns active registrations for a given event (excluding cancelled ones).
    Supports optional search via `?q=` or `?cauta=`.
    Only accessible to the event creator or an admin.
    """
    search = request.args.get("q") or request.args.get("cauta") or ""
    service = ParticipantiService(_participanti_repo())
    result = service.list_participants(
        event_id,
        user_id=getattr(current_user, "id", None),
        user_role=getattr(current_user, "role", None),
        search=search,
    )
    if "error" in result:
        return jsonify({"error": result["error"]}), int(result["code"])
    return jsonify(result["participants"]), int(result["code"])


@organizer_bp.route("/api/organizer/events/<int:event_id>/scan", methods=["GET"])
@organizer_required
def get_scan_summary(event_id: int) -> tuple[Any, int]:
    """GET /api/organizer/events/<id>/scan: event info and checked-in counters."""
    service = TicketService(_ticket_repo())
    result = service.get_scan_summary(
        event_id,
        user_id=getattr(current_user, "id", None),
        user_role=getattr(current_user, "role", None),
    )
    if "error" in result:
        return jsonify({"error": result["error"]}), int(result["code"])
    return jsonify(result["summary"]), int(result["code"])


@organizer_bp.route("/api/organizer/events/<int:event_id>/scan", methods=["POST"])
@organizer_required
def scan_event_ticket(event_id: int) -> tuple[Any, int]:
    """POST /api/organizer/events/<id>/scan: validates and marks a ticket as used at the door."""
    payload: dict[str, Any] = request.get_json(silent=True) or {}
    raw_code = payload.get("code") if payload.get("code") is not None else payload.get("qrPayload")

    service = TicketService(_ticket_repo())
    result = service.scan_ticket(
        event_id,
        raw_code,
        user_id=getattr(current_user, "id", None),
        user_role=getattr(current_user, "role", None),
    )
    if "error" in result:
        return jsonify({"error": result["error"]}), int(result["code"])
    return jsonify(result["result"]), int(result["code"])


@organizer_bp.route("/api/organizer/uploads", methods=["POST"])
@organizer_required
def upload_event_image() -> tuple[Any, int]:
    """POST /api/organizer/uploads: upload an event cover photo (JPG, JPEG, PNG; max 2 MB)."""
    uploaded = request.files.get("file")
    if uploaded is None or not uploaded.filename:
        msg = "Alege o imagine (JPG, JPEG sau PNG)."
        return (
            jsonify(
                {
                    "error": {
                        "code": "validation_error",
                        "message": msg,
                        "fields": {"file": msg},
                    }
                }
            ),
            422,
        )

    # Read at most MAX_IMAGE_BYTES + 1 bytes so oversized uploads fail fast with 413.
    data = uploaded.stream.read(MAX_IMAGE_BYTES + 1)
    user_id = getattr(current_user, "id", None)
    storage = _image_storage()
    try:
        public_url = storage.upload(
            filename=uploaded.filename,
            content_type=uploaded.mimetype or "",
            data=data,
            owner_id=int(user_id) if user_id is not None else None,
        )
    except ImageUploadError as exc:
        return (
            jsonify(
                {
                    "error": {
                        "code": exc.code,
                        "message": exc.message,
                        "fields": {"file": exc.message},
                    }
                }
            ),
            exc.status_code,
        )

    # If the form is replacing an unsaved upload from the same session, remove the old draft file.
    previous_url = (request.form.get("previousUrl") or "").strip()
    if previous_url and previous_url != public_url and user_id is not None:
        storage.delete_by_url(previous_url, required_owner_id=int(user_id))

    return jsonify({"url": public_url}), 201
