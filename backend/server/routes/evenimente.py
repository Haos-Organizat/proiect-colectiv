from collections.abc import Callable
from functools import wraps
from typing import Any

from backend.application.evenimente.service import EvenimentService
from backend.application.evenimente.validator import CATEGORII_PRINCIPALE
from backend.application.notificari.service import NotificariService
from backend.infrastructure.evenimente_repository import EvenimentRepository
from backend.infrastructure.favorite_repository import FavoriteRepository
from backend.infrastructure.notificari_repository import NotificariRepository
from flask import Blueprint, jsonify, request
from flask_login import current_user

evenimente_bp = Blueprint("evenimente", __name__)


def rol_necesar(rol: str) -> Callable[..., Any]:
    def decorator(f: Callable[..., Any]) -> Callable[..., Any]:
        @wraps(f)
        def decorated_function(*args: Any, **kwargs: Any) -> Any:
            if not getattr(current_user, "is_authenticated", False):
                return jsonify({"error": "Autentificare necesară."}), 401
            is_active = getattr(current_user, "is_active", True)
            user_role = getattr(current_user, "role", None)
            if not is_active or (user_role != rol and user_role != "admin"):
                return (
                    jsonify({"error": f"Acces interzis. Rolul '{rol}' activ este necesar."}),
                    403,
                )
            return f(*args, **kwargs)

        return decorated_function

    return decorator


@evenimente_bp.route("/api/categorii", methods=["GET"])
@evenimente_bp.route("/api/evenimente/categorii", methods=["GET"])
def get_categorii() -> tuple[Any, int]:
    """Returnează lista oficială de categorii pentru formularul de creare și filtre."""
    return jsonify(CATEGORII_PRINCIPALE), 200


@evenimente_bp.route("/api/evenimente", methods=["GET"])
@evenimente_bp.route("/api/events", methods=["GET"])
def list_evenimente() -> tuple[Any, int]:
    """Returnează lista de evenimente filtrată opțional după categorie, perioadă, căutare și paginare."""
    import backend.api.index as api_index

    supabase_obj: Any = getattr(api_index, "supabase_client", getattr(api_index, "supabase", None))
    repo = EvenimentRepository(supabase_obj)
    service = EvenimentService(eveniment_repository=repo)

    categorie = request.args.get("category") or request.args.get("categorie")
    perioada = (
        request.args.get("period") or request.args.get("perioada") or request.args.get("date")
    )
    query = request.args.get("q") or request.args.get("titlu")
    raw_page = request.args.get("page")
    raw_per_page = request.args.get("per_page")

    page: int | None = None
    if raw_page is not None:
        try:
            page = int(raw_page)
        except ValueError:
            page = 1

    per_page = 12
    if raw_per_page is not None:
        try:
            per_page = int(raw_per_page)
        except ValueError:
            per_page = 12

    return (
        jsonify(
            service.list_evenimente(
                categorie=categorie,
                perioada=perioada,
                query=query,
                page=page,
                per_page=per_page,
            )
        ),
        200,
    )


@evenimente_bp.route("/api/evenimente/<event_id>", methods=["GET"])
@evenimente_bp.route("/api/events/<event_id>", methods=["GET"])
def get_eveniment_details(event_id: str) -> tuple[Any, int]:
    """Returnează detaliile unui eveniment după ID (accesibil vizitatorilor și participanților)."""
    import backend.api.index as api_index

    supabase_obj: Any = getattr(api_index, "supabase_client", getattr(api_index, "supabase", None))
    repo = EvenimentRepository(supabase_obj)

    user_id = (
        getattr(current_user, "id", None)
        if getattr(current_user, "is_authenticated", False)
        else None
    )
    fav_repo = FavoriteRepository(supabase_obj) if user_id is not None else None
    service = EvenimentService(
        eveniment_repository=repo,
        creator_id=user_id,
        favorite_repository=fav_repo,
    )
    result = service.get_eveniment_by_id(
        event_id, user_id=user_id, user_role=getattr(current_user, "role", None)
    )

    if "error" in result:
        return jsonify({"error": result["error"]}), int(result["code"])

    return jsonify(result["eveniment"]), int(result["code"])


@evenimente_bp.route("/api/evenimente", methods=["POST"])
@rol_necesar("organizator")
def create_eveniment() -> tuple[Any, int]:
    import backend.api.index as api_index

    supabase_obj: Any = getattr(api_index, "supabase_client", getattr(api_index, "supabase", None))
    repo = EvenimentRepository(supabase_obj)

    user_id = getattr(current_user, "id", None)
    organizatie_id = getattr(current_user, "organizatie_id", user_id)

    service = EvenimentService(
        eveniment_repository=repo,
        creator_id=user_id,
        organizatie_id=organizatie_id,
    )

    data: dict[str, Any] = request.get_json(silent=True) or {}
    result = service.create_eveniment(data)

    if "errors" in result:
        return jsonify({"errors": result["errors"]}), int(result["code"])

    return jsonify(result["eveniment"]), int(result["code"])


@evenimente_bp.route("/api/evenimente/<event_id>/inscriere", methods=["POST"])
def inscriere_eveniment(event_id: str) -> tuple[Any, int]:
    """Înscrie utilizatorul autentificat la eveniment; răspunde cu biletul emis."""
    if not getattr(current_user, "is_authenticated", False):
        return jsonify({"error": "Autentificare necesară."}), 401

    import backend.api.index as api_index

    supabase_obj: Any = getattr(api_index, "supabase_client", getattr(api_index, "supabase", None))
    service = EvenimentService(eveniment_repository=EvenimentRepository(supabase_obj))

    titular = f"{getattr(current_user, 'first_name', '')} {getattr(current_user, 'last_name', '')}".strip()
    user_email = getattr(current_user, "email", None)
    result = service.inscrie(
        event_id,
        user_id=int(current_user.id),
        user_email=user_email,
        user_name=titular,
    )
    if "error" in result:
        return jsonify({"error": result["error"]}), int(result["code"])

    bilet = result["bilet"]
    bilet["titular"] = titular
    bilet["email"] = user_email
    return jsonify(bilet), int(result["code"])


@evenimente_bp.route("/api/evenimente/<event_id>/anulare", methods=["POST"])
@rol_necesar("organizator")
def anuleaza_eveniment(event_id: str) -> tuple[Any, int]:
    import backend.api.index as api_index

    supabase_obj: Any = getattr(api_index, "supabase_client", getattr(api_index, "supabase", None))
    repo = EvenimentRepository(supabase_obj)
    notificari_service = NotificariService(NotificariRepository(supabase_obj))
    service = EvenimentService(eveniment_repository=repo, notificari_service=notificari_service)

    result = service.anuleaza_eveniment(
        event_id,
        user_id=getattr(current_user, "id", None),
        user_role=getattr(current_user, "role", None),
    )
    if "error" in result:
        return jsonify({"error": result["error"]}), int(result["code"])
    return jsonify(result["eveniment"]), int(result["code"])
