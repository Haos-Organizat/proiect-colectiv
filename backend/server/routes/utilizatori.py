from typing import Any

from backend.application.utilizatori.service import UtilizatoriService
from backend.infrastructure.user_repository import UserRepository
from backend.server.routes.evenimente import rol_necesar
from flask import Blueprint, jsonify, request
from flask_login import current_user

utilizatori_bp = Blueprint("utilizatori", __name__)

EROARE_SERVER = "A apărut o eroare, încearcă din nou."


def _service() -> UtilizatoriService:
    import backend.api.index as api_index

    supabase_obj: Any = getattr(api_index, "supabase_client", getattr(api_index, "supabase", None))
    return UtilizatoriService(UserRepository(supabase_obj))


def _raspuns(result: dict[str, Any], cheie: str) -> tuple[Any, int]:
    if "errors" in result:
        return jsonify({"errors": result["errors"]}), int(result["code"])
    if "error" in result:
        return jsonify({"error": result["error"]}), int(result["code"])
    return jsonify(result[cheie]), int(result["code"])


@utilizatori_bp.route("/api/admin/utilizatori", methods=["GET"])
@rol_necesar("admin")
def lista_utilizatori() -> tuple[Any, int]:
    cauta = request.args.get("cauta", "")
    rol = request.args.get("rol", "")
    try:
        result = _service().lista(cauta, rol)
    except Exception:  # noqa: BLE001
        return jsonify({"error": EROARE_SERVER}), 500
    return _raspuns(result, "utilizatori")


@utilizatori_bp.route("/api/admin/utilizatori/<int:user_id>/status", methods=["PATCH"])
@rol_necesar("admin")
def schimba_status(user_id: int) -> tuple[Any, int]:
    data: dict[str, Any] = request.get_json(silent=True) or {}
    try:
        result = _service().schimba_status(current_user.id, user_id, data)
    except Exception:  # noqa: BLE001
        return jsonify({"error": EROARE_SERVER}), 500
    return _raspuns(result, "utilizator")
