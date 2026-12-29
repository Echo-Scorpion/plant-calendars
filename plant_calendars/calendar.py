"""Calendar decisions are made on the UTC timeline."""

import json
from bisect import bisect_right
from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from functools import cached_property
from hashlib import sha256
from itertools import pairwise
from operator import attrgetter

from .clock import PolicyError, SearchExhausted, ZoneRules, instant_utc, seconds
from .history import Revision, canonical, known_policy, revisions_for
from .policy import DAY, Outage, Schedule, Shift, fields, label
from .results import Handoff, Receipt, Segment, Window


@dataclass(frozen=True)
class PlantCalendar:
    rules: ZoneRules
    schedule: Schedule
    plant: str
    outages: tuple[Outage, ...]
    revisions: tuple[Revision, ...]
    as_of: datetime | None
    _policy_json: str = field(repr=False)

    @classmethod
    def open(
        cls,
        policy: dict,
        *,
        zone_rules: ZoneRules | None = None,
        as_of: str | datetime | None = None,
    ) -> "PlantCalendar":
        fields(
            policy,
            {"version", "weekly", "zone"},
            {"closed_dates", "cutoff", "resources", "outages", "plant", "revisions"},
            "calendar",
        )
        if not isinstance(policy.get("zone"), str):
            raise PolicyError("A named plant zone is required")
        rules = zone_rules or ZoneRules.installed(policy["zone"])
        if rules.zone != policy["zone"]:
            raise PolicyError("Archived rules must belong to the policy zone")
        observed = instant_utc(as_of, "as_of") if as_of is not None else None
        policy = known_policy(policy, observed)
        schedule = Schedule.parse(policy)
        plant = label(policy.get("plant", policy["zone"]), "plant")
        outages = tuple(
            Outage.parse(record, rules, schedule) for record in policy.get("outages", [])
        )
        revisions = revisions_for(schedule, policy.get("revisions", []))
        return cls(rules, schedule, plant, outages, revisions, observed, canonical(policy))

    @property
    def policy(self) -> dict:
        """Return a detached copy of the policy visible at the observation time."""
        return json.loads(self._policy_json)

    @cached_property
    def policy_id(self) -> str:
        return sha256(self._policy_json.encode("utf-8")).hexdigest()

    def schedule_on(self, day: date) -> Schedule:
        i = bisect_right(self.revisions, day, key=attrgetter("effective"))
        return self.revisions[i - 1].schedule if i else self.schedule

    def instant(self, value: str | datetime, name: str = "time") -> datetime:
        return self.rules.resolve(value, name)

    def explain(self, window: Window) -> str:
        """Render individual intervals with local offsets and shift ownership."""
        from .packet import _segments
        from .review import describe

        if window.policy_id != self.policy_id or window.zone_digest != self.rules.digest:
            raise ValueError("Window belongs to a different calendar or set of zone rules")
        return describe(_segments(self, window))

    def _day(self, point: datetime) -> date:
        return point.astimezone(self.rules.tz).date()

    def _shifts(self, start: datetime, last: date, end: datetime | None = None) -> Iterator[Shift]:
        """Visit only overnight carry-in and the included local dates."""
        first = self._day(start)
        for day_number in range(-1, (last - first).days + 1):
            owner = first + timedelta(days=day_number)
            yield from self.schedule_on(owner).week.expand(
                owner, self.rules, start, end, carry_only=day_number < 0
            )

    def _blocks(self, start: datetime, end: datetime, resources: tuple[str, ...]):
        """Return disqualifying spans. Multiple reasons may cover the same instant."""
        for outage in self.outages:
            if (
                (outage.resource is None or outage.resource in resources)
                and outage.start < end
                and start < outage.end
            ):
                yield max(start, outage.start), min(end, outage.end), outage.reason
        for name in resources:
            if not self.revisions and dict(self.schedule.resources)[name] is None:
                continue
            first = self._day(start)
            owner = first - DAY
            cursor = start
            while owner <= self._day(end - timedelta(seconds=1)):
                schedule = self.schedule_on(owner)
                template = dict(schedule.resources)[name]
                week = template or schedule.week
                for interval in week.expand(
                    owner, self.rules, start, end, carry_only=owner < first
                ):
                    if interval.end <= start or interval.start >= end:
                        continue
                    if interval.start > cursor:
                        yield cursor, interval.start, f"off_shift ({name})"
                    if template and interval.closed:
                        yield (
                            max(interval.start, start),
                            min(interval.end, end),
                            f"closed_date ({name})",
                        )
                    cursor = max(cursor, interval.end)
                owner += DAY
            if cursor < end:
                yield cursor, end, f"off_shift ({name})"

    def _parts(
        self, shift: Shift, start: datetime, end: datetime, resources: tuple[str, ...]
    ) -> Iterator[Segment]:
        schedule = self.schedule_on(shift.owner)
        cutoff = schedule.cutoff
        limit = self.rules.boundary(shift.owner, cutoff) if cutoff is not None else None
        # Sweep each boundary once. Counts keep overlapping events with identical
        # labels active until their last end, even when another begins there.
        changes = defaultdict(Counter)
        for a, b, reason in self._blocks(start, end, resources):
            changes[a][reason] += 1
            changes[b][reason] -= 1
        if shift.closed:
            changes[start]["closed_date"] += 1
        points = {start, end, *changes}
        if limit is not None and start < limit < end:
            points.add(limit)
        active = Counter()
        for a, b in pairwise(sorted(points)):
            for reason, delta in changes.get(a, {}).items():
                active[reason] += delta
                if not active[reason]:
                    del active[reason]
            yield Segment(
                a,
                b,
                shift.owner,
                schedule.version,
                tuple(sorted(active)),
                limit is not None and a >= limit,
            )

    def staffed_between(
        self, start: str | datetime, end: str | datetime, *, resources=()
    ) -> Window:
        """Intersect shifts with [start, end), ignoring receiving restrictions."""
        resources = self.schedule.select(resources)
        left = self.instant(start, "start")
        right = self.instant(end, "end")
        if right < left:
            raise ValueError("end precedes start on the UTC timeline")
        days = (self._day(right) - self._day(left)).days
        if left == right:
            return Window(left, right, 0, (), self.policy_id, self.rules.digest)
        cursor = left
        parts = []
        for shift in self._shifts(left, self._day(right - timedelta(seconds=1)), right):
            a, b = max(left, shift.start), min(right, shift.end)
            if b <= a:
                continue
            if a < cursor:
                raise PolicyError(f"Overlapping shifts on {shift.owner}")
            if a > cursor:
                parts.append(Segment(cursor, a, None, None, ("off_shift",)))
            parts.extend(self._parts(shift, a, b, resources))
            cursor = b
        if cursor < right:
            parts.append(Segment(cursor, right, None, None, ("off_shift",)))
        return Window(left, right, days, tuple(parts), self.policy_id, self.rules.digest)

    def _receiving_options(self, resources, search_days: int) -> tuple[str, ...]:
        if type(search_days) is not int or not 0 <= search_days <= 3660:
            raise ValueError("search_days must be an integer from 0 to 3660")
        return self.schedule.select(resources)

    def next_receiving(
        self, arrival: str | datetime, *, resources=(), search_days: int = 14
    ) -> Receipt:
        """Search the arrival date, overnight carry-in and N further shift dates."""
        resources = self._receiving_options(resources, search_days)
        left = self.instant(arrival, "start")
        day = self._day(left)
        last = day + timedelta(days=search_days)
        for shift in self._shifts(left, last):
            if shift.end <= left or shift.closed:
                continue
            for part in self._parts(shift, max(shift.start, left), shift.end, resources):
                if part.receivable:
                    return Receipt(
                        part.start,
                        self.rules.local(part.start),
                        seconds(part.start - left),
                        shift.owner,
                        part.version,
                    )
        raise SearchExhausted(f"No receiving opportunity through shift date {last}")

    def transit(self, departure: str | datetime, transit_seconds: int) -> tuple[datetime, datetime]:
        """Return departure and arrival instants, independently of destination staffing."""
        if type(transit_seconds) is not int or transit_seconds < 0:
            raise ValueError("transit_seconds must be a nonnegative integer")
        origin = self.instant(departure, "start")
        return origin, origin + timedelta(seconds=transit_seconds)

    def handoff(
        self,
        departure: str | datetime,
        destination: "PlantCalendar",
        *,
        transit_seconds: int,
        receiving_resources=(),
        search_days: int = 14,
    ) -> Handoff:
        """A confirmed departure travels on the UTC timeline, then meets the destination dock."""
        origin, arrival = self.transit(departure, transit_seconds)
        receipt = destination.next_receiving(
            arrival, resources=receiving_resources, search_days=search_days
        )
        return Handoff(origin, arrival, receipt)
