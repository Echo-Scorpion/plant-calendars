"""Bounded deterministic cross-checks against structurally different oracles."""

import random
import unittest
from datetime import UTC, datetime, timedelta
from importlib.resources import files
from zoneinfo import ZoneInfo

from plant_calendars import PlantCalendar, SearchExhausted, evaluate
from tests.minute_reference import reference


class DifferentClocks(unittest.TestCase):
    def test_twin_reasons_end_independently_at_a_touching_boundary(self):
        outages = [
            {
                "kind": "emergency",
                "reason": "Power",
                "start": f"2026-01-20T08:{a}Z",
                "end": f"2026-01-20T08:{b}Z",
            }
            for a, b in [("00", "25"), ("20", "30"), ("30", "45")]
        ]
        policy = {
            "version": "day",
            "zone": "UTC",
            "weekly": {"tue": [["08:00", "09:00"]]},
            "outages": outages,
        }
        cal = PlantCalendar.open(policy)
        window = cal.staffed_between("2026-01-20T08:00", "2026-01-20T09:00")
        self.assertEqual(window.staffed_minutes, 15)
        self.assertEqual(cal.next_receiving(window.start).wait_seconds, 45 * 60)
        self.assertTrue(
            all(s.exclusions == ("emergency (plant): Power",) for s in window.segments[:-1])
        )

    def test_instant_membership_agrees_with_interval_expansion(self):
        # Anchors bracket both US transitions, a half-hour shift and 45-minute zone offsets.
        seeds = [
            ("America/New_York", "2026-03-08T07:00Z"),
            ("America/New_York", "2026-11-01T06:00Z"),
            ("America/Chicago", "2026-11-01T07:00Z"),
            ("Australia/Lord_Howe", "2026-04-04T15:00Z"),
            ("Australia/Lord_Howe", "2026-10-03T15:30Z"),
            ("Pacific/Chatham", "2026-04-04T14:00Z"),
            ("Asia/Kathmandu", "2026-01-20T02:15Z"),
            ("UTC", "2026-01-20T15:00Z"),
        ]
        rng = random.Random(70301)
        for key, anchor in seeds:
            with files("tzdata.zoneinfo").joinpath(*key.split("/")).open("rb") as tzif:
                zone = ZoneInfo.from_file(tzif)
            for i in range(16):
                start = datetime.fromisoformat(anchor) - timedelta(minutes=rng.randrange(241))
                end = start + timedelta(minutes=rng.randrange(961))
                hours = (
                    [["00:00", "05:30"], ["08:00", "12:00"], ["12:30", "17:30"]]
                    if i % 2
                    else [["08:00", "15:30"], ["22:00", "06:00"]]
                )
                closed = [start.astimezone(zone).date().isoformat()] if i % 3 == 0 else []
                packet = {
                    "calendar": {
                        "version": "differential",
                        "zone": key,
                        "closed_dates": closed,
                        "weekly": dict.fromkeys(
                            ["mon", "tue", "wed", "thu", "fri", "sat", "sun"], hours
                        ),
                        "cutoff": (None, "10:45", "15:00", "23:15")[i // 4],
                    },
                    "start": start.astimezone(zone).isoformat(timespec="minutes"),
                    "end": end.astimezone(zone).isoformat(timespec="minutes"),
                }
                with self.subTest(zone=key, n=i, start=packet["start"]):
                    self.assertEqual(evaluate(packet), reference(packet))

    def test_overlap_counted_once_against_a_set_of_individual_seconds(self):
        rng = random.Random(70302)
        origin = datetime(2026, 1, 20, 8, tzinfo=UTC)

        def point(delta):
            return origin + timedelta(seconds=delta)

        for iteration in range(30):
            available = set(range(120))
            outages = []
            for n in range(9):
                a = rng.randrange(-15, 120)
                b = a + rng.randrange(1, 50)
                name = [None, "line", "jig", "other"][n % 4]
                outages.append(
                    {
                        "kind": "emergency" if name is None else "maintenance",
                        "reason": f"Event {n}",
                        "resource": name,
                        "start": point(a).isoformat(),
                        "end": point(b).isoformat(),
                    }
                )
                if name != "other":
                    available.difference_update(range(a, b))
            calendar = PlantCalendar.open(
                {
                    "version": "set",
                    "zone": "UTC",
                    "weekly": {"tue": [["08:00", "08:02"]]},
                    "resources": {"line": {}, "jig": {}, "other": {}},
                    "outages": outages,
                }
            )
            args = {"resources": ["jig", "line"]}
            window = calendar.staffed_between(origin, point(120), **args)
            with self.subTest(iteration=iteration):
                self.assertEqual(window.staffed_seconds, len(available))
                self.assertEqual(sum(s.seconds for s in window.segments), 120)
                observed = {
                    n
                    for span in window.intervals
                    for n in range(120)
                    if span.start <= point(n) < span.end
                }
                self.assertEqual(observed, available)
                if available:
                    self.assertEqual(
                        calendar.next_receiving(origin, **args).instant, point(min(available))
                    )
                    used = window.consume(len(available), resumable=True)
                    self.assertEqual(used[-1].end, point(max(available) + 1))
                else:
                    with self.assertRaises(SearchExhausted):
                        calendar.next_receiving(origin, search_days=0, **args)
                with self.assertRaises(SearchExhausted):
                    window.consume(len(available) + 1, resumable=True)
