"""A plant clock with explicit, archivable IANA rules. No local system defaults."""

import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from functools import cached_property, lru_cache
from hashlib import sha256
from importlib.resources import files
from io import BytesIO
from zoneinfo import ZoneInfo


class PolicyError(ValueError):
    """Invalid policy or operation definition, distinct from a bad observation."""


class TimeError(ValueError):
    """A modeled invalid wall reading, with real alternatives for review."""

    def __init__(self, code: str, name: str, value: str, options: tuple[str, ...]):
        self.code = code
        self.field = name
        self.value = value
        self.options = options
        hint = (
            "check the source reading" if not options else "valid readings: " + ", ".join(options)
        )
        super().__init__(f"{name} {value}: {code}. {hint}")


class SearchExhausted(ValueError):
    """No admissible instant inside the requested finite search."""


def seconds(delta: timedelta) -> int:
    if delta.microseconds:
        raise ValueError("Whole seconds required")
    return delta.days * 86400 + delta.seconds


def stamp(value: datetime) -> str:
    return value.isoformat(timespec="seconds" if value.second else "minutes")


# Reject rollover spellings before fromisoformat, whose behavior differs by Python
# release. Historical IANA offsets, like Monrovia's -00:44:30, can include seconds.
_CLOCK = r"(?:[01][0-9]|2[0-3]):[0-5][0-9](?::[0-5][0-9])?"
_STAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T" + _CLOCK + r"(?:Z|[+-]" + _CLOCK + r")?")


def parse_stamp(value: str, name: str, *, require_offset=False) -> datetime:
    if not isinstance(value, str) or not _STAMP.fullmatch(value):
        raise ValueError(f"{name} must be an ISO timestamp at minute or second precision")
    try:
        dt = datetime.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"Invalid {name}: {value}") from exc
    if require_offset and dt.tzinfo is None:
        raise ValueError(f"{name} requires an explicit UTC offset")
    return dt


def instant_utc(value: str | datetime, name: str) -> datetime:
    """Absolute timestamps used for recording times, never interpreted in a plant."""
    if isinstance(value, str):
        return parse_stamp(value, name, require_offset=True).astimezone(UTC)
    if isinstance(value, datetime) and value.tzinfo is UTC and not value.microsecond:
        return value
    raise ValueError(f"{name} requires an aware UTC datetime with whole seconds")


@lru_cache(maxsize=1)
def _zone_names() -> frozenset[str]:
    """Validate spelling independently of a case-insensitive filesystem."""
    index = files("tzdata").joinpath("zones").read_text(encoding="ascii")
    return frozenset(index.splitlines())


@dataclass(frozen=True)
class ZoneRules:
    zone: str
    release: str
    data: bytes = field(repr=False)

    def __post_init__(self):
        if not isinstance(self.data, bytes) or not self.data.startswith(b"TZif"):
            raise PolicyError("Zone rules require immutable TZif bytes")
        if not all(
            isinstance(s, str) and s.strip() and s.isprintable() for s in (self.zone, self.release)
        ):
            raise PolicyError("Zone name and release are required")

    @classmethod
    @lru_cache(maxsize=128)
    def installed(cls, zone: str) -> "ZoneRules":
        """Always read the named Python distribution, even on a Unix host."""
        if not isinstance(zone, str) or not re.fullmatch(
            r"[A-Za-z0-9_+-]+(?:/[A-Za-z0-9_+-]+)*", zone
        ):
            raise PolicyError(f"Invalid zone name: {zone!r}")
        try:
            import tzdata

            if zone not in _zone_names():
                raise PolicyError(f"Unknown IANA zone: {zone}")
            blob = files("tzdata.zoneinfo").joinpath(*zone.split("/")).read_bytes()
        except ModuleNotFoundError as exc:
            raise PolicyError("Install tzdata in this Python environment") from exc
        except OSError as exc:
            raise PolicyError(f"Unknown IANA zone: {zone}") from exc
        return cls(zone, tzdata.IANA_VERSION, blob)

    @cached_property
    def tz(self) -> ZoneInfo:
        return ZoneInfo.from_file(BytesIO(self.data), key=self.zone)

    @cached_property
    def digest(self) -> str:
        return sha256(self.data).hexdigest()

    def resolve(self, value: str | datetime, name: str = "time") -> datetime:
        """Strings are plant readings. UTC datetime values are pre-resolved instants."""
        if isinstance(value, datetime):
            return instant_utc(value, name)
        reading = parse_stamp(value, name)
        wall = reading.replace(tzinfo=None)
        candidates = {}
        for fold in (0, 1):
            point = wall.replace(tzinfo=self.tz, fold=fold).astimezone(UTC)
            restored = point.astimezone(self.tz)
            if restored.replace(tzinfo=None) == wall:
                candidates[point] = restored
        options = tuple(stamp(local) for local in candidates.values())
        if not candidates:
            raise TimeError("nonexistent_time", name, value, options)
        if reading.tzinfo is not None:
            for point, local in candidates.items():
                if reading.utcoffset() == local.utcoffset():
                    return point
            raise TimeError("invalid_offset", name, value, options)
        if len(candidates) > 1:
            raise TimeError("ambiguous_time", name, value, options)
        return next(iter(candidates))

    def boundary(self, day: date, clock: time) -> datetime:
        try:
            return self.resolve(
                datetime.combine(day, clock).isoformat(timespec="minutes"), "boundary"
            )
        except TimeError as exc:
            raise PolicyError(f"Invalid calendar boundary in {self.zone}: {exc}") from exc

    def local(self, point: datetime) -> str:
        return stamp(instant_utc(point, "point").astimezone(self.tz))
