"""Wire format and deterministic decision evidence, independent of file I/O."""

from dataclasses import dataclass

from .calendar import PlantCalendar
from .clock import SearchExhausted, TimeError, ZoneRules, parse_stamp, seconds, stamp
from .policy import fields
from .results import Window, minutes, validate_work


@dataclass(frozen=True)
class Decision:
    packet: dict
    calendars: tuple[PlantCalendar, ...]
    result: dict
    trace: dict


def _segments(cal: PlantCalendar, window: Window) -> list[dict]:
    return [
        {
            "start": cal.rules.local(row.start),
            "end": cal.rules.local(row.end),
            "utc": [stamp(row.start), stamp(row.end)],
            "seconds": row.seconds,
            "shift_date": row.owner.isoformat() if row.owner else None,
            "revision": row.version,
            "exclusions": list(row.exclusions),
            "past_cutoff": row.past_cutoff,
        }
        for row in window.segments
    ]


def _open(packet: dict, name: str, zones: dict[str, ZoneRules] | None) -> PlantCalendar:
    policy = packet[name]
    rules = None
    if zones is not None:
        if not isinstance(policy, dict) or not isinstance(policy.get("zone"), str):
            raise ValueError("Expected a named zone")
        rules = zones.get(policy["zone"])
        if rules is None:
            raise ValueError("No archived rules for this zone")
    return PlantCalendar.open(policy, zone_rules=rules, as_of=packet.get("as_of"))


def evaluate(packet: dict, *, zone_rules: ZoneRules | None = None) -> dict:
    """Return only the compatible machine result."""
    return decide(packet, None if zone_rules is None else {zone_rules.zone: zone_rules}).result


def decide(packet: dict, zones: dict[str, ZoneRules] | None = None) -> Decision:
    if not isinstance(packet, dict):
        raise ValueError("Expected a packet object")
    operation = packet.get("operation", "window")
    if operation == "handoff":
        fields(
            packet,
            {"calendar", "start", "destination", "transit_seconds"},
            {"operation", "search_days", "receiving_resources", "as_of"},
            "handoff",
        )
    elif operation == "work":
        fields(
            packet,
            {"calendar", "start", "end", "work_seconds", "resumable"},
            {"operation", "resources", "as_of"},
            "work",
        )
    elif operation == "intervals":
        fields(packet, {"calendar", "start", "end"}, {"operation", "resources", "as_of"}, operation)
    elif operation == "receiving":
        fields(
            packet,
            {"calendar", "start"},
            {"operation", "receiving_resources", "search_days", "as_of"},
            operation,
        )
    elif operation == "window":
        fields(
            packet,
            {"calendar", "start", "end"},
            {"operation", "search_days", "resources", "receiving_resources", "as_of"},
            "window",
        )
    else:
        raise ValueError(f"Unknown operation: {operation!r}")
    cal = _open(packet, "calendar", zones)
    request = {**packet, "calendar": cal.policy}
    calendars = (cal,)
    trace = {}
    receiving = packet.get("receiving_resources", ())
    days = packet.get("search_days", 14)
    if operation == "handoff":
        target = _open(packet, "destination", zones)
        calendars = (cal, target)
        request["destination"] = target.policy
    # Input shape and operation options are structural. An invalid observation
    # must not turn a malformed request into a successful process exit.
    if "resources" in packet:
        cal.schedule.select(packet["resources"])
    if operation in ("receiving", "window", "handoff"):
        calendars[-1]._receiving_options(receiving, days)
    if operation == "work":
        validate_work(packet["work_seconds"], packet["resumable"])
    try:
        if operation == "handoff":
            trip = cal.handoff(
                packet["start"],
                target,
                transit_seconds=packet["transit_seconds"],
                receiving_resources=receiving,
                search_days=days,
            )
            trace["departure_utc"] = stamp(trip.departure)
            trace["arrival_utc"] = stamp(trip.arrival)
            trace.update(_waiting(target, trip.arrival, trip.receipt, receiving))
            return Decision(
                request,
                calendars,
                {
                    "status": "ok",
                    "arrival": target.rules.local(trip.arrival),
                    "first_usable": trip.receipt.local_time,
                    "wait_seconds": trip.receipt.wait_seconds,
                },
                trace,
            )
        if operation == "receiving":
            arrival = cal.instant(packet["start"], "start")
            receipt = cal.next_receiving(arrival, resources=receiving, search_days=days)
            return Decision(
                request,
                calendars,
                {
                    "status": "ok",
                    "version": receipt.version,
                    "shift_date": receipt.owner.isoformat(),
                    "first_usable": receipt.local_time,
                    "wait_seconds": receipt.wait_seconds,
                },
                _waiting(cal, arrival, receipt, receiving),
            )
        endpoints = []
        for name in ("start", "end"):
            value = packet[name]
            if operation == "window" and parse_stamp(value, name).second:
                raise ValueError(
                    "A minute packet requires whole minutes. Use intervals for seconds."
                )
            endpoints.append(cal.instant(value, name))
        window = cal.staffed_between(*endpoints, resources=packet.get("resources", ()))
        trace["staffing"] = _segments(cal, window)
        if operation == "intervals":
            return Decision(
                request,
                calendars,
                {
                    "status": "ok",
                    "version": cal.schedule.version,
                    "calendar_days": window.calendar_days,
                    "elapsed_seconds": window.elapsed_seconds,
                    "staffed_seconds": window.staffed_seconds,
                    "by_start_date_seconds": [
                        [d.isoformat(), s] for d, s in window.by_start_date_seconds.items()
                    ],
                    "intervals": [
                        [cal.rules.local(i.start), cal.rules.local(i.end)] for i in window.intervals
                    ],
                },
                trace,
            )
        if operation == "work":
            work = packet["work_seconds"]
            used = window.consume(work, resumable=packet["resumable"])
            return Decision(
                request,
                calendars,
                {
                    "status": "ok",
                    "work_seconds": work,
                    "wait_seconds": seconds(used[-1].end - window.start) - work,
                    "parts": [[cal.rules.local(p.start), cal.rules.local(p.end)] for p in used],
                },
                trace,
            )
        if any(row.seconds % 60 for row in window.segments):
            raise ValueError("A working boundary falls between minutes. Use intervals for seconds.")
        receipt = cal.next_receiving(window.start, resources=receiving, search_days=days)
        if receipt.wait_seconds % 60 or receipt.instant.astimezone(cal.rules.tz).second:
            raise ValueError("Receipt falls between minutes. Use receiving for seconds.")
    except TimeError as exc:
        result = {"status": "invalid", "field": exc.field, "code": exc.code}
        return Decision(
            request, calendars, result, {"diagnostic": str(exc), "options": list(exc.options)}
        )
    except SearchExhausted as exc:
        if operation == "handoff":
            departure, arrival = cal.transit(packet["start"], packet["transit_seconds"])
            trace.update(departure_utc=stamp(departure), arrival_utc=stamp(arrival))
        trace["diagnostic"] = str(exc)
        code = "insufficient_work_time" if operation == "work" else "search_exhausted"
        return Decision(request, calendars, {"status": "unavailable", "code": code}, trace)
    trace.update(_waiting(cal, window.start, receipt, receiving))
    result = {
        "status": "ok",
        "version": cal.schedule.version,
        "calendar_days": window.calendar_days,
        "elapsed_minutes": window.elapsed_minutes,
        "staffed_minutes": window.staffed_minutes,
        "by_start_date": [
            [d.isoformat(), minutes(s)] for d, s in window.by_start_date_seconds.items()
        ],
        "first_usable": receipt.local_time,
    }
    return Decision(request, calendars, result, trace)


def _waiting(cal, start, receipt, resources):
    wait = cal.staffed_between(start, receipt.instant, resources=resources)
    return {
        "receiving_wait": _segments(cal, wait),
        "receipt_revision": receipt.version,
        "receipt_utc": stamp(receipt.instant),
    }
