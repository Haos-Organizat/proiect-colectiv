from typing import Any

from backend.domain.eveniment import Eveniment


class EvenimentRepository:
    """Persists events in the `events` table (see supabase/migrations).

    The domain and the API use Romanian names; the table keeps the English column names
    of the initial schema, so the mapping lives here.
    """

    TABLE = "events"

    def __init__(self, supabase_client: Any = None) -> None:
        self.supabase = supabase_client
        self._local_storage: list[Eveniment] = []
        self._local_inscrieri: list[dict[str, Any]] = []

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
        if eveniment.poza is not None:
            row["image_url"] = eveniment.poza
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
        return Eveniment(
            id=row.get("id"),
            titlu=row.get("title", ""),
            descriere=row.get("description", ""),
            categorie=row.get("category", ""),
            data_ora=str(row.get("start_time", "")),
            loc=row.get("location", ""),
            numar_locuri=row.get("capacity") or 0,
            organizatie_id=row.get("organizer_id"),
            creator_id=row.get("organizer_id"),
            status=row.get("status", "activ"),
            poza=row.get("image_url"),
        )

    def add_inscriere(self, inscriere: dict[str, Any]) -> None:
        self._local_inscrieri.append(inscriere)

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

    def get_by_organizer_id(self, organizer_id: int) -> list[Eveniment]:
        if self.supabase is not None:
            response = (
                self.supabase.table(self.TABLE)
                .select("*")
                .eq("organizer_id", int(organizer_id))
                .order("start_time", desc=False)
                .execute()
            )
            rows = getattr(response, "data", None) or []
            return [self.from_row(r) for r in rows]
        return [ev for ev in self._local_storage if ev.creator_id == organizer_id]

    def delete(self, event_id: int) -> bool:
        if self.supabase is not None:
            self.supabase.table("tickets").delete().eq("event_id", int(event_id)).execute()
            response = self.supabase.table(self.TABLE).delete().eq("id", int(event_id)).execute()
            return bool(getattr(response, "data", None))

        before = len(self._local_storage)
        self._local_storage = [ev for ev in self._local_storage if ev.id != int(event_id)]
        return len(self._local_storage) < before
