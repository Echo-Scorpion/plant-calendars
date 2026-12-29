"""Select only the information recorded by a specified observation instant."""

import json
from dataclasses import dataclass
from datetime import date, datetime
from hashlib import sha256

from .clock import PolicyError, instant_utc
from .policy import DAY, Schedule, day_value, fields


def canonical(value) -> str:
    """Portable JSON for local content comparison, independent of object order."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value) -> str:
    return sha256(canonical(value).encode("utf-8")).hexdigest()


def known_policy(policy: dict, as_of: datetime | None) -> dict:
    """Build a detached snapshot. Never archive future corrections as earlier evidence."""
    selected = dict(policy)
    for name in ("revisions", "outages"):
        items = policy.get(name, [])
        if not isinstance(items, list):
            raise PolicyError(f"{name} must be an array")
        # An explicitly dated snapshot always carries both visible lists. Otherwise adding
        # the very first future correction changes an earlier decision's identity.
        if name not in policy and as_of is None:
            continue
        selected[name] = []
        for record in items:
            if not isinstance(record, dict):
                raise PolicyError(f"Expected an object in {name}")
            if name == "revisions" or "recorded_at" in record:
                if as_of is None:
                    raise PolicyError("Supply as_of when history has recorded times")
                if "recorded_at" not in record:
                    raise PolicyError("A revision requires recorded_at")
                if instant_utc(record["recorded_at"], "recorded_at") > as_of:
                    continue
            selected[name].append(record)
    return selected


def _join(previous: Schedule, current: Schedule, day: date) -> None:
    """A legal weekly template can still conflict with the previous overnight shift."""
    pairs = [(previous.week, current.week)]
    for name, after in current.resources:
        before = dict(previous.resources)[name]
        if before is not None or after is not None:
            pairs.append((before or previous.week, after or current.week))
    for before, after in pairs:
        prior = before.weekly[(day - DAY).weekday()]
        later = after.weekly[day.weekday()]
        if prior and later:
            start, end = prior[-1]
            if end < start and later[0][0] < end:
                raise PolicyError(f"Overnight shift overlaps revision on {day}")


@dataclass(frozen=True, slots=True)
class Revision:
    effective: date
    recorded: datetime
    schedule: Schedule


def revisions_for(base: Schedule, records: list[dict]) -> tuple[Revision, ...]:
    """Most recent recording wins for each effective start, then apply in date order."""
    chosen = {}
    identities = set()
    for record in records:
        fields(
            record,
            {"effective_from", "recorded_at", "version", "weekly"},
            {"closed_dates", "cutoff", "resources"},
            "revision",
        )
        day = day_value(record["effective_from"])
        when = instant_utc(record["recorded_at"], "recorded_at")
        if (day, when) in identities:
            raise PolicyError("Duplicate effective_from and recorded_at")
        identities.add((day, when))
        schedule = Schedule.parse(record)
        if dict(schedule.resources).keys() != dict(base.resources).keys():
            raise PolicyError("Keep the same named resources in each complete schedule")
        if day not in chosen or when > chosen[day].recorded:
            chosen[day] = Revision(day, when, schedule)
    ordered = tuple(chosen[day] for day in sorted(chosen))
    previous = base
    for item in ordered:
        _join(previous, item.schedule, item.effective)
        previous = item.schedule
    return ordered
