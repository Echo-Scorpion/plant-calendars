"""Prepare a complete proposed policy from a small, explicit edit. Never save it."""

from copy import deepcopy
from datetime import UTC, datetime

from .calendar import PlantCalendar
from .clock import PolicyError, ZoneRules, instant_utc
from .policy import WEEK, Schedule, Week, day_value, fields, label

_ALL = datetime.max.replace(tzinfo=UTC, microsecond=0)
_SCHEDULE = {"weekly", "resources", "close", "reopen", "cutoff"}
_DATES = {"effective_from", "recorded_at"}


def _template(week: Week) -> dict:
    return {
        "weekly": {
            name: [[a.isoformat("minutes"), b.isoformat("minutes")] for a, b in shifts]
            for name, shifts in zip(WEEK, week.weekly, strict=True)
            if shifts
        },
        "closed_dates": sorted(day.isoformat() for day in week.closed_dates),
    }


def _replacement(current: Schedule, edit: dict) -> dict:
    """Materialize a whole dated schedule, including inherited resource choices."""
    return {
        **_template(current.week),
        "version": edit["version"],
        "effective_from": edit["effective_from"],
        "recorded_at": edit["recorded_at"],
        "cutoff": current.cutoff.isoformat("minutes") if current.cutoff else None,
        "resources": {name: _template(week) if week else {} for name, week in current.resources},
    }


def _dates(change: dict, key: str) -> set[str]:
    if key not in change:
        return set()
    dates = change[key]
    if not isinstance(dates, list) or not dates:
        raise PolicyError(f"{key} requires a nonempty list of dates")
    distinct = {day_value(d).isoformat() for d in dates}
    if len(dates) != len(distinct):
        raise PolicyError(f"Duplicate date in {key}")
    return distinct


def _apply(schedule: dict, edit: dict) -> None:
    for name in ("weekly", "resources"):
        if name in edit:
            values = edit[name]
            if not isinstance(values, dict) or not values:
                raise PolicyError(f"{name} requires a nonempty object")
            if name == "resources" and values.keys() - schedule.get("resources", {}).keys():
                raise PolicyError("Use a complete policy to add a resource")
            # Python callers may reuse a dictionary for plant and line hours.
            # Replacing one mapping gives the same isolation as a JSON round-trip.
            schedule[name] = {**schedule[name], **values}
    if "cutoff" in edit:
        schedule["cutoff"] = edit["cutoff"]
    if "version" in edit:
        schedule["version"] = label(edit["version"], "version")
    close, reopen = _dates(edit, "close"), _dates(edit, "reopen")
    if close or reopen:
        closed = set(schedule.get("closed_dates", []))
        if (close & reopen) or (closed & close) or (reopen - closed):
            raise PolicyError("Conflicting date edits or unexpected prior closure state")
        schedule["closed_dates"] = sorted((closed | close) - reopen)


def amend(policy: dict, change: dict, *, zone_rules: ZoneRules | None = None) -> dict:
    """Return a detached proposed calendar. Use preview to inspect affected decisions.

    Undated edits target a template without revisions. A dated change starts from the
    schedule effective on its date, using only revisions visible at its recording.
    Outages carry their own scopes and recording times and are appended separately.
    """
    fields(change, set(), _SCHEDULE | _DATES | {"version", "outages"}, "change")
    candidate, edit = deepcopy(policy), deepcopy(change)
    # Validate the entire supplied policy, even if the earliest observation is older.
    original = PlantCalendar.open(candidate, zone_rules=zone_rules, as_of=_ALL)
    observations = {_ALL}
    if "outages" in edit:
        events = edit["outages"]
        if len(edit) != 1 or not isinstance(events, list) or not events:
            raise PolicyError("Supply a nonempty outage list separately from schedule edits")
        candidate["outages"] = [*candidate.get("outages", []), *events]
    else:
        if not edit.keys() & _SCHEDULE:
            raise PolicyError("Specify a change to the schedule or its exceptions")
        if edit.keys() & _DATES:
            if not (_DATES | {"version"}) <= edit.keys():
                raise PolicyError("A dated change needs effective_from, recorded_at and version")
            effective = day_value(edit["effective_from"])
            if not isinstance(edit["recorded_at"], str):
                raise PolicyError("A recording time must be an offset-bearing timestamp string")
            observed = instant_utc(edit["recorded_at"], "recorded_at")
            visible = PlantCalendar.open(candidate, zone_rules=original.rules, as_of=observed)
            selected = _replacement(visible.schedule_on(effective), edit)
            candidate["revisions"] = [*candidate.get("revisions", []), selected]
            # The newest correction can mask an invalid join that existed earlier.
            # Check each distinct snapshot reachable from the new recording on.
            recordings = (
                instant_utc(r["recorded_at"], "recorded_at") for r in candidate["revisions"]
            )
            observations = {t for t in recordings if t >= observed}
        else:
            if original.revisions:
                raise PolicyError("A policy with schedule revisions needs a dated change")
            selected = candidate
        _apply(selected, edit)
    for when in sorted(observations):
        PlantCalendar.open(candidate, zone_rules=original.rules, as_of=when)
    return candidate
