from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta, tzinfo
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from backend.application.evenimente.confirmation_email import send_registration_confirmation_email
from backend.application.evenimente.notification_emails import (
    datetimes_differ,
    locations_differ,
    send_event_cancelled_emails,
    send_event_updated_emails,
)
from backend.application.evenimente.validator import EvenimentValidator
from backend.domain.bilet import genereaza_cod_bilet
from backend.domain.eveniment import Eveniment
from backend.infrastructure.email_service import send_email

PERIOD_ALIASES: dict[str, str] = {
    "azi": "today",
    "today": "today",
    "saptamana_asta": "week",
    "săptămâna_asta": "week",
    "saptamana asta": "week",
    "săptămâna asta": "week",
    "saptamana": "week",
    "săptămâna": "week",
    "this_week": "week",
    "week": "week",
    "luna_asta": "month",
    "luna asta": "month",
    "luna": "month",
    "this_month": "month",
    "month": "month",
    "oricand": "any",
    "oricând": "any",
    "any": "any",
    "all": "any",
}


def _get_reference_tz() -> tzinfo | None:
    try:
        return ZoneInfo("Europe/Bucharest")
    except ZoneInfoNotFoundError:
        return datetime.now().astimezone().tzinfo


def _parse_event_datetime(data_ora: str) -> datetime | None:
    if not isinstance(data_ora, str) or not data_ora.strip():
        return None
    normalized = data_ora.strip()
    if normalized.endswith(("Z", "z")):
        normalized = normalized[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(normalized)
    except (ValueError, TypeError):
        return None


def _event_local_date(data_ora: str, ref_tz: tzinfo | None) -> date | None:
    dt = _parse_event_datetime(data_ora)
    if dt is None:
        return None
    if dt.tzinfo is not None and ref_tz is not None:
        dt = dt.astimezone(ref_tz)
    return dt.date()


def _matches_period(data_ora: str, period: str, ref_date: date, ref_tz: tzinfo | None) -> bool:
    if period == "any":
        return True
    event_date = _event_local_date(data_ora, ref_tz)
    if event_date is None:
        return False
    if period == "today":
        return event_date == ref_date
    if period == "week":
        # Saptamana asta inseamna de luni (weekday 0) pana duminica (weekday 6).
        week_start = ref_date - timedelta(days=ref_date.weekday())
        week_end = week_start + timedelta(days=6)
        return week_start <= event_date <= week_end
    if period == "month":
        return event_date.year == ref_date.year and event_date.month == ref_date.month
    return False


def _sort_key_data_ora(item: dict[str, Any], ref_tz: tzinfo | None) -> tuple[int, float, str]:
    raw = str(item.get("data_ora", ""))
    dt = _parse_event_datetime(raw)
    if dt is None:
        return (1, 0.0, raw)
    if dt.tzinfo is None and ref_tz is not None:
        dt = dt.replace(tzinfo=ref_tz)
    elif dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return (0, dt.timestamp(), raw)


INCERCARI_COD = 5

# Statusul unui eveniment salvat ca ciornă: nu e public și nu primește înscrieri.
STATUS_CIORNA = "ciorna"
EROARE_ANULARE_CIORNA = "O ciornă nu poate fi anulată. O poți edita sau publica."


def este_ciorna(status: Any) -> bool:
    return str(status or "").strip().lower() in (STATUS_CIORNA, "draft")


def _poate_vedea_ciorna(ev: Eveniment, user_id: int | None, user_role: str | None) -> bool:
    """O ciornă o văd doar creatorul ei și adminul."""
    if user_role == "admin":
        return True
    return user_id is not None and ev.creator_id is not None and int(ev.creator_id) == int(user_id)


def _status_cerut(raw: Any) -> str | None:
    """Statusul cerut de formular ("ciorna", "activ" sau "anulat"); None dacă e altceva."""
    valoare = str(raw or "").strip().lower()
    if valoare in (STATUS_CIORNA, "draft"):
        return STATUS_CIORNA
    if valoare in ("activ", "published"):
        return "activ"
    if valoare in ("anulat", "cancelled"):
        return "anulat"
    return None


# Rezultatul funcției `inscrie_la_eveniment` -> (mesaj, cod HTTP).
INSCRIERE_ERORI: dict[str, tuple[str, int]] = {
    "negasit": ("Evenimentul nu a fost găsit.", 404),
    "este_organizator": ("Ești organizatorul acestui eveniment.", 403),
    "anulat": ("Evenimentul a fost anulat. Înscrierile nu mai sunt posibile.", 409),
    "ciorna": ("Evenimentul nu este încă publicat. Înscrierile nu sunt posibile.", 409),
    "trecut": ("Evenimentul a avut deja loc. Înscrierile s-au închis.", 409),
    "deja_inscris": ("Ești deja înscris", 409),
    "locuri_epuizate": ("Locuri epuizate.", 409),
}


class EvenimentService:
    def __init__(
        self,
        eveniment_repository: Any,
        creator_id: int | None = None,
        organizatie_id: int | None = None,
        favorite_repository: Any = None,
        email_sender: Callable[..., None] | None = None,
        image_deleter: Callable[[str], Any] | None = None,
        notificari_service: Any = None,
    ) -> None:
        self.eveniment_repository = eveniment_repository
        self.creator_id = creator_id
        self.organizatie_id = organizatie_id if organizatie_id is not None else creator_id
        self.favorite_repository = favorite_repository
        self.email_sender = email_sender
        self.image_deleter = image_deleter
        self.notificari_service = notificari_service

    def _get_participanti_activi(self, event_id: int) -> list[dict[str, str]]:
        fn = getattr(self.eveniment_repository, "get_participanti_activi", None)
        if not callable(fn):
            return []
        return list(fn(int(event_id)))

    def _get_participanti_activi_ids(self, event_id: int) -> list[int]:
        fn = getattr(self.eveniment_repository, "get_participanti_activi_ids", None)
        if not callable(fn):
            return []
        return list(fn(int(event_id)))

    def get_eveniment_by_id(
        self, event_id: Any, user_id: int | None = None, user_role: str | None = None
    ) -> dict[str, Any]:
        if isinstance(event_id, bool):
            return {"error": "Evenimentul nu a fost găsit.", "code": 404}
        try:
            parsed_id = int(event_id)
        except (ValueError, TypeError):
            return {"error": "Evenimentul nu a fost găsit.", "code": 404}

        if parsed_id <= 0:
            return {"error": "Evenimentul nu a fost găsit.", "code": 404}

        get_by_id_fn = getattr(self.eveniment_repository, "get_by_id", None)
        ev: Eveniment | None = get_by_id_fn(parsed_id) if callable(get_by_id_fn) else None
        if ev is None:
            return {"error": "Evenimentul nu a fost găsit.", "code": 404}

        # O ciornă o văd doar creatorul ei și adminul; pentru ceilalți nu există.
        if este_ciorna(ev.status) and not _poate_vedea_ciorna(ev, user_id, user_role):
            return {"error": "Evenimentul nu a fost găsit.", "code": 404}

        get_inscrieri_fn = getattr(self.eveniment_repository, "get_inscrieri_by_eveniment", None)
        inscrieri: list[dict[str, Any]] = (
            get_inscrieri_fn(parsed_id) if callable(get_inscrieri_fn) else []
        )

        # Locurile rămase se calculează doar din înscrierile cu status activa.
        inscrieri_active = [
            i
            for i in inscrieri
            if isinstance(i, dict) and str(i.get("status", "")).strip().lower() == "activa"
        ]
        locuri_ramase = max(0, ev.numar_locuri - len(inscrieri_active))

        get_org_fn = getattr(self.eveniment_repository, "get_organizatie_nume", None)
        organizatie = (
            get_org_fn(ev.organizatie_id or ev.creator_id) if callable(get_org_fn) else None
        ) or "Organizație studențească"

        este_inscris = False
        bilet_id: Any = None
        if user_id is not None:
            for i in inscrieri_active:
                uid = i.get("user_id") if i.get("user_id") is not None else i.get("utilizator_id")
                if uid is not None and int(uid) == int(user_id):
                    este_inscris = True
                    bilet_id = i.get("id")
                    break

        este_favorit = False
        if user_id is not None and self.favorite_repository is not None:
            is_fav_fn = getattr(self.favorite_repository, "is_favorite", None)
            if callable(is_fav_fn):
                este_favorit = bool(is_fav_fn(int(user_id), parsed_id))

        details = ev.to_dict()
        details["locuri_ramase"] = locuri_ramase
        details["organizatie"] = organizatie
        details["este_inscris"] = este_inscris
        details["bilet_id"] = bilet_id
        details["este_trecut"] = self._este_trecut(ev.data_ora, ev.data_sfarsit)
        details["este_favorit"] = este_favorit
        return {"eveniment": details, "code": 200}

    def list_evenimente(
        self,
        categorie: str | None = None,
        perioada: str | None = None,
        query: str | None = None,
        page: int | None = None,
        per_page: int = 12,
        now: datetime | None = None,
    ) -> list[dict[str, Any]] | dict[str, Any]:
        list_fn = getattr(self.eveniment_repository, "list_all", None)
        evenimente: list[Eveniment] = list_fn() if callable(list_fn) else []
        cat_filter = (categorie or "").strip().lower()
        period_raw = (perioada or "").strip().lower()
        q_filter = (query or "").strip().lower()

        if not period_raw:
            canonical_period: str | None = "any"
        else:
            canonical_period = PERIOD_ALIASES.get(period_raw)

        if now is not None:
            ref_tz = now.tzinfo
            ref_date = now.date()
        else:
            ref_tz = _get_reference_tz()
            ref_date = datetime.now(ref_tz).date()

        aliases: dict[str, set[str]] = {
            "sport": {"sport"},
            "tech": {"tech", "it", "tehnologie"},
            "it": {"tech", "it", "tehnologie"},
            "culture": {"culture", "cultura", "cultură", "cultural", "arta", "artă"},
            "cultura": {"culture", "cultura", "cultură", "cultural", "arta", "artă"},
            "cultură": {"culture", "cultura", "cultură", "cultural", "arta", "artă"},
            "party": {"party", "petrecere", "petreceri"},
            "petrecere": {"party", "petrecere", "petreceri"},
            "petreceri": {"party", "petrecere", "petreceri"},
            "volunteering": {"volunteering", "voluntariat"},
            "voluntariat": {"volunteering", "voluntariat"},
            "education": {
                "education",
                "educatie",
                "educație",
                "academic",
                "academice",
                "workshop",
                "conferinta",
                "conferință",
            },
            "educatie": {
                "education",
                "educatie",
                "educație",
                "academic",
                "academice",
                "workshop",
                "conferinta",
                "conferință",
            },
            "educație": {
                "education",
                "educatie",
                "educație",
                "academic",
                "academice",
                "workshop",
                "conferinta",
                "conferință",
            },
            "other": {"other", "altele", "social", "sociale"},
            "altele": {"other", "altele", "social", "sociale"},
        }
        allowed_cats = (
            set() if cat_filter in {"", "all", "toate"} else aliases.get(cat_filter, {cat_filter})
        )

        result: list[dict[str, Any]] = []
        for ev in evenimente:
            if ev.status == "anulat" or este_ciorna(ev.status):
                continue
            if self._este_trecut(ev.data_ora, ev.data_sfarsit, now=now):
                continue
            if allowed_cats and ev.categorie.strip().lower() not in allowed_cats:
                continue
            if canonical_period is None or (
                canonical_period != "any"
                and not _matches_period(ev.data_ora, canonical_period, ref_date, ref_tz)
            ):
                continue
            if q_filter and q_filter not in f"{ev.titlu} {ev.loc}".lower():
                continue
            get_inscrieri_fn = getattr(
                self.eveniment_repository, "get_inscrieri_by_eveniment", None
            )
            inscrieri = (
                get_inscrieri_fn(ev.id) if callable(get_inscrieri_fn) and ev.id is not None else []
            )
            active_count = sum(
                1
                for i in inscrieri
                if isinstance(i, dict) and str(i.get("status", "")).strip().lower() == "activa"
            )
            item = ev.to_dict()
            item["locuri_ramase"] = max(0, ev.numar_locuri - active_count)
            result.append(item)

        result.sort(key=lambda item: _sort_key_data_ora(item, ref_tz))

        if page is None:
            return result

        safe_per_page = max(1, min(per_page, 12))
        total = len(result)
        total_pages = max(1, (total + safe_per_page - 1) // safe_per_page)
        safe_page = max(1, min(page, total_pages))
        start = (safe_page - 1) * safe_per_page
        end = start + safe_per_page

        return {
            "items": result[start:end],
            "page": safe_page,
            "per_page": safe_per_page,
            "total": total,
            "total_pages": total_pages,
        }

    @staticmethod
    def _parse_pret(data: dict[str, Any]) -> Any:
        if "pret" in data and data.get("pret") is not None:
            return data.get("pret")
        if "price" in data and data.get("price") is not None:
            raw_price = data.get("price")
            if isinstance(raw_price, dict):
                amount = raw_price.get("amount")
                if isinstance(amount, int | float) and not isinstance(amount, bool):
                    return round(float(amount) / 100, 2)
                return amount
            return raw_price
        return None

    def create_eveniment(self, data: dict[str, Any]) -> dict[str, Any]:
        parsed_pret = self._parse_pret(data)
        to_validate = {**data, "pret": parsed_pret} if parsed_pret is not None else data
        errors = EvenimentValidator.validate(to_validate)
        if errors:
            if "data_sfarsit" in errors:
                errors["endsAt"] = errors["data_sfarsit"]
            return {"errors": errors, "code": 400}

        raw_locuri = (
            data.get("numar_locuri") if data.get("numar_locuri") is not None else data.get("locuri")
        )
        raw_end = data.get("data_sfarsit") or data.get("endsAt")

        # organizatie_id și creator_id se iau exclusiv din utilizatorul autentificat;
        # dacă apar în cerere, sunt ignorate. Statusul inițial este "activ", sau
        # "ciorna" dacă organizatorul a ales „Salvează ciorna”.
        ev = Eveniment(
            id=None,
            titlu=str(data.get("titlu", "")).strip(),
            descriere=str(data.get("descriere", "")).strip(),
            categorie=str(data.get("categorie", "")).strip(),
            data_ora=str(data.get("data_ora", "")).strip(),
            data_sfarsit=str(raw_end).strip() if raw_end else None,
            loc=str(data.get("loc", "")).strip(),
            numar_locuri=int(raw_locuri),  # type: ignore[arg-type]
            organizatie_id=self.organizatie_id,
            creator_id=self.creator_id,
            status=STATUS_CIORNA if _status_cerut(data.get("status")) == STATUS_CIORNA else "activ",
            poza=data.get("poza"),
            pret=round(float(parsed_pret), 2) if parsed_pret is not None else None,
        )

        saved_ev = self.eveniment_repository.save(ev)
        return {"eveniment": saved_ev.to_dict(), "code": 201}

    @staticmethod
    def _este_trecut(
        data_ora: str,
        data_sfarsit: str | None = None,
        now: datetime | None = None,
    ) -> bool:
        target_raw = (
            data_sfarsit.strip()
            if isinstance(data_sfarsit, str) and data_sfarsit.strip()
            else data_ora
        )
        dt = _parse_event_datetime(target_raw)
        if dt is None:
            return False

        if now is not None:
            if dt.tzinfo is not None and now.tzinfo is None:
                ref_now = now.replace(tzinfo=_get_reference_tz() or UTC)
            elif dt.tzinfo is None and now.tzinfo is not None:
                ref_now = now.replace(tzinfo=None)
            else:
                ref_now = now
        else:
            ref_now = datetime.now(UTC) if dt.tzinfo is not None else datetime.now()

        return dt <= ref_now

    def inscrie(
        self,
        event_id: Any,
        user_id: int,
        genereaza_cod: Callable[[], str] = genereaza_cod_bilet,
        user_email: str | None = None,
        user_name: str = "",
    ) -> dict[str, Any]:
        """Înscrie utilizatorul la eveniment, emite biletul și trimite confirmarea pe email."""
        if isinstance(event_id, bool):
            return {"error": "Evenimentul nu a fost găsit.", "code": 404}
        try:
            parsed_id = int(event_id)
        except (ValueError, TypeError):
            return {"error": "Evenimentul nu a fost găsit.", "code": 404}

        ev = self.eveniment_repository.get_by_id(parsed_id) if parsed_id > 0 else None
        if ev is None:
            return {"error": "Evenimentul nu a fost găsit.", "code": 404}
        owner_id = ev.creator_id if ev.creator_id is not None else ev.organizatie_id
        if owner_id is not None and int(owner_id) == int(user_id):
            mesaj, cod_http = INSCRIERE_ERORI["este_organizator"]
            return {"error": mesaj, "code": cod_http}
        if este_ciorna(ev.status):
            return {"error": INSCRIERE_ERORI["ciorna"][0], "code": 409}
        if ev.status == "anulat":
            return {"error": INSCRIERE_ERORI["anulat"][0], "code": 409}
        if self._este_trecut(ev.data_ora):
            return {"error": INSCRIERE_ERORI["trecut"][0], "code": 409}

        rezultat: dict[str, Any] = {"rezultat": "cod_duplicat"}
        # Un cod duplicat e practic imposibil (60 de biți), dar baza de date are ultimul
        # cuvânt: dacă se întâmplă, încercăm din nou cu alt cod.
        for _ in range(INCERCARI_COD):
            rezultat = self.eveniment_repository.inscrie(parsed_id, user_id, genereaza_cod())
            if rezultat.get("rezultat") != "cod_duplicat":
                break

        if rezultat.get("rezultat") == "inscris":
            bilet = rezultat["bilet"]
            ticket_code = str(bilet.get("code", ""))
            email_trimis = False
            if user_email:
                email_trimis = send_registration_confirmation_email(
                    to_email=user_email,
                    event_title=ev.titlu,
                    event_date=ev.data_ora,
                    event_location=ev.loc,
                    ticket_code=ticket_code,
                    holder_name=user_name,
                    email_sender=self.email_sender or send_email,
                )
            return {
                "bilet": {
                    "id": bilet.get("id"),
                    "cod": ticket_code,
                    "status": bilet.get("status"),
                    "data_inscriere": str(bilet.get("purchased_at", "")),
                    "email_trimis": email_trimis,
                    "eveniment": {
                        "id": ev.id,
                        "titlu": ev.titlu,
                        "data_ora": ev.data_ora,
                        "loc": ev.loc,
                        "poza": ev.poza,
                    },
                },
                "code": 201,
            }

        mesaj, cod_http = INSCRIERE_ERORI.get(
            str(rezultat.get("rezultat")), ("Înscrierea nu a putut fi făcută.", 500)
        )
        return {"error": mesaj, "code": cod_http}

    def anuleaza_eveniment(
        self, event_id: Any, user_id: int | None, user_role: str | None
    ) -> dict[str, Any]:
        if isinstance(event_id, bool):
            return {"error": "Evenimentul nu a fost găsit.", "code": 404}
        try:
            parsed_id = int(event_id)
        except (ValueError, TypeError):
            return {"error": "Evenimentul nu a fost găsit.", "code": 404}

        ev = self.eveniment_repository.get_by_id(parsed_id) if parsed_id > 0 else None
        if ev is None:
            return {"error": "Evenimentul nu a fost găsit.", "code": 404}

        este_admin = user_role == "admin"
        este_creator = (
            user_id is not None and ev.creator_id is not None and int(ev.creator_id) == int(user_id)
        )
        if not (este_admin or este_creator):
            return {
                "error": "Doar creatorul evenimentului sau un administrator îl poate anula.",
                "code": 403,
            }

        if ev.status == "anulat":
            return {"error": "Evenimentul este deja anulat.", "code": 409}
        if este_ciorna(ev.status):
            return {"error": EROARE_ANULARE_CIORNA, "code": 409}
        if self._este_trecut(ev.data_ora):
            return {
                "error": "Un eveniment care a avut deja loc nu mai poate fi anulat.",
                "code": 409,
            }

        actualizat = self.eveniment_repository.update_status(parsed_id, "anulat")
        if actualizat is None:
            return {"error": "Evenimentul nu a putut fi anulat.", "code": 500}

        participanti = self._get_participanti_activi(parsed_id)
        send_event_cancelled_emails(
            participants=participanti,
            event_title=actualizat.titlu,
            event_date=actualizat.data_ora,
            event_location=actualizat.loc,
            email_sender=self.email_sender or send_email,
        )
        if self.notificari_service is not None:
            self.notificari_service.notifica_eveniment_anulat(
                user_ids=self._get_participanti_activi_ids(parsed_id),
                event_id=parsed_id,
                event_title=actualizat.titlu,
            )
        return {"eveniment": actualizat.to_dict(), "code": 200}

    def update_eveniment(
        self,
        event_id: int,
        data: dict[str, Any],
        user_id: int,
        user_role: str,
        active_tickets: int = 0,
    ) -> dict[str, Any]:
        ev = self.eveniment_repository.get_by_id(event_id)
        if ev is None:
            return {"error": "Evenimentul nu a fost găsit.", "code": 404}

        # Doar creatorul evenimentului și adminul pot edita
        if user_role != "admin" and ev.creator_id != user_id:
            return {"error": "Acces interzis. Doar creatorul sau adminul poate edita.", "code": 403}

        # Evenimentele anulate nu se mai pot edita
        if ev.status in ("anulat", "cancelled"):
            return {"error": "Evenimentele anulate nu se mai pot edita.", "code": 400}

        is_cancel_only = list(data.keys()) == ["status"] and data.get("status") in (
            "anulat",
            "cancelled",
        )

        # O ciornă nu a fost publicată niciodată, deci nu are ce anula; altfel ar apărea
        # public ca „eveniment anulat”.
        if is_cancel_only and este_ciorna(ev.status):
            return {"error": EROARE_ANULARE_CIORNA, "code": 409}

        # Evenimentele trecute nu se mai pot edita
        if not is_cancel_only and ev.data_ora and self._este_trecut(str(ev.data_ora)):
            return {"error": "Evenimentele trecute nu se mai pot edita.", "code": 400}

        old_data_ora = str(ev.data_ora or "")
        old_loc = str(ev.loc or "")
        old_status = str(ev.status or "")
        old_poza = str(ev.poza or "").strip() or None

        if is_cancel_only:
            ev.status = "anulat"
            self.eveniment_repository.update(ev)
            participanti = self._get_participanti_activi(event_id)
            send_event_cancelled_emails(
                participants=participanti,
                event_title=ev.titlu,
                event_date=old_data_ora,
                event_location=old_loc,
                email_sender=self.email_sender or send_email,
            )
            if self.notificari_service is not None:
                self.notificari_service.notifica_eveniment_anulat(
                    user_ids=self._get_participanti_activi_ids(event_id),
                    event_id=event_id,
                    event_title=ev.titlu,
                )
            return {"eveniment": ev.to_dict(), "code": 200}

        # Un eveniment publicat se poate trece înapoi în ciornă doar dacă nu are înscriși.
        status_nou = _status_cerut(data.get("status")) if "status" in data else None
        if status_nou == STATUS_CIORNA and not este_ciorna(ev.status) and active_tickets > 0:
            return {
                "error": "Evenimentul are deja înscriși și nu mai poate fi trecut în ciornă.",
                "code": 409,
            }

        venue = data.get("venue")
        city = data.get("city")
        loc_val = data.get("loc")
        if not loc_val and venue and city:
            loc_val = f"{venue}, {city}"
        elif not loc_val and venue:
            loc_val = venue

        raw_locuri = (
            data.get("numar_locuri")
            if data.get("numar_locuri") is not None
            else (
                data.get("locuri")
                if data.get("locuri") is not None
                else data.get("capacity", ev.numar_locuri)
            )
        )

        cat_aliases = {
            "sport": "sport",
            "tech": "IT",
            "culture": "cultură",
            "party": "petreceri",
            "volunteering": "voluntariat",
            "education": "educație",
            "other": "altele",
        }
        raw_cat = data.get("categorie") or data.get("category") or ev.categorie
        mapped_cat = cat_aliases.get(str(raw_cat).strip().lower(), str(raw_cat))

        has_end_field = "data_sfarsit" in data or "endsAt" in data
        raw_end = (
            (data.get("data_sfarsit") or data.get("endsAt")) if has_end_field else ev.data_sfarsit
        )

        normalized: dict[str, Any] = {
            "titlu": data.get("titlu") or data.get("title") or ev.titlu,
            "descriere": data.get("descriere") or data.get("description") or ev.descriere,
            "categorie": mapped_cat,
            "data_ora": data.get("data_ora") or data.get("startsAt") or ev.data_ora,
            "loc": loc_val or ev.loc,
            "numar_locuri": raw_locuri,
        }
        if raw_end is not None and str(raw_end).strip():
            normalized["data_sfarsit"] = str(raw_end).strip()

        if "poza" in data or "imageUrl" in data:
            normalized["poza"] = data.get("poza") or data.get("imageUrl")
        elif ev.poza:
            normalized["poza"] = ev.poza

        parsed_pret = self._parse_pret(data)
        if parsed_pret is not None:
            normalized["pret"] = parsed_pret

        # Aceleași validări ca la creare
        errors = EvenimentValidator.validate(normalized)

        # Numărul de locuri nu poate fi mai mic decât numărul de înscriși activi
        if isinstance(raw_locuri, int) and raw_locuri < active_tickets:
            msg = "Numărul de locuri nu poate fi mai mic decât numărul de înscriși activi."
            errors["numar_locuri"] = msg
            errors["locuri"] = msg
            errors["capacity"] = msg

        if errors:
            if "data_ora" in errors:
                errors["date"] = errors["data_ora"]
            if "data_sfarsit" in errors:
                errors["endsAt"] = errors["data_sfarsit"]
            if "loc" in errors:
                errors["venue"] = errors["loc"]
            if "numar_locuri" in errors:
                errors["capacity"] = errors["numar_locuri"]
            if "pret" in errors:
                errors["price"] = errors["pret"]
            return {"errors": errors, "code": 400}

        ev.titlu = str(normalized["titlu"]).strip()
        ev.descriere = str(normalized["descriere"]).strip()
        ev.categorie = str(normalized["categorie"]).strip()
        ev.data_ora = str(normalized["data_ora"]).strip()
        if has_end_field:
            ev.data_sfarsit = str(raw_end).strip() if raw_end else None
        ev.loc = str(normalized["loc"]).strip()
        ev.numar_locuri = int(raw_locuri)
        if "poza" in normalized:
            ev.poza = normalized["poza"]
        if parsed_pret is not None:
            ev.pret = round(float(parsed_pret), 2)
        if status_nou is not None:
            ev.status = status_nou

        updated_ev = self.eveniment_repository.update(ev)

        new_poza = str(updated_ev.poza or "").strip() or None
        if old_poza and old_poza != new_poza and self.image_deleter is not None:
            self.image_deleter(old_poza)

        if updated_ev.status == "anulat" and old_status != "anulat":
            participanti = self._get_participanti_activi(event_id)
            send_event_cancelled_emails(
                participants=participanti,
                event_title=updated_ev.titlu,
                event_date=updated_ev.data_ora,
                event_location=updated_ev.loc,
                email_sender=self.email_sender or send_email,
            )
            if self.notificari_service is not None:
                self.notificari_service.notifica_eveniment_anulat(
                    user_ids=self._get_participanti_activi_ids(event_id),
                    event_id=event_id,
                    event_title=updated_ev.titlu,
                )
        else:
            date_changed = datetimes_differ(old_data_ora, updated_ev.data_ora)
            location_changed = locations_differ(old_loc, updated_ev.loc)
            if date_changed or location_changed:
                participanti = self._get_participanti_activi(event_id)
                send_event_updated_emails(
                    participants=participanti,
                    event_title=updated_ev.titlu,
                    old_date=old_data_ora,
                    new_date=updated_ev.data_ora,
                    old_location=old_loc,
                    new_location=updated_ev.loc,
                    date_changed=date_changed,
                    location_changed=location_changed,
                    email_sender=self.email_sender or send_email,
                )
                if (
                    self.notificari_service is not None
                    and not este_ciorna(old_status)
                    and not este_ciorna(updated_ev.status)
                ):
                    self.notificari_service.notifica_eveniment_modificat(
                        user_ids=self._get_participanti_activi_ids(event_id),
                        event_id=event_id,
                        event_title=updated_ev.titlu,
                        old_date=old_data_ora,
                        new_date=updated_ev.data_ora,
                        old_location=old_loc,
                        new_location=updated_ev.loc,
                        date_changed=date_changed,
                        location_changed=location_changed,
                    )

        return {"eveniment": updated_ev.to_dict(), "code": 200}
