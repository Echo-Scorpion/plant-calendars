"""Exercise the installed 2026 zone catalog using UTC probes and known elapsed lengths.

Daily probes can miss two mutually cancelling changes in a day. Zone names include
links. No inference is made about earlier history or other versions of zoneinfo.
"""

from collections import Counter
from datetime import UTC, datetime, timedelta
from importlib.resources import files
from zoneinfo import ZoneInfo

import tzdata

from plant_calendars import PlantCalendar, PolicyError, TimeError, capture, replay

START = datetime(2026, 1, 1, tzinfo=UTC)
END = datetime(2027, 1, 1, tzinfo=UTC)
SECOND = timedelta(seconds=1)
HOUR = 3600 * SECOND
DAY = 24 * HOUR
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def transitions(zone):
    """Bracket offset changes from the UTC side, then bisect to the first changed second."""
    lower = START - SECOND
    offset = lower.astimezone(zone).utcoffset()
    while lower < END - SECOND:
        upper = min(lower + DAY, END - SECOND)
        new = upper.astimezone(zone).utcoffset()
        if new != offset:
            a, b = lower, upper
            while b - a > SECOND:
                mid = a + (b - a) // (2 * SECOND) * SECOND
                if mid.astimezone(zone).utcoffset() == offset:
                    a = mid
                else:
                    b = mid
            yield b, offset, new
        lower, offset = upper, new


def same(actual, expected, context):
    if actual != expected:
        raise ValueError(f"{context} expected {expected!r}, got {actual!r}")


def reject(cal, label, code):
    try:
        cal.instant(label)
    except TimeError as exc:
        same(exc.code, code, (cal.rules.zone, label))
        return
    raise ValueError(f"Unexpected silent acceptance in {cal.rules.zone}: {label}")


def clock(point):
    if point.second:
        raise ValueError(f"Expected a minute boundary in this 2026 survey: {point!s}")
    return point.strftime("%H:%M")


def test_transition(zone, t, old, new):
    # Construct an eight-hour shift using endpoints four hours either side of the
    # transition. The resource interruption spans precisely five physical seconds.
    scope = (zone.key, t)
    a, b = t - 4 * HOUR, t + 4 * HOUR
    left, right = a.astimezone(zone), b.astimezone(zone)
    stop, resume = t - 2 * SECOND, t + 3 * SECOND
    policy = {
        "zone": zone.key,
        "version": "survey",
        "weekly": {DAYS[left.weekday()]: [[clock(left), clock(right)]]},
        "resources": {"line": {}},
        "outages": [
            {
                "start": stop.astimezone(zone).isoformat(),
                "end": resume.astimezone(zone).isoformat(),
                "kind": "maintenance",
                "resource": "line",
                "reason": "Five-second reset",
            }
        ],
    }
    cal = PlantCalendar.open(policy)
    whole = cal.staffed_between(left.isoformat(), right.isoformat())
    same(whole.staffed_seconds, 28800, scope)
    same(whole.by_start_date_seconds, {left.date(): 28800}, scope)
    line = cal.staffed_between(a, b, resources=["line"])
    same([(i.start, i.end) for i in line.intervals], [(a, stop), (resume, b)], scope)
    same(cal.next_receiving(stop, resources=["line"]).instant, resume, scope)
    same(cal.next_receiving(stop).instant, stop, scope)
    same(cal.next_receiving(resume, resources=["line"]).instant, resume, scope)
    for point in (stop, t - SECOND, t, resume):
        same(cal.instant(point.astimezone(zone).isoformat()), point, scope)
    before = cal.staffed_between(a, t, resources=["line"])
    after = cal.staffed_between(t, b, resources=["line"])
    same((before.staffed_seconds, after.staffed_seconds), (14398, 14397), scope)
    packet = {
        "operation": "intervals",
        "calendar": policy,
        "start": left.isoformat(),
        "end": right.isoformat(),
        "resources": ["line"],
    }
    same(replay(capture(packet))["staffed_seconds"], 28795, scope)

    # Choose the midpoint of the duplicate or absent wall labels independently.
    label = t.replace(tzinfo=None) + min(old, new) + abs(new - old) // 2
    if new < old:
        reject(cal, label.isoformat(), "ambiguous_time")
        for offset in (old, new):
            point = (label - offset).replace(tzinfo=UTC)
            same(cal.instant(point.astimezone(zone).isoformat()), point, scope)
    else:
        reject(cal, label.isoformat(), "nonexistent_time")
    # A policy boundary cannot silently select a fold or advance through a gap.
    changed = {**policy, "weekly": {DAYS[label.weekday()]: [[clock(label), clock(right)]]}}
    try:
        PlantCalendar.open(changed).staffed_between(a, b)
    except PolicyError as exc:
        code = "ambiguous_time" if new < old else "nonexistent_time"
        if code not in str(exc):
            raise
        return
    raise ValueError(f"Silent policy boundary in {scope}")


def main():
    catalog = files("tzdata").joinpath("zones").read_text(encoding="ascii").splitlines()
    counts = Counter()
    changed = 0
    for key in catalog:
        with files("tzdata.zoneinfo").joinpath(*key.split("/")).open("rb") as source:
            zone = ZoneInfo.from_file(source, key=key)
        cal = PlantCalendar.open({"zone": key, "version": "probe", "weekly": {}})
        stamp = START.astimezone(zone)
        same(cal.instant(stamp.isoformat()), START, key)
        reject(cal, stamp.replace(tzinfo=None).isoformat() + "+23:59", "invalid_offset")
        events = list(transitions(zone))
        changed += int(bool(events))
        for t, old, new in events:
            test_transition(zone, t, old, new)
            counts[(new - old) // SECOND] += 1
    if not counts or -1800 not in counts or 1800 not in counts:
        raise ValueError("Missing expected 2026 offset changes")
    print("IANA", tzdata.IANA_VERSION, "| zone names", len(catalog), "| with changes", changed)
    print("Offset change in seconds and count", dict(sorted(counts.items())))
    print("Verified", counts.total(), "transition windows, five-second resets and replays.")


if __name__ == "__main__":
    main()
