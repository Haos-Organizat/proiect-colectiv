from typing import Any

from backend.application.favorite.service import FavoriteService
from backend.infrastructure.evenimente_repository import EvenimentRepository
from backend.infrastructure.favorite_repository import FavoriteRepository
from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required

favorite_bp = Blueprint("favorite", __name__)

EROARE_SERVER = "A apărut o eroare, încearcă din nou."


def _service() -> FavoriteService:
    import backend.api.index as api_index

    supabase_obj: Any = getattr(api_index, "supabase_client", getattr(api_index, "supabase", None))
    return FavoriteService(
        favorite_repository=FavoriteRepository(supabase_obj),
        eveniment_repository=EvenimentRepository(supabase_obj),
    )


@favorite_bp.route("/api/me/favorites", methods=["GET"])
@favorite_bp.route("/api/favorite", methods=["GET"])
@login_required
def list_favorites() -> tuple[Any, int]:
    """Returnează evenimentele salvate la favorite de utilizatorul autentificat."""
    try:
        events = _service().list_favorite_events(int(current_user.id))
    except Exception:  # noqa: BLE001
        return jsonify({"error": EROARE_SERVER}), 500
    return jsonify(events), 200


@favorite_bp.route("/api/me/favorites", methods=["POST"])
@favorite_bp.route("/api/favorite", methods=["POST"])
@login_required
def add_favorite_from_body() -> tuple[Any, int]:
    """Adaugă un eveniment la favorite folosind event_id sau eventId din corpul cererii."""
    data: dict[str, Any] = request.get_json(silent=True) or {}
    event_id = data.get("event_id") if "event_id" in data else data.get("eventId")
    try:
        result = _service().add_favorite(int(current_user.id), event_id)
    except Exception:  # noqa: BLE001
        return jsonify({"error": EROARE_SERVER}), 500

    if "error" in result:
        return jsonify({"error": result["error"]}), int(result["code"])
    return jsonify(result["favorite"]), int(result["code"])


@favorite_bp.route("/api/me/favorites/<event_id>", methods=["POST"])
@favorite_bp.route("/api/favorite/<event_id>", methods=["POST"])
@login_required
def add_favorite(event_id: str) -> tuple[Any, int]:
    """Adaugă evenimentul indicat în lista de favorite a utilizatorului autentificat."""
    try:
        result = _service().add_favorite(int(current_user.id), event_id)
    except Exception:  # noqa: BLE001
        return jsonify({"error": EROARE_SERVER}), 500

    if "error" in result:
        return jsonify({"error": result["error"]}), int(result["code"])
    return jsonify(result["favorite"]), int(result["code"])


@favorite_bp.route("/api/me/favorites/<event_id>", methods=["DELETE"])
@favorite_bp.route("/api/favorite/<event_id>", methods=["DELETE"])
@login_required
def remove_favorite(event_id: str) -> tuple[Any, int]:
    """Elimină evenimentul din lista de favorite a utilizatorului autentificat."""
    try:
        result = _service().remove_favorite(int(current_user.id), event_id)
    except Exception:  # noqa: BLE001
        return jsonify({"error": EROARE_SERVER}), 500

    if "error" in result:
        return jsonify({"error": result["error"]}), int(result["code"])
    return jsonify(result["favorite"]), int(result["code"])
