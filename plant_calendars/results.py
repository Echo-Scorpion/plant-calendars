"""Immutable decision values. Every interval is half-open and in UTC."""

from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

from .clock import SearchExhausted, seconds


def minutes(duration: int) -> int:
    value, remainder = divmod(duration, 60)
    if remainder:
        raise ValueError("Not an integral number of minutes. Use the seconds property.")
    return value


def validate_work(work_seconds: int, resumable: bool) -> None:
    if type(work_seconds) is not int or work_seconds <= 0 or type(resumable) is not bool:
        raise ValueError("Expected positive integer work_seconds and a Boolean resumable")


@dataclass(frozen=True, slots=True)
class Interval:
    start: datetime
    end: datetime

    def __post_init__(self):
        if any(t.tzinfo is not UTC or t.microsecond for t in (self.start, self.end)):
            raise ValueError("Intervals require UTC instants at whole seconds")
        if self.end <= self.start:
            raise ValueError("Expected a positive interval")

    @property
    def seconds(self) -> int:
        return seconds(self.end - self.start)


@dataclass(frozen=True, slots=True)
class Segment(Interval):
    owner: date | None
    version: str | None
    exclusions: tuple[str, ...] = ()
    past_cutoff: bool = False

    @property
    def staffed(self) -> bool:
        return not self.exclusions

    @property
    def receivable(self) -> bool:
        return self.staffed and not self.past_cutoff


@dataclass(frozen=True, slots=True)
class Window:
    start: datetime
    end: datetime
    calendar_days: int
    segments: tuple[Segment, ...]
    policy_id: str = field(repr=False)
    zone_digest: str = field(repr=False)

    @property
    def elapsed_seconds(self) -> int:
        return seconds(self.end - self.start)

    @property
    def staffed_seconds(self) -> int:
        return sum(part.seconds for part in self.segments if part.staffed)

    @property
    def elapsed_minutes(self) -> int:
        return minutes(self.elapsed_seconds)

    @property
    def staffed_minutes(self) -> int:
        return minutes(self.staffed_seconds)

    @property
    def by_start_date_seconds(self) -> dict[date, int]:
        amounts = Counter()
        for part in self.segments:
            if part.staffed:
                amounts[part.owner] += part.seconds
        return dict(sorted(amounts.items()))

    @property
    def intervals(self) -> tuple[Interval, ...]:
        """Contiguous staff time, even across an internal cutoff or shift change."""
        spans = []
        for part in self.segments:
            if part.staffed:
                first = part.start
                if spans and spans[-1].end == first:
                    first = spans.pop().start
                spans.append(Interval(first, part.end))
        return tuple(spans)

    def consume(self, work_seconds: int, *, resumable: bool) -> tuple[Interval, ...]:
        """Find the earliest fit inside this window. The caller decides interruptibility."""
        validate_work(work_seconds, resumable)
        remaining = work_seconds
        used = []
        for available in self.intervals:
            if not resumable and available.seconds < remaining:
                continue
            take = min(remaining, available.seconds)
            used.append(Interval(available.start, available.start + timedelta(seconds=take)))
            remaining -= take
            if not remaining:
                return tuple(used)
        raise SearchExhausted("Insufficient working time before the supplied end")


@dataclass(frozen=True, slots=True)
class Receipt:
    instant: datetime
    local_time: str
    wait_seconds: int
    owner: date
    version: str


@dataclass(frozen=True, slots=True)
class Handoff:
    departure: datetime
    arrival: datetime
    receipt: Receipt
