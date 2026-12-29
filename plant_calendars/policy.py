"""Validate a calendar before interpreting any plant readings."""

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from .clock import PolicyError, ZoneRules, parse_stamp

WEEK = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
DAY = timedelta(days=1)


def fields(value: dict, required: set[str], optional: set[str], context: str) -> None:
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        raise PolicyError(f"{context} must be an object with string keys")
    missing = required - value.keys()
    extra = value.keys() - (required | optional)
    if missing or extra:
        raise PolicyError(f"{context}: missing {sorted(missing)}, unexpected {sorted(extra)}")


def label(value: str, name: str) -> str:
    if not isinstance(value, str) or not value.strip() or not value.isprintable():
        raise PolicyError(f"{name} must be nonblank printable text")
    return value


def day_value(value: str) -> date:
    try:
        day = date.fromisoformat(value)
        if day.isoformat() == value:
            return day
    except (ValueError, TypeError):
        pass
    raise PolicyError(f"Expected YYYY-MM-DD, got {value!r}")


def clock_value(value: str) -> time:
    if isinstance(value, str) and re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value):
        return time.fromisoformat(value)
    raise PolicyError(f"Expected HH:MM, got {value!r}")


@dataclass(frozen=True, slots=True)
class Shift:
    owner: date
    start: datetime
    end: datetime
    closed: bool


@dataclass(frozen=True, slots=True)
class Week:
    weekly: tuple[tuple[tuple[time, time], ...], ...]
    closed_dates: frozenset[date]

    @classmethod
    def parse(cls, value: dict) -> "Week":
        weekly = value["weekly"]
        fields(weekly, set(), set(WEEK), "weekly")
        week = []
        spans = []
        for index, weekday in enumerate(WEEK):
            daily = weekly.get(weekday, [])
            if not isinstance(daily, list):
                raise PolicyError(f"Expected a shift list for {weekday}")
            pairs = []
            for pair in daily:
                if not isinstance(pair, list) or len(pair) != 2:
                    raise PolicyError(f"Expected a pair of shift clocks for {weekday}")
                start, end = map(clock_value, pair)
                if start == end:
                    raise PolicyError(f"Equal shift clocks on {weekday}")
                pairs.append((start, end))
                lo = index * 1440 + start.hour * 60 + start.minute
                hi = (index + (end < start)) * 1440 + end.hour * 60 + end.minute
                spans.append((lo, hi))
            week.append(tuple(sorted(pairs)))
        spans.sort()
        for pos, (_, end) in enumerate(spans):
            next_start = spans[(pos + 1) % len(spans)][0]
            if pos + 1 == len(spans):
                next_start += 7 * 1440
            if end > next_start:
                raise PolicyError("Weekly shifts overlap, including overnight carry-in")
        closed = value.get("closed_dates", [])
        if not isinstance(closed, list):
            raise PolicyError("closed_dates must be an array")
        dates = frozenset(map(day_value, closed))
        if len(dates) != len(closed):
            raise PolicyError("Duplicate closed date")
        return cls(tuple(week), dates)

    def expand(
        self,
        owner: date,
        rules: ZoneRules,
        lower: datetime,
        upper: datetime | None,
        *,
        carry_only=False,
    ):
        for start, end in self.weekly[owner.weekday()]:
            if carry_only and end >= start:
                continue
            close_date = owner + DAY if end < start else owner
            try:
                left = rules.boundary(owner, start)
                right = rules.boundary(close_date, end)
            except PolicyError:
                # Both folds bound even a gap. These projections are only a proof
                # of disjointness, never a choice of instant for an invalid label.
                def bounds(day, clock):
                    label = datetime.combine(day, clock)
                    return (label.replace(tzinfo=rules.tz, fold=f).astimezone(UTC) for f in (0, 1))

                if max(bounds(close_date, end)) <= lower:
                    continue
                if upper is not None and min(bounds(owner, start)) >= upper:
                    continue
                raise
            if right <= left:
                raise PolicyError(f"Nonpositive shift on {owner}")
            yield Shift(owner, left, right, owner in self.closed_dates)


@dataclass(frozen=True, slots=True)
class Schedule:
    version: str
    week: Week
    cutoff: time | None
    resources: tuple[tuple[str, Week | None], ...]

    def select(self, names) -> tuple[str, ...]:
        if not isinstance(names, (list, tuple)):
            raise PolicyError("Expected a list of resource names")
        available = dict(self.resources)
        for name in names:
            if label(name, "resource") not in available:
                raise PolicyError(f"Unknown resource: {name}")
        if len(set(names)) != len(names):
            raise PolicyError("Duplicate resource selection")
        return tuple(sorted(names))

    @classmethod
    def parse(cls, policy: dict) -> "Schedule":
        resources = policy.get("resources", {})
        if not isinstance(resources, dict):
            raise PolicyError("resources must be an object")
        named = []
        for name, spec in resources.items():
            label(name, "resource")
            if spec == {}:
                named.append((name, None))
            else:
                fields(spec, {"weekly"}, {"closed_dates"}, name)
                named.append((name, Week.parse(spec)))
        cutoff = policy.get("cutoff")
        return cls(
            label(policy["version"], "version"),
            Week.parse(policy),
            None if cutoff is None else clock_value(cutoff),
            tuple(sorted(named)),
        )


@dataclass(frozen=True, slots=True)
class Outage:
    start: datetime
    end: datetime
    resource: str | None
    reason: str

    @classmethod
    def parse(cls, record: dict, rules: ZoneRules, schedule: Schedule) -> "Outage":
        fields(record, {"kind", "start", "end", "reason"}, {"resource", "recorded_at"}, "outage")
        if record["kind"] not in ("maintenance", "emergency"):
            raise PolicyError("An outage must be maintenance or emergency")
        scope = record.get("resource")
        if scope is not None:
            schedule.select([scope])
        try:
            for key in ("start", "end"):
                parse_stamp(record[key], key, require_offset=True)
            a = rules.resolve(record["start"], "outage start")
            b = rules.resolve(record["end"], "outage end")
        except ValueError as exc:
            raise PolicyError(f"Invalid outage: {exc}") from exc
        if b <= a:
            raise PolicyError("An outage requires a positive duration")
        reason = label(record["reason"], "outage reason")
        return cls(a, b, scope, f"{record['kind']} ({scope or 'plant'}): {reason}")
