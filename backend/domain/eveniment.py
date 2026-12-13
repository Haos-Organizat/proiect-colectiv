from dataclasses import dataclass
from typing import Any


@dataclass
class Eveniment:
    id: int | None
    titlu: str
    descriere: str
    categorie: str
    data_ora: str
    loc: str
    numar_locuri: int
    organizatie_id: int | None
    creator_id: int | None
    status: str = "activ"
    poza: str | None = None
    pret: float | None = None
    data_sfarsit: str | None = None

    @property
    def locuri(self) -> int:
        return self.numar_locuri

    def to_dict(self) -> dict[str, Any]:
        pret_val = float(self.pret) if self.pret is not None else 0.0
        data: dict[str, Any] = {
            "id": self.id,
            "titlu": self.titlu,
            "descriere": self.descriere,
            "categorie": self.categorie,
            "data_ora": self.data_ora,
            "loc": self.loc,
            "locuri": self.numar_locuri,
            "numar_locuri": self.numar_locuri,
            "poza": self.poza,
            "pret": pret_val,
            "price": {"amount": round(pret_val * 100), "currency": "RON"},
            "organizatie_id": self.organizatie_id,
            "creator_id": self.creator_id,
            "status": self.status,
        }
        if self.data_sfarsit is not None:
            data["data_sfarsit"] = self.data_sfarsit
            data["endsAt"] = self.data_sfarsit
        return data
