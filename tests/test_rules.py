import json
import unittest
from datetime import UTC, datetime, timedelta

from plant_calendars import PlantCalendar, PolicyError, SearchExhausted
from plant_calendars.packet import evaluate
from tests.test_contract import ROOT, packet


class CalendarRules(unittest.TestCase):
    def test_all_reference_answers_in_process(self):
        for directory in sorted((ROOT / "examples").iterdir()):
            with self.subTest(case=directory.name):
                case = json.loads((directory / "input.json").read_text(encoding="utf8"))
                answer = ROOT / "expected" / (directory.name + ".json")
                expected = json.loads(answer.read_text(encoding="utf8"))
                self.assertEqual(evaluate(case), expected)

    def test_split_at_boundary_and_move_cutoff(self):
        case = packet()
        policy = case["calendar"]
        cal = PlantCalendar.open(policy)
        start, end, split = case["start"], case["end"], "2026-01-16T16:00"
        whole = cal.staffed_between(start, end)
        a = cal.staffed_between(start, split)
        b = cal.staffed_between(split, end)
        self.assertEqual((a.staffed_minutes, b.staffed_minutes), (30, 60))
        self.assertEqual(a.staffed_minutes + b.staffed_minutes, whole.staffed_minutes)
        original = PlantCalendar.open({**policy, "cutoff": "15:30"})
        moved = PlantCalendar.open({**policy, "cutoff": "15:31"})
        self.assertEqual(original.next_receiving(start).wait_seconds, 5310 * 60)
        self.assertEqual(moved.next_receiving(start).wait_seconds, 0)
        for plan in (moved, original):
            self.assertEqual(plan.staffed_between(start, end).intervals, whole.intervals)

    def test_empty_and_exact_search_horizon(self):
        cal = PlantCalendar.open(packet()["calendar"])
        with self.assertRaises(SearchExhausted):
            cal.next_receiving("2026-01-16T15:00", search_days=3)
        self.assertEqual(
            cal.next_receiving("2026-01-16T15:00", search_days=4).local_time,
            "2026-01-20T08:00-05:00",
        )
        self.assertEqual(cal.staffed_between("2026-01-16T15:00", "2026-01-16T15:00").segments, ())
        with self.assertRaises(ValueError):
            cal.next_receiving("2026-01-16T15:00", search_days=-1)

    def test_elapsed_vs_staffing_at_second_precision(self):
        cal = PlantCalendar.open(packet(11)["calendar"])
        result = cal.staffed_between("2026-01-20T11:59:56", "2026-01-20T13:00:03")
        self.assertEqual(result.elapsed_seconds, 3607)
        self.assertEqual(result.staffed_seconds, 7)
        self.assertEqual([span.seconds for span in result.intervals], [4, 3])
        with self.assertRaises(ValueError):
            _ = result.staffed_minutes

    def test_unsafe_input_never_uses_machine_time(self):
        cal = PlantCalendar.open(packet()["calendar"])
        for value in (
            "2026-01-20",
            "not a date",
            "2026-01-20T00:00-03:70",
            datetime(2026, 1, 20),
            datetime(2026, 1, 20, microsecond=1, tzinfo=UTC),
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                cal.instant(value)
        with self.assertRaises(ValueError):
            cal.staffed_between("2026-01-20T09:00", "2026-01-20T08:00")

    def test_reject_invalid_calendars(self):
        base = packet()["calendar"]
        for change in (
            {"weekly": {"mon": [["08:00", "08:00"]]}},
            {"weekly": {"mon": [["08:00", "16:00"], ["15:00", "17:00"]]}},
            {"weekly": {"sun": [["22:00", "05:00"]], "mon": [["04:00", "09:00"]]}},
            {"weekly": {"monday": []}},
            {"cutoff": "24:00"},
            {"cutof": "15:00"},
            {"zone": "../zone"},
            {"zone": "Atlantis/City"},
            {"closed_dates": ["2026-02-29"]},
        ):
            with self.subTest(change=change), self.assertRaises(PolicyError):
                PlantCalendar.open({**base, **change})

    def test_bad_policy_clock_is_distinct_from_bad_observation(self):
        for date, clock in (("2026-03-08", "02:30"), ("2026-11-01", "01:30")):
            cal = PlantCalendar.open({**packet(7)["calendar"], "cutoff": clock})
            with self.subTest(clock=clock), self.assertRaises(PolicyError):
                cal.next_receiving(date + "T00:00")

    def test_elapsed_conservation_at_transitions(self):
        for n, expected in ((5, 180), (6, 300), (7, 60), (19, 30)):
            case = packet(n)
            cal = PlantCalendar.open(case["calendar"])
            a, b = cal.instant(case["start"]), cal.instant(case["end"])
            for delta in range(0, expected + 1, 7):
                pivot = a + timedelta(minutes=delta)
                with self.subTest(case=n, delta=delta):
                    self.assertEqual(cal.staffed_between(a, pivot).staffed_minutes, delta)
                    self.assertEqual(
                        cal.staffed_between(pivot, b).staffed_minutes, expected - delta
                    )
