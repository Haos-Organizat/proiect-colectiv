from datetime import UTC, datetime
from typing import Any

import backend.api.index as api_index
from backend.application.statistici.service import calculeaza_statistici

NOW = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)
PAST = "2026-11-20T18:00:00+00:00"
FUTURE = "2026-12-20T18:00:00+00:00"


def _event(event_id: int, start: str, capacity: int = 60, status: str = "activ") -> dict[str, Any]:
    return {
        "id": event_id,
        "title": f"Eveniment {event_id}",
        "start_time": start,
        "capacity": capacity,
        "status": status,
    }


def _tickets(event_id: int, **by_status: int) -> list[dict[str, Any]]:
    return [
        {"event_id": event_id, "status": status}
        for status, n in by_status.items()
        for _ in range(n)
    ]


def test_eveniment_trecut_are_rata_de_prezenta() -> None:
    # Exemplul din story: 45 din 60 au venit, 75%.
    stats = calculeaza_statistici(
        [_event(1, PAST, capacity=80)], _tickets(1, folosita=45, activa=15), NOW
    )

    ev = stats["events"][0]
    assert (ev["capacity"], ev["registered"], ev["present"]) == (80, 60, 45)
    assert ev["hasTakenPlace"] is True
    assert ev["attendanceRate"] == 0.75


def test_eveniment_viitor_fara_rata() -> None:
    stats = calculeaza_statistici([_event(1, FUTURE)], _tickets(1, activa=12), NOW)

    ev = stats["events"][0]
    assert ev["registered"] == 12
    assert ev["present"] == 0
    assert ev["attendanceRate"] is None


def test_cei_care_au_renuntat_nu_sunt_numarati() -> None:
    stats = calculeaza_statistici(
        [_event(1, PAST)], _tickets(1, folosita=8, activa=2, anulata=5), NOW
    )

    ev = stats["events"][0]
    assert ev["registered"] == 10
    assert ev["attendanceRate"] == 0.8


def test_evenimentele_anulate_nu_sunt_incluse() -> None:
    stats = calculeaza_statistici(
        [_event(1, PAST), _event(2, PAST, status="anulat")],
        _tickets(1, folosita=5) + _tickets(2, folosita=50),
        NOW,
    )

    assert [e["id"] for e in stats["events"]] == ["1"]
    assert stats["totals"]["events"] == 1
    assert stats["totals"]["registered"] == 5


def test_totaluri_si_rata_medie() -> None:
    stats = calculeaza_statistici(
        [_event(1, PAST), _event(2, PAST), _event(3, FUTURE)],
        _tickets(1, folosita=9, activa=1)  # 90%
        + _tickets(2, folosita=5, activa=5)  # 50%
        + _tickets(3, activa=7),  # viitor, fără rată
        NOW,
    )

    totals = stats["totals"]
    assert totals["events"] == 3
    assert totals["registered"] == 27
    assert totals["present"] == 14
    assert totals["averageAttendanceRate"] == 0.7


def test_fara_evenimente_rata_medie_lipseste() -> None:
    stats = calculeaza_statistici([], [], NOW)

    assert stats["events"] == []
    assert stats["totals"]["averageAttendanceRate"] is None


def test_statistici_cer_autentificare() -> None:
    res = api_index.app.test_client().get("/api/organizer/statistici")

    assert res.status_code == 401
