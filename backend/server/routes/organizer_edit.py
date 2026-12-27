"""
Blueprint: /api/organizer/* (event editing)

Handles fetching a single organizer event for pre-filling the edit form
and updating an event. All routes require the caller to be authenticated
and to hold the 'organizator' (or 'admin') role.
"""

from typing import Any

from backend.application.notificari.service import NotificariService
from backend.infrastructure.evenimente_repository import EvenimentRepository
from backend.infrastructure.notificari_repository import NotificariRepository
from backend.server.routes.organizer import (
    _image_storage,
    _repo,
    _to_organizer_event,
    organizer_required,
)
from flask import Blueprint, jsonify, request
from flask_login import current_user

organizer_edit_bp = Blueprint("organizer_edit", __name__)


def _count_active_tickets(repo: EvenimentRepository, event_id: int) -> int:
    if repo.supabase is not None:
        try:
            t_resp = (
                repo.supabase.table("tickets")
                .select("id", count="exact")
                .eq("event_id", event_id)
                .eq("status", "activa")
                .execute()
            )
            return (
                t_resp.count
                if t_resp.count is not None
                else len(getattr(t_resp, "data", None) or [])
            )
        except Exception:  # noqa: BLE001
            return 0

    inscrieri = repo.get_inscrieri_by_eveniment(event_id)
    return sum(
        1
        for i in inscrieri
        if isinstance(i, dict) and str(i.get("status", "")).strip().lower() == "activa"
    )


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@organizer_edit_bp.route("/api/organizer/events/<int:event_id>", methods=["GET"])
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

        row["tickets_sold"] = _count_active_tickets(repo, event_id)
        return jsonify(_to_organizer_event(row)), 200

    # In-memory fallback
    ev = repo.get_by_id(event_id)
    if not ev:
        return jsonify({"error": {"code": "not_found", "message": "Event not found."}}), 404
    if role != "admin" and ev.creator_id != user_id:
        return jsonify({"error": {"code": "forbidden", "message": "Access denied."}}), 403
    row = repo.to_row(ev)
    row["id"] = ev.id
    row["tickets_sold"] = _count_active_tickets(repo, event_id)
    return jsonify(_to_organizer_event(row)), 200


@organizer_edit_bp.route("/api/organizer/events/<int:event_id>", methods=["PATCH", "PUT"])
@organizer_edit_bp.route("/api/evenimente/<int:event_id>", methods=["PATCH", "PUT"])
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

    active_tickets = _count_active_tickets(repo, event_id)
    data: dict[str, Any] = request.get_json(silent=True) or {}

    from backend.application.evenimente.service import EvenimentService

    notificari_service = NotificariService(NotificariRepository(repo.supabase))
    service = EvenimentService(
        repo,
        image_deleter=_image_storage().delete_by_url,
        notificari_service=notificari_service,
    )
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
