"""Coordinate two local callers without changing a purchasing or scheduling system."""

import json
from datetime import timedelta
from hashlib import sha256
from itertools import pairwise
from pathlib import Path

from plant_calendars import (
    ArchiveError,
    PlantCalendar,
    ZoneRules,
    capture,
    instant_utc,
    verify_record,
)

from . import production, purchasing


def load(plant="lake") -> dict:
    filename = {"lake": "coordination.json", "river": "river.json"}[plant]
    return json.loads(Path(__file__).with_name(filename).read_text(encoding="utf-8"))


def review(data: dict, *, zone_rules: ZoneRules | None = None) -> dict:
    calendar = PlantCalendar.open(data["calendar"], as_of=data["as_of"], zone_rules=zone_rules)
    purchase = purchasing.assess(calendar, data)
    timer = production.measure(calendar, data)
    estimate, possible = production.project(calendar, data, purchase["receipt"])
    return {
        "as_of": data["as_of"],
        "policy_id": calendar.policy_id,
        "zone_release": calendar.rules.release,
        "purchasing": purchase,
        "timer": timer,
        "inspection_estimate": estimate,
        "conditional_line_ready": possible,
        "confirmed_line_ready": production.first_ready(
            calendar, data, purchase["release_for_required_quantity"]
        ),
    }


def sensitivity(data: dict, predicted: str, actual: str) -> dict:
    """Hold caller assumptions fixed. No observations or releases are added."""
    cal = PlantCalendar.open(data["calendar"], as_of=data["as_of"])
    error = purchasing.forecast_error(cal, predicted, actual)
    a, b = cal.instant(predicted), cal.instant(actual)
    lo, hi = sorted((a, b))
    segments = cal.staffed_between(lo, hi + timedelta(seconds=1), resources=["dock"]).segments
    crossed = any(
        left.receivable and right.past_cutoff and left.owner == right.owner
        for left, right in pairwise(segments)
    )

    def projected(arrival):
        receipt = cal.next_receiving(arrival, resources=["dock"])
        return production.project(cal, data, receipt.local_time)[1]

    initial, revised = projected(a), projected(b)
    difference = None
    if initial and revised:
        difference = int((cal.instant(revised) - cal.instant(initial)).total_seconds())
    return {
        **error,
        "predicted_ready": initial,
        "revised_ready": revised,
        "crossed_cutoff": crossed,
        "readiness_error_seconds": difference,
        "false_early_promise": None if difference is None else difference > 0,
    }


def _encode(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _request(data: dict) -> dict:
    request = {k: data[k] for k in ("calendar", "as_of", "start", "end")}
    request.update(resources=["line"], receiving_resources=["dock"])
    return request


def freeze(data: dict, *, zone_rules: ZoneRules | None = None) -> dict:
    """Bind observations visible then to the exact calendar decision and policy bytes."""
    request = _request(data)
    evidence = capture(request, zones=None if zone_rules is None else {zone_rules.zone: zone_rules})
    (calendar,) = verify_record(evidence).calendars
    return _bind(data, calendar, evidence)


def _bind(data, calendar, evidence):
    facts = {
        k: data[k]
        for k in (
            "due_date",
            "arrived",
            "required",
            "machine_free",
            "kit_checked",
            "inspection_seconds",
            "forecast_end",
        )
    }
    facts["receipt_event"] = purchasing.visible_receipt(data, calendar.as_of)
    facts["releases"] = [
        r
        for r in data["releases"]
        if instant_utc(r["recorded_at"], "recorded_at") <= calendar.as_of
    ]
    body = {
        "format": "handoff/2",
        "calendar_record": evidence,
        "inputs": facts,
        "decision": review(data, zone_rules=calendar.rules),
    }
    return json.loads(_encode({**body, "id": sha256(_encode(body).encode()).hexdigest()}))


def reopen(record: dict) -> dict:
    """Recompute both caller decisions from the record, without consulting current data."""
    if not isinstance(record, dict) or record.get("format") != "handoff/2":
        raise ArchiveError("Use the caller version that recorded this handoff")
    try:
        evidence = verify_record(record["calendar_record"])
        (calendar,) = evidence.calendars
        data = {k: evidence.packet[k] for k in ("calendar", "as_of", "start", "end")}
        if _request(data) != evidence.packet:
            raise ArchiveError("Handoff needs a line window and dock receiving record")
        # The verifier already recomputed the original calendar record. Reuse its
        # exact identity when recomputing the caller observations under a later build.
        reproduced = _bind({**record["inputs"], **data}, calendar, record["calendar_record"])
        if _encode(reproduced) != _encode(record):
            raise ArchiveError("Handoff differs from its recorded facts or decision")
        return reproduced["decision"]
    except (KeyError, TypeError, ValueError) as exc:
        raise ArchiveError(f"Cannot verify this handoff. {exc}") from exc
