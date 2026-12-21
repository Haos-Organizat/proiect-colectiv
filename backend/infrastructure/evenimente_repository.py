from datetime import UTC, datetime
from typing import Any

from backend.domain.eveniment import Eveniment


class EvenimentRepository:
    """Persists events in the `events` table (see supabase/migrations).

    The domain and the API use Romanian names; the table keeps the English column names
    of the initial schema, so the mapping lives here.
    """

    TABLE = "events"

    ACTIVE_TICKET_STATUSES = ("activa", "folosita", "utilizata")

    def __init__(self, supabase_client: Any = None) -> None:
        self.supabase = supabase_client
        self._local_storage: list[Eveniment] = []
        self._local_inscrieri: list[dict[str, Any]] = []
        self._local_users: dict[int, dict[str, str]] = {}

    @staticmethod
    def to_row(eveniment: Eveniment) -> dict[str, Any]:
        row: dict[str, Any] = {
            "title": eveniment.titlu,
            "description": eveniment.descriere,
            "category": eveniment.categorie,
            "start_time": eveniment.data_ora,
            "location": eveniment.loc,
            "capacity": eveniment.numar_locuri,
            # No organizations table yet: the organizer is the user who created the event.
            "organizer_id": eveniment.creator_id,
            "status": eveniment.status,
        }
        if eveniment.data_sfarsit is not None:
            row["end_time"] = eveniment.data_sfarsit
        if eveniment.poza is not None:
            row["image_url"] = eveniment.poza
        if eveniment.pret is not None:
            row["price"] = eveniment.pret
        return row

    def get_by_id(self, event_id: int) -> Eveniment | None:
        if self.supabase is not None:
            response = self.supabase.table(self.TABLE).select("*").eq("id", int(event_id)).execute()
            rows = getattr(response, "data", None) or []
            if rows:
                return self.from_row(rows[0])
            return None

        for ev in self._local_storage:
            if ev.id == int(event_id):
                return ev
        return None

    def update_status(self, event_id: int, status: str) -> Eveniment | None:
        if self.supabase is not None:
            response = (
                self.supabase.table(self.TABLE)
                .update({"status": status})
                .eq("id", int(event_id))
                .execute()
            )
            rows = getattr(response, "data", None) or []
            return self.from_row(rows[0]) if rows else None

        for ev in self._local_storage:
            if ev.id == int(event_id):
                ev.status = status
                return ev
        return None

    def list_all(self) -> list[Eveniment]:
        if self.supabase is not None:
            response = self.supabase.table(self.TABLE).select("*").execute()
            rows = getattr(response, "data", None) or []
            return [self.from_row(r) for r in rows]
        return list(self._local_storage)

    @staticmethod
    def from_row(row: dict[str, Any]) -> Eveniment:
        raw_end = row.get("end_time")
        return Eveniment(
            id=row.get("id"),
            titlu=row.get("title", ""),
            descriere=row.get("description", ""),
            categorie=row.get("category", ""),
            data_ora=str(row.get("start_time", "")),
            data_sfarsit=str(raw_end) if raw_end is not None else None,
            loc=row.get("location", ""),
            numar_locuri=row.get("capacity") or 0,
            organizatie_id=row.get("organizer_id"),
            creator_id=row.get("organizer_id"),
            status=row.get("status", "activ"),
            poza=row.get("image_url"),
            pret=float(row["price"]) if row.get("price") is not None else None,
        )

    def add_inscriere(self, inscriere: dict[str, Any]) -> None:
        self._local_inscrieri.append(inscriere)

    def add_local_user(self, user_id: int, email: str, name: str = "") -> None:
        """In-memory user directory for tests without Supabase."""
        self._local_users[int(user_id)] = {"email": email.strip(), "name": name.strip()}

    def inscrie(self, event_id: int, user_id: int, cod: str) -> dict[str, Any]:
        """Creează biletul unui participant, atomic.

        Întoarce {"rezultat": ...} cu unul dintre: inscris (și "bilet"), negasit, anulat,
        trecut, deja_inscris, locuri_epuizate, cod_duplicat. Cu Supabase, verificările și
        inserarea rulează în funcția SQL `inscrie_la_eveniment`, cu rândul evenimentului
        blocat, ca două cereri simultane să nu depășească numărul de locuri.
        """
        if self.supabase is not None:
            response = self.supabase.rpc(
                "inscrie_la_eveniment",
                {"p_user_id": int(user_id), "p_event_id": int(event_id), "p_cod": cod},
            ).execute()
            data = getattr(response, "data", None)
            return data if isinstance(data, dict) else {"rezultat": "eroare"}

        # Varianta în memorie (teste, dezvoltare fără bază de date); verificările de
        # eveniment negăsit, anulat sau trecut le face serviciul înainte de apel.
        ev = self.get_by_id(event_id)
        if ev is None:
            return {"rezultat": "negasit"}
        owner_id = ev.creator_id if ev.creator_id is not None else ev.organizatie_id
        if owner_id is not None and int(owner_id) == int(user_id):
            return {"rezultat": "este_organizator"}
        bilete = self.get_inscrieri_by_eveniment(event_id)
        existent = next(
            (b for b in bilete if int(b.get("user_id", -1)) == int(user_id)),
            None,
        )
        if existent is not None and str(existent.get("status", "")).strip().lower() != "anulata":
            return {"rezultat": "deja_inscris"}
        active = sum(
            1
            for b in bilete
            if str(b.get("status", "")).strip().lower() in self.ACTIVE_TICKET_STATUSES
        )
        if active >= ev.numar_locuri:
            return {"rezultat": "locuri_epuizate"}
        if existent is not None:
            existent["status"] = "activa"
            existent["cancelled_at"] = None
            existent["purchased_at"] = datetime.now(UTC).isoformat()
            return {"rezultat": "inscris", "reactivat": True, "bilet": existent}
        if any(b.get("code") == cod for b in self._local_inscrieri):
            return {"rezultat": "cod_duplicat"}

        bilet = {
            "id": len(self._local_inscrieri) + 1,
            "user_id": int(user_id),
            "event_id": int(event_id),
            "code": cod,
            "status": "activa",
            "purchased_at": datetime.now(UTC).isoformat(),
        }
        self._local_inscrieri.append(bilet)
        return {"rezultat": "inscris", "bilet": bilet}

    def get_inscrieri_by_eveniment(self, event_id: int) -> list[dict[str, Any]]:
        if self.supabase is not None:
            response = (
                self.supabase.table("tickets").select("*").eq("event_id", int(event_id)).execute()
            )
            return list(getattr(response, "data", None) or [])

        return [
            i
            for i in self._local_inscrieri
            if i.get("event_id") == int(event_id) or i.get("eveniment_id") == int(event_id)
        ]

    def get_participanti_activi(self, event_id: int) -> list[dict[str, str]]:
        """Return deduplicated active ticket holders ({email, name}) excluding cancelled tickets."""
        rows: list[dict[str, Any]]
        if self.supabase is not None:
            response = (
                self.supabase.table("tickets")
                .select("user_id, status, users(first_name, last_name, email)")
                .eq("event_id", int(event_id))
                .in_("status", list(self.ACTIVE_TICKET_STATUSES))
                .execute()
            )
            rows = list(getattr(response, "data", None) or [])
        else:
            rows = self.get_inscrieri_by_eveniment(event_id)

        participanti: list[dict[str, str]] = []
        seen_emails: set[str] = set()
        for row in rows:
            if not isinstance(row, dict):
                continue
            status = str(row.get("status", "")).strip().lower()
            if status not in self.ACTIVE_TICKET_STATUSES:
                continue

            user_info = row.get("users") if isinstance(row.get("users"), dict) else None
            email = ""
            name = ""
            if user_info is not None:
                email = str(user_info.get("email") or "").strip()
                name = (
                    f"{user_info.get('first_name', '')} {user_info.get('last_name', '')}"
                ).strip()
            else:
                email = str(row.get("email") or "").strip()
                name = str(row.get("name") or "").strip()
                if not name and (row.get("first_name") or row.get("last_name")):
                    name = f"{row.get('first_name', '')} {row.get('last_name', '')}".strip()
                if not email:
                    uid = (
                        row.get("user_id")
                        if row.get("user_id") is not None
                        else row.get("utilizator_id")
                    )
                    if uid is not None and int(uid) in self._local_users:
                        local_user = self._local_users[int(uid)]
                        email = local_user.get("email", "")
                        name = name or local_user.get("name", "")

            if not email:
                continue
            key = email.lower()
            if key in seen_emails:
                continue
            seen_emails.add(key)
            participanti.append({"email": email, "name": name})

        return participanti

    def get_participanti_activi_ids(self, event_id: int) -> list[int]:
        """Return deduplicated user IDs for active ticket holders, excluding cancelled tickets."""
        rows: list[dict[str, Any]]
        if self.supabase is not None:
            response = (
                self.supabase.table("tickets")
                .select("user_id, status")
                .eq("event_id", int(event_id))
                .in_("status", list(self.ACTIVE_TICKET_STATUSES))
                .execute()
            )
            rows = list(getattr(response, "data", None) or [])
        else:
            rows = self.get_inscrieri_by_eveniment(event_id)

        user_ids: list[int] = []
        seen: set[int] = set()
        for row in rows:
            if not isinstance(row, dict):
                continue
            status = str(row.get("status", "")).strip().lower()
            if status not in self.ACTIVE_TICKET_STATUSES:
                continue
            raw_uid = (
                row.get("user_id") if row.get("user_id") is not None else row.get("utilizator_id")
            )
            if raw_uid is None:
                continue
            uid = int(raw_uid)
            if uid not in seen:
                seen.add(uid)
                user_ids.append(uid)
        return user_ids

    def get_organizatie_nume(self, organizer_id: int | None) -> str | None:
        if organizer_id is None:
            return None
        if self.supabase is not None:
            response = (
                self.supabase.table("users")
                .select("first_name, last_name")
                .eq("id", int(organizer_id))
                .execute()
            )
            rows = getattr(response, "data", None) or []
            if rows:
                u = rows[0]
                full_name = f"{u.get('first_name', '')} {u.get('last_name', '')}".strip()
                if full_name:
                    return full_name
        return None

    def save(self, eveniment: Eveniment) -> Eveniment:
        if self.supabase is not None:
            response = self.supabase.table(self.TABLE).insert(self.to_row(eveniment)).execute()
            if getattr(response, "data", None):
                eveniment.id = response.data[0].get("id")
                return eveniment

        if eveniment.id is None:
            eveniment.id = len(self._local_storage) + 1
        self._local_storage.append(eveniment)
        return eveniment

    def update(self, eveniment: Eveniment) -> Eveniment:
        if self.supabase is not None and eveniment.id is not None:
            self.supabase.table(self.TABLE).update(self.to_row(eveniment)).eq(
                "id", eveniment.id
            ).execute()
            return eveniment
        for i, ev in enumerate(self._local_storage):
            if ev.id == eveniment.id:
                self._local_storage[i] = eveniment
                break
        return eveniment
