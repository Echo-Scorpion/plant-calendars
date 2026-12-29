"""Human views are derived from the same interval evidence as the machine result."""

import json
from datetime import datetime

from .clock import stamp
from .packet import Decision


def _duration(n):
    if n % 60:
        return f"{n:,} s"
    return f"{n // 60:,} min"


def _display_rows(rows):
    """A cutoff inside a closure has no additional effect. Preserve the raw record."""
    previous = None
    for row in rows:
        if (
            previous
            and row["exclusions"]
            and previous["end"] == row["start"]
            and all(previous[k] == row[k] for k in ("shift_date", "revision", "exclusions"))
        ):
            previous["end"] = row["end"]
            previous["seconds"] += row["seconds"]
        else:
            if previous:
                yield previous
            previous = row.copy()
    if previous:
        yield previous


def describe(rows: list[dict], *, receiving=False) -> str:
    lines = []
    for row in _display_rows(rows):
        markers = list(row["exclusions"]) or ["staffed"]
        if row["past_cutoff"] and not row["exclusions"]:
            markers.append("past receiving cutoff")
        if row["shift_date"]:
            markers.append(f"shift {row['shift_date']} ({row['revision']})")
        lines.append(
            f"  {row['start']} -> {row['end']}  {_duration(row['seconds']):>10}  "
            + " | ".join(markers)
        )
    if not lines:
        return "  No wait." if receiving else "  Empty interval."
    return "\n".join(lines)


def _review_line(result, trace):
    """Show the scope and accounting without treating a receipt wait as lost staffing."""
    if result["status"] != "ok":
        return trace["diagnostic"]
    pieces = []
    if "staffing" in trace:
        by_date = {}
        for row in trace["staffing"]:
            if not row["exclusions"]:
                day = row["shift_date"]
                by_date[day] = by_date.get(day, 0) + row["seconds"]
        if "staffed_minutes" in result:
            pieces.append(f"{result['staffed_minutes']:,} staffed min")
        else:
            pieces.append(f"{sum(by_date.values()):,} staffed s")
        pieces.extend(f"{day} {_duration(n)}" for day, n in by_date.items())
    if "receiving_wait" in trace:
        wait = sum(row["seconds"] for row in trace["receiving_wait"])
        pieces.append(f"receipt {result['first_usable']} after {_duration(wait)}")
    return "  |  ".join(pieces)


def changes(diff: dict) -> str:
    def shown(record, name):
        if name not in record:
            return "(absent)"
        value = record[name]
        return value if isinstance(value, str) else json.dumps(value)

    affected = [
        what
        for what, key in [
            ("request", "request_changed"),
            ("policy", "policy_changed"),
            ("zone rules", "zone_rules_changed"),
            ("explanation", "trace_changed"),
        ]
        if diff[key]
    ]
    lines = [f"Decisions  {diff['original'][:12]} -> {diff['current'][:12]}"]
    if affected:
        lines.append("Changed  " + ", ".join(affected))
    if "before_trace" in diff:
        lines.append("  Before  " + _review_line(diff["before"], diff["before_trace"]))
        lines.append("  After   " + _review_line(diff["after"], diff["after_trace"]))
        if diff["availability_changed"]:
            lines.append("  Staffed intervals changed.")
            if not set(diff["changed_fields"]) - {"version"}:
                for key in ("before", "after"):
                    lines.append(f"  {key.title()} intervals")
                    lines.append(describe(diff[key + "_trace"]["staffing"]))
        elif not set(diff["changed_fields"]) - {"version"}:
            lines.append("  Operational result unchanged.")
    for key in diff["changed_fields"]:
        lines.append(f"  {key}  {shown(diff['before'], key)} -> {shown(diff['after'], key)}")
    if not diff["changed_fields"]:
        lines.append("  Identical result fields.")
    return "\n".join(lines) + "\n"


def _utc(iso):
    return iso.removesuffix("+00:00") + "Z"


def explain(decision: Decision) -> str:
    trace, result = decision.trace, decision.result
    lines = []
    for cal in decision.calendars:
        plant = f"{cal.plant}  |  " if cal.plant != cal.rules.zone else ""
        lines.append(
            f"{plant}{cal.rules.zone}  |  {cal.schedule.version}  "
            f"|  IANA {cal.rules.release}  |  policy {cal.policy_id[:12]}"
        )
        if cal.as_of is not None:
            lines.append(f"Evidence known at {cal.as_of.isoformat()}")
    if "arrival_utc" in trace:
        arrival = decision.calendars[-1].rules.local(datetime.fromisoformat(trace["arrival_utc"]))
        lines.append(
            f"Departure {_utc(trace['departure_utc'])}  |  Arrival {arrival}  "
            f"after {decision.packet['transit_seconds']} s in transit"
        )
    if "first_usable" in result:
        lines.append(
            f"First eligible receipt at {result['first_usable']}  "
            f"({_utc(trace['receipt_utc'])}, {trace['receipt_revision']})"
        )
    if "parts" in result:
        lines.append(
            f"Work finishes at {result['parts'][-1][1]} after "
            f"{result['work_seconds']} s work and {result['wait_seconds']} s wait"
        )
    if "staffed_minutes" in result:
        lines.append(
            f"{result['staffed_minutes']:,} staffed min  /  "
            f"{result['elapsed_minutes']:,} elapsed min  /  "
            f"{result['calendar_days']} local date boundaries"
        )
    if "staffed_seconds" in result:
        lines.append(
            f"{result['staffed_seconds']:,} staffed s  /  {result['elapsed_seconds']:,} elapsed s"
        )
    if "diagnostic" in trace:
        lines.append(trace["diagnostic"])
        if trace.get("options"):
            lines.append("Check the source record before selecting an instant.")
            for option in trace["options"]:
                point = decision.calendars[0].instant(option)
                lines.append(f"  {option} = {_utc(stamp(point))}")
    staff = decision.packet.get("resources", [])
    receiving = decision.packet.get("receiving_resources", [])
    if "staffing" in trace:
        name = "Staffing window" + ("  |  " + ", ".join(staff) if staff else "")
        lines.extend(["", name, describe(trace["staffing"])])
    if "receiving_wait" in trace:
        wait = trace["receiving_wait"]
        name = "Wait before receiving" + ("  |  " + ", ".join(receiving) if receiving else "")
        if wait:
            name += "  |  " + _duration(sum(r["seconds"] for r in wait))
        if wait and staff == receiving and trace.get("staffing", [])[: len(wait)] == wait:
            lines.extend(["", name + " (shown above)"])
        else:
            lines.extend(["", name, describe(wait, receiving=True)])
    return "\n".join(lines)
