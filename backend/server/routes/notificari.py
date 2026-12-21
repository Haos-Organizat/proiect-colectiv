from typing import Any

from backend.application.notificari.service import NotificariService
from backend.infrastructure.notificari_repository import NotificariRepository
from flask import Blueprint, jsonify
from flask_login import current_user

notificari_bp = Blueprint("notificari", __name__)

EROARE_SERVER = "A apărut o eroare, încearcă din nou."


def _service() -> NotificariService:
    import backend.api.index as api_index

    supabase_obj: Any = getattr(api_index, "supabase_client", getattr(api_index, "supabase", None))
    return NotificariService(NotificariRepository(supabase_obj))


def _require_auth() -> int | None:
    if not getattr(current_user, "is_authenticated", False):
        return None
    uid = getattr(current_user, "id", None)
    return int(uid) if uid is not None else None


@notificari_bp.route("/api/notificari", methods=["GET"])
@notificari_bp.route("/api/notifications", methods=["GET"])
def list_notificari() -> tuple[Any, int]:
    user_id = _require_auth()
    if user_id is None:
        return jsonify({"error": "Autentificare necesară."}), 401
    try:
        result = _service().lista_pentru_utilizator(user_id)
    except Exception:  # noqa: BLE001
        return jsonify({"error": EROARE_SERVER}), 500
    return (
        jsonify({"notificari": result["notificari"], "necitite": result["necitite"]}),
        int(result["code"]),
    )


@notificari_bp.route("/api/notificari/<notification_id>/citita", methods=["PATCH", "POST"])
@notificari_bp.route("/api/notifications/<notification_id>/read", methods=["PATCH", "POST"])
def mark_notificare_read(notification_id: str) -> tuple[Any, int]:
    user_id = _require_auth()
    if user_id is None:
        return jsonify({"error": "Autentificare necesară."}), 401
    try:
        result = _service().marcheaza_citita(user_id, notification_id)
    except Exception:  # noqa: BLE001
        return jsonify({"error": EROARE_SERVER}), 500
    if "error" in result:
        return jsonify({"error": result["error"]}), int(result["code"])
    return jsonify(result["notificare"]), int(result["code"])


@notificari_bp.route("/api/notificari/citeste-toate", methods=["POST", "PATCH"])
@notificari_bp.route("/api/notifications/read-all", methods=["POST", "PATCH"])
def mark_all_notificari_read() -> tuple[Any, int]:
    user_id = _require_auth()
    if user_id is None:
        return jsonify({"error": "Autentificare necesară."}), 401
    try:
        result = _service().marcheaza_toate_citite(user_id)
    except Exception:  # noqa: BLE001
        return jsonify({"error": EROARE_SERVER}), 500
    return (
        jsonify({"actualizate": result["actualizate"], "necitite": result["necitite"]}),
        int(result["code"]),
    )
