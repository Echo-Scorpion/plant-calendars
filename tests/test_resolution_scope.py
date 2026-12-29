"""A receipt and its explanation must agree about the relevant boundaries."""

import unittest

from plant_calendars import (
    PlantCalendar,
    PolicyError,
    capture,
    decide,
    evaluate,
    instant_utc,
    replay,
)
from plant_calendars.review import explain
from tests.test_contract import packet


class ResolutionScope(unittest.TestCase):
    def test_no_date_rollover_in_local_or_absolute_input(self):
        cal = PlantCalendar.open({"zone": "UTC", "version": "calendar", "weekly": {}})
        for label in ("2026-01-19T24:00Z", "2026-01-19T24:00:00+00:00", "2026-01-19T23:59:60Z"):
            with self.subTest(label=label):
                with self.assertRaises(ValueError):
                    cal.instant(label)
                with self.assertRaises(ValueError):
                    instant_utc(label, "as_of")
        self.assertEqual(cal.instant("2026-01-20T00:00").day, 20)

    def test_round_trip_subminute_offsets_and_explain_invalid_offsets(self):
        case = packet(45)
        answer = replay(capture(case))
        point = answer["first_usable"]
        self.assertEqual(answer["wait_seconds"], 2)
        self.assertEqual(evaluate({**case, "start": point})["wait_seconds"], 0)
        invalid = decide({**case, "start": "1971-01-01T08:00Z"})
        self.assertEqual(invalid.result["code"], "invalid_offset")
        self.assertIn("1971-01-01T08:00-00:44:30 = 1971-01-01T08:44:30Z", explain(invalid))
        with self.assertRaises(ValueError):
            evaluate({**case, "start": "1971-01-01T08:00-00:43:90"})

    def test_ignore_only_provably_unrelated_shifts_on_the_same_date(self):
        request = packet(44)
        cal = PlantCalendar.open(request["calendar"])
        receipt = cal.next_receiving(request["start"])
        self.assertEqual(receipt.wait_seconds, 1)
        decision = decide(request)
        self.assertEqual(decision.result["first_usable"], receipt.local_time)
        (wait,) = decision.trace["receiving_wait"]
        self.assertEqual((wait["seconds"], wait["exclusions"]), (1, ["off_shift"]))
        with self.assertRaisesRegex(PolicyError, "nonexistent_time"):
            cal.staffed_between("2026-03-08T00:00", "2026-03-08T04:00")
        with self.assertRaisesRegex(PolicyError, "nonexistent_time"):
            cal.next_receiving("2026-03-08T01:00")

    def test_past_ambiguous_resource_shift_does_not_corrupt_a_later_window(self):
        policy = packet(44)["calendar"]
        policy["weekly"] = {"sun": [["00:00", "12:00"]]}
        policy["resources"] = {
            "dock": {"weekly": {"sun": [["01:30", "03:00"], ["08:00", "11:00"]]}}
        }
        cal = PlantCalendar.open(policy)
        a, b = "2026-11-01T07:59:59", "2026-11-01T09:00"
        window = cal.staffed_between(a, b, resources=["dock"])
        self.assertEqual(window.staffed_seconds, 3600)
        self.assertEqual(cal.next_receiving(a, resources=["dock"]).wait_seconds, 1)
        # One possible shift start is inside this window. Do not guess a fold.
        with self.assertRaisesRegex(PolicyError, "ambiguous_time"):
            cal.staffed_between(
                "2026-11-01T01:20-04:00", "2026-11-01T01:40-04:00", resources=["dock"]
            )

    def test_structural_options_cannot_be_hidden_by_a_bad_local_reading(self):
        base = {"calendar": packet(1)["calendar"], "start": "2026-11-01T01:30"}
        handoff = {
            **base,
            "operation": "handoff",
            "destination": packet(1)["calendar"],
            "transit_seconds": 60,
        }
        work = {
            **base,
            "end": "2026-11-01T04:00",
            "operation": "work",
            "work_seconds": 1,
            "resumable": True,
        }
        self.assertEqual(evaluate(handoff)["code"], "ambiguous_time")
        for invalid in (
            {**handoff, "search_days": -1},
            {**handoff, "receiving_resources": ["missing"]},
            {**work, "resumable": 1},
            {**work, "work_seconds": 0},
            {**work, "resources": ["missing"]},
            {**base, "operation": "receiving", "search_days": False},
            {**base, "end": "2026-11-01T04:00", "resources": ["missing"]},
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                evaluate(invalid)

    def test_midnight_itself_can_be_a_repeated_overnight_end(self):
        cal = PlantCalendar.open(
            {"version": "port", "zone": "America/Havana", "weekly": {"sat": [["22:00", "00:00"]]}}
        )
        # In 2024 the second midnight is still ahead of this window in Havana.
        with self.assertRaisesRegex(PolicyError, "ambiguous_time"):
            cal.staffed_between("2024-11-03T00:10-04:00", "2024-11-03T00:20-04:00")
        after = cal.staffed_between("2024-11-03T00:10-05:00", "2024-11-03T00:20-05:00")
        self.assertEqual(after.staffed_seconds, 0)
