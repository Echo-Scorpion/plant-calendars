"""Self-contained decision records. Hashes detect damage, not authorship."""

import json
import os
import struct
from base64 import b64decode, b64encode
from collections.abc import Iterable
from pathlib import Path
from tempfile import NamedTemporaryFile

from .amend import amend
from .calendar import PlantCalendar
from .clock import ZoneRules
from .history import canonical, digest
from .packet import Decision, decide
from .policy import fields, label

FORMAT = "plant-calendars/1"
ENGINE = "0.2.0"
# Earlier records are admitted only after full recomputation using their original
# TZif bytes. New captures always use the current engine label.
READABLE_ENGINES = ("0.1.0", ENGINE)


class ArchiveError(ValueError):
    """The original decision cannot be verified by this engine."""


def _record(decision: Decision, *, engine: str = ENGINE) -> dict:
    zones = {}
    for cal in decision.calendars:
        rules = cal.rules
        zones[rules.zone] = {
            "release": rules.release,
            "sha256": rules.digest,
            "tzif": b64encode(rules.data).decode("ascii"),
        }
    body = {
        "format": FORMAT,
        "engine": engine,
        "packet": decision.packet,
        "zones": zones,
        "result": decision.result,
        "trace": decision.trace,
    }
    # Detach mutable nested inputs from the evidence returned to the caller.
    return json.loads(canonical({**body, "id": digest(body)}))


def capture(packet: dict, *, zones: dict[str, ZoneRules] | None = None) -> dict:
    """Calculate once and freeze only information visible at the observation cutoff."""
    return _record(decide(packet, zones))


def _restore(record: dict) -> dict[str, ZoneRules]:
    fields(
        record, {"format", "engine", "packet", "zones", "result", "trace", "id"}, set(), "record"
    )
    if record["format"] != FORMAT or record["engine"] not in READABLE_ENGINES:
        raise ArchiveError("Unsupported record or engine. Use the original engine to replay.")
    if digest({k: v for k, v in record.items() if k != "id"}) != record["id"]:
        raise ArchiveError("Record content differs from its recorded identity")
    if not isinstance(record["zones"], dict) or not record["zones"]:
        raise ArchiveError("Missing archived time-zone data")
    zones = {}
    for zone, meta in record["zones"].items():
        fields(meta, {"release", "sha256", "tzif"}, set(), "zone record")
        if not isinstance(meta["tzif"], str) or len(meta["tzif"]) > 1_000_000:
            raise ArchiveError("Invalid time-zone data length")
        data = b64decode(meta["tzif"], validate=True)
        rules = ZoneRules(label(zone, "zone"), label(meta["release"], "release"), data)
        if rules.digest != meta["sha256"] or not data.startswith(b"TZif"):
            raise ArchiveError(f"Damaged zone data for {zone}")
        zones[zone] = rules
    return zones


def verify_record(record: dict) -> Decision:
    """Recompute using archived bytes only. Compare the trace and result exactly."""
    try:
        decision = decide(record["packet"], _restore(record))
        reproduced = _record(decision, engine=record["engine"])
    except ArchiveError:
        raise
    except (
        KeyError,
        ValueError,
        TypeError,
        AssertionError,
        OverflowError,
        IndexError,
        EOFError,
        struct.error,
    ) as exc:
        raise ArchiveError(f"Invalid decision record: {exc}") from exc
    if canonical(reproduced) != canonical(record):
        raise ArchiveError("Replay disagrees with the original decision or explanation")
    return decision


def replay(record: dict) -> dict:
    return verify_record(record).result


def compare(record: dict, packet: dict, *, zones: dict[str, ZoneRules] | None = None) -> dict:
    """Evaluate a new scenario without overwriting an earlier interpretation."""
    return _compare_decision(record, decide(packet, zones))


def _compare_decision(record: dict, after: Decision) -> dict:
    return _difference(record, verify_record(record), after)


def _availability(trace):
    """Compare actual UTC opportunities, ignoring internal cutoff partitions."""
    if "staffing" not in trace:
        return None
    spans = []
    for row in trace["staffing"]:
        if not row["exclusions"]:
            a, b = row["utc"]
            if spans and spans[-1][1] == a:
                a = spans.pop()[0]
            spans.append((a, b))
    return spans


def _difference(record: dict, before: Decision, after: Decision) -> dict:
    current = _record(after)
    a, b = before.result, after.result
    x, y = _availability(before.trace), _availability(after.trace)

    def request(d):
        return {
            key: value for key, value in d.packet.items() if key not in ("calendar", "destination")
        }

    return {
        "original": record["id"],
        "current": current["id"],
        "policy_changed": [c.policy_id for c in before.calendars]
        != [c.policy_id for c in after.calendars],
        "zone_rules_changed": record["zones"] != current["zones"],
        "request_changed": canonical(request(before)) != canonical(request(after)),
        "trace_changed": canonical(before.trace) != canonical(after.trace),
        "availability_changed": x != y if x is not None and y is not None else None,
        "before": a,
        "after": b,
        "changed_fields": sorted(
            k
            for k in a.keys() | b.keys()
            if k not in a or k not in b or canonical(a[k]) != canonical(b[k])
        ),
    }


def preview(records: Iterable[dict], policy: dict, *, change: dict | None = None) -> dict:
    """Try a full policy against saved decisions with their original facts and zone data.

    Each record must name the target plant in exactly one role. A version label change
    is reported but does not on its own count as a changed operational outcome.
    With change supplied, policy must match the base of every saved decision.
    Include both complete traces in this mode for review of unchanged outcomes too.
    """
    if not isinstance(policy, dict) or not isinstance(policy.get("zone"), str):
        raise ValueError("Expected a complete proposed calendar with a named zone")
    zone = policy["zone"]
    plant = policy.get("plant", zone)
    seen = set()
    decisions = []
    for record in records:
        before = verify_record(record)
        if record["id"] in seen:
            raise ValueError("Duplicate decision in preview")
        seen.add(record["id"])
        matches = [
            role
            for role, cal in zip(("calendar", "destination"), before.calendars, strict=False)
            if cal.plant == plant and cal.rules.zone == zone
        ]
        if len(matches) != 1:
            raise ValueError(f"Expected exactly one role for {plant} in {zone} per decision")
        (role,) = matches
        zones = {cal.rules.zone: cal.rules for cal in before.calendars}
        proposed = policy
        if change is not None:
            prior = before.calendars[0 if role == "calendar" else 1]
            visible = PlantCalendar.open(policy, zone_rules=prior.rules, as_of=prior.as_of)
            if visible.policy_id != prior.policy_id:
                raise ValueError("The base policy differs from the saved decision")
            proposed = amend(policy, change, zone_rules=prior.rules)
        revised = decide({**before.packet, role: proposed}, zones)
        entry = {"role": role, **_difference(record, before, revised)}
        if change is not None:
            entry.update(before_trace=before.trace, after_trace=revised.trace)
        decisions.append(entry)
    if not decisions:
        raise ValueError("Select at least one recorded decision")
    return {
        "plant": plant,
        "zone": zone,
        "reviewed": len(decisions),
        "outcomes_changed": sum(
            any(key != "version" for key in d["changed_fields"]) for d in decisions
        ),
        "explanations_changed": sum(d["trace_changed"] for d in decisions),
        "availability_changes": sum(d["availability_changed"] is True for d in decisions),
        "decisions": decisions,
    }


def save_record(path: Path | str, record: dict) -> None:
    """Commit a complete new file without replacing an existing decision, even on retry."""
    verify_record(record)
    path = Path(path)
    content = (canonical(record) + "\n").encode("utf-8")
    staged = None
    try:
        with NamedTemporaryFile(dir=path.parent, prefix=".decision-", delete=False) as temp:
            staged = Path(temp.name)
            temp.write(content)
            temp.flush()
            os.fsync(temp.fileno())
        try:
            os.link(staged, path)
        except FileExistsError:
            if path.is_symlink() or not path.is_file() or path.read_bytes() != content:
                raise ArchiveError(f"Refusing to overwrite a different record: {path}") from None
    finally:
        if staged is not None:
            staged.unlink(missing_ok=True)
