"""KAN-63 (#45) Statistici de prezență pentru organizator.

Pure computation over rows already loaded from `events` and `tickets`, so it is easy to test.
"""

from datetime import UTC, datetime
from typing import Any

# A registration counts while its ticket is valid or was used at the door; cancelled
# ones ('anulata', see KAN-49) are not counted. Present means the ticket was scanned.
REGISTERED_STATUSES = {"activa", "folosita", "utilizata"}
PRESENT_STATUSES = {"folosita", "utilizata"}


def _parse(value: Any) -> datetime | None:
    try:
        dt = datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def calculeaza_statistici(
    events: list[dict[str, Any]],
    tickets: list[dict[str, Any]],
    now: datetime | None = None,
) -> dict[str, Any]:
    """Per-event and total attendance for the given events.

    - Cancelled events are left out entirely.
    - The attendance rate exists only for events that have already started and have at
      least one registration; upcoming events show seats and registrations only.
    - The average rate is the mean of the per-event rates.
    """
    now = now or datetime.now(UTC)
    counts: dict[str, dict[str, int]] = {}
    for t in tickets:
        status = str(t.get("status", "")).strip().lower()
        c = counts.setdefault(str(t.get("event_id")), {"registered": 0, "present": 0})
        if status in REGISTERED_STATUSES:
            c["registered"] += 1
        if status in PRESENT_STATUSES:
            c["present"] += 1

    per_event: list[dict[str, Any]] = []
    for ev in events:
        # Evenimentele anulate și ciornele (nepublicate) nu intră în statistici.
        if str(ev.get("status", "")).strip().lower() in ("anulat", "ciorna", "draft"):
            continue
        c = counts.get(str(ev.get("id")), {"registered": 0, "present": 0})
        start = _parse(ev.get("start_time"))
        has_taken_place = start is not None and start <= now
        rate = (
            round(c["present"] / c["registered"], 4)
            if has_taken_place and c["registered"] > 0
            else None
        )
        per_event.append(
            {
                "id": str(ev.get("id")),
                "title": ev.get("title", ""),
                "startsAt": str(ev.get("start_time") or ""),
                "capacity": int(ev.get("capacity") or 0),
                "registered": c["registered"],
                "present": c["present"] if has_taken_place else 0,
                "hasTakenPlace": has_taken_place,
                "attendanceRate": rate,
            }
        )

    per_event.sort(key=lambda e: e["startsAt"])
    rates = [e["attendanceRate"] for e in per_event if e["attendanceRate"] is not None]
    return {
        "totals": {
            "events": len(per_event),
            "registered": sum(e["registered"] for e in per_event),
            "present": sum(e["present"] for e in per_event),
            "averageAttendanceRate": round(sum(rates) / len(rates), 4) if rates else None,
        },
        "events": per_event,
    }
