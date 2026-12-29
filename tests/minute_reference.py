"""Slow test oracle for the minute profile with unambiguous shift boundaries.

Walk the UTC timeline and decide membership from the local clock on each tick.
This deliberately avoids the library's interval construction and policy machinery.
"""

from collections import Counter
from datetime import UTC, datetime, timedelta
from importlib.resources import files
from zoneinfo import ZoneInfo

WEEK = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
TICK = timedelta(minutes=1)


def resolve(value, zone):
    parsed = datetime.fromisoformat(value)
    wall = parsed.replace(tzinfo=None)
    possibilities = {
        wall.replace(tzinfo=zone, fold=fold).astimezone(UTC) for fold in (0, 1)
    }
    valid = {p for p in possibilities if p.astimezone(zone).replace(tzinfo=None) == wall}
    if not valid:
        return "nonexistent_time"
    if parsed.tzinfo is not None:
        instant = parsed.astimezone(UTC)
        return instant if instant in valid else "invalid_offset"
    if len(valid) > 1:
        return "ambiguous_time"
    return valid.pop()


def shift_date(local, calendar):
    today = local.date()
    clock = local.strftime("%H:%M")
    for day in (today, today - timedelta(days=1)):
        if day.isoformat() in calendar.get("closed_dates", ()):
            continue
        for opening, closing in calendar["weekly"].get(WEEK[day.weekday()], ()):
            # Compare (days since opening date, wall clock) to local shift bounds.
            position = ((today - day).days, clock)
            if (0, opening) <= position < (int(closing < opening), closing):
                return day
    return None


def reference(packet):
    calendar = packet["calendar"]
    with files("tzdata.zoneinfo").joinpath(*calendar["zone"].split("/")).open("rb") as source:
        zone = ZoneInfo.from_file(source)
    start, end = (resolve(packet[field], zone) for field in ("start", "end"))
    for field, value in (("start", start), ("end", end)):
        if isinstance(value, str):
            return {"status": "invalid", "code": value, "field": field}

    counts = Counter()
    first = None
    day = start.astimezone(zone).date()
    last = day + timedelta(days=packet.get("search_days", 14))
    cutoff = calendar.get("cutoff")
    tick = start
    while tick < end or first is None:
        local = tick.astimezone(zone)
        if first is None and local.date() > last + timedelta(days=1):
            return {"status": "unavailable", "code": "search_exhausted"}
        owner = shift_date(local, calendar)
        if owner:
            if tick < end:
                counts[owner.isoformat()] += 1
            if first is None and owner <= last and (
                cutoff is None or (owner == local.date() and local.strftime("%H:%M") < cutoff)
            ):
                first = local.isoformat(timespec="minutes")
        tick += TICK

    return {
        "status": "ok",
        "version": calendar["version"],
        "calendar_days": (end.astimezone(zone).date() - day).days,
        "elapsed_minutes": (end - start) // TICK,
        "staffed_minutes": counts.total(),
        "by_start_date": [list(pair) for pair in sorted(counts.items())],
        "first_usable": first,
    }
