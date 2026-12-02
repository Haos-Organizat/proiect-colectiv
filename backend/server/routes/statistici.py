"""Blueprint: GET /api/organizer/statistici (KAN-63, #45 Statistici de prezență)."""

from typing import Any

from backend.application.statistici.service import calculeaza_statistici
from backend.server.routes.organizer import organizer_required
from flask import Blueprint, jsonify
from flask_login import current_user

statistici_bp = Blueprint("statistici", __name__)


@statistici_bp.route("/api/organizer/statistici", methods=["GET"])
@organizer_required
def statistici_organizator() -> tuple[Any, int]:
    """Attendance for the organizer's own events; an admin gets every organizer's events."""
    import backend.api.index as api_index

    supabase: Any = getattr(api_index, "supabase_client", getattr(api_index, "supabase", None))
    if supabase is None:
        return jsonify(calculeaza_statistici([], [])), 200

    stmt = supabase.table("events").select("id, title, start_time, capacity, status, organizer_id")
    if getattr(current_user, "role", "") != "admin":
        stmt = stmt.eq("organizer_id", getattr(current_user, "id", None))
    events = list(getattr(stmt.execute(), "data", None) or [])

    ids = [e["id"] for e in events if e.get("id") is not None]
    tickets: list[dict[str, Any]] = []
    if ids:
        resp = supabase.table("tickets").select("event_id, status").in_("event_id", ids).execute()
        tickets = list(getattr(resp, "data", None) or [])

    return jsonify(calculeaza_statistici(events, tickets)), 200
