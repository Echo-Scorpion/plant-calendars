"""Production owns handoff order, demand and the definition of eligible waiting."""

from plant_calendars import PlantCalendar, SearchExhausted


def measure(calendar: PlantCalendar, data: dict) -> dict:
    a, b = data["start"], data["end"]
    free = calendar.instant(data["machine_free"])
    checked = calendar.instant(data["kit_checked"])
    if calendar.as_of is None or max(free, checked, calendar.instant(b)) > calendar.as_of:
        raise ValueError("Measured work and kit events must be known by the observation time")
    waiting = calendar.staffed_between(free, max(free, checked), resources=["line"])
    machine = calendar.staffed_between(a, b, resources=["line"])
    return {
        "staffed_seconds": calendar.staffed_between(a, b).staffed_seconds,
        "machine_seconds": machine.staffed_seconds,
        "eligible_wait_seconds": waiting.staffed_seconds,
        "machine_intervals": [
            [calendar.rules.local(i.start), calendar.rules.local(i.end)] for i in machine.intervals
        ],
    }


def first_ready(calendar: PlantCalendar, data: dict, release: str | None) -> str | None:
    """Earliest evidenced opportunity given one checked kit, one machine and no competition."""
    if release is None:
        return None
    end = min(calendar.as_of, calendar.instant(data["end"]))
    return _opportunity(calendar, data, calendar.instant(release), end)


def project(calendar: PlantCalendar, data: dict, receipt: str) -> tuple[str | None, str | None]:
    """Forecast immediate, resumable inspection. Clearance is still a separate event."""
    start = calendar.instant(receipt)
    end = calendar.instant(data["forecast_end"])
    if start >= end:
        return None, None
    inspection = calendar.staffed_between(start, end, resources=["inspection"])
    try:
        finish = inspection.consume(data["inspection_seconds"], resumable=True)[-1].end
    except SearchExhausted:
        return None, None
    possible = None
    if data["arrived"] >= data["required"]:
        possible = _opportunity(calendar, data, finish, end)
    return calendar.rules.local(finish), possible


def _opportunity(calendar, data, material, end):
    start = max(
        material, calendar.instant(data["machine_free"]), calendar.instant(data["kit_checked"])
    )
    if start >= end:
        return None
    spans = calendar.staffed_between(start, end, resources=["line"]).intervals
    return calendar.rules.local(spans[0].start) if spans else None
