from typing import Any

from backend.application.tickets.service import TicketService
from backend.infrastructure.tickets_repository import TicketRepository
from flask import Blueprint, jsonify
from flask_login import current_user, login_required

tickets_bp = Blueprint("tickets", __name__)


@tickets_bp.route("/api/me/tickets", methods=["GET"])
@login_required
def list_my_tickets() -> tuple[Any, int]:
    """Tickets of the logged-in user only: the user id comes from the session, never the request."""
    import backend.api.index as api_index

    supabase_obj: Any = getattr(api_index, "supabase_client", getattr(api_index, "supabase", None))
    first_name = getattr(current_user, "first_name", "") or ""
    last_name = getattr(current_user, "last_name", "") or ""

    service = TicketService(TicketRepository(supabase_obj))
    result = service.list_my_tickets(
        getattr(current_user, "id", None), f"{first_name} {last_name}".strip()
    )
    if "error" in result:
        return jsonify({"error": result["error"]}), int(result["code"])
    return jsonify(result["tickets"]), int(result["code"])


@tickets_bp.route("/api/me/tickets/<int:ticket_id>/renuntare", methods=["POST"])
@login_required
def renunta_la_inscriere(ticket_id: int) -> tuple[Any, int]:
    """Cancels the logged-in user's registration; responds with the updated ticket."""
    import backend.api.index as api_index

    supabase_obj: Any = getattr(api_index, "supabase_client", getattr(api_index, "supabase", None))
    first_name = getattr(current_user, "first_name", "") or ""
    last_name = getattr(current_user, "last_name", "") or ""

    service = TicketService(TicketRepository(supabase_obj))
    result = service.renunta(
        getattr(current_user, "id", None), ticket_id, f"{first_name} {last_name}".strip()
    )
    if "error" in result:
        return jsonify({"error": result["error"]}), int(result["code"])
    return jsonify(result["ticket"]), int(result["code"])
