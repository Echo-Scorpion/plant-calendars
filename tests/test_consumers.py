import copy
import unittest

from demo import scenario
from demo.purchasing import forecast_error
from plant_calendars import PlantCalendar


class Handoff(unittest.TestCase):
    def test_hold_remains_conditional(self):
        answer = scenario.review(scenario.load())
        self.assertEqual(answer["purchasing"]["receipt"], "2026-01-20T08:00-05:00")
        self.assertTrue(answer["purchasing"]["arrived_on_time"])
        self.assertEqual(answer["purchasing"]["short"], 2)
        self.assertIsNone(answer["confirmed_line_ready"])
        self.assertEqual(answer["inspection_estimate"], "2026-01-20T08:30-05:00")
        self.assertEqual(answer["timer"]["staffed_seconds"], 90 * 60)
        self.assertEqual(answer["timer"]["machine_seconds"], 75 * 60)
        # Two seconds before and two after maintenance, not 904 seconds.
        self.assertEqual(answer["timer"]["eligible_wait_seconds"], 4)

    def test_backdated_clearance_is_new_information(self):
        data = scenario.load()
        original = copy.deepcopy(data)
        first = scenario.review(data)
        updated = scenario.review({**data, "as_of": "2026-01-20T09:05-05:00"})
        self.assertEqual(data, original)
        self.assertEqual(first["purchasing"]["cleared"], 6)
        self.assertEqual(updated["purchasing"]["cleared"], 10)
        self.assertEqual(updated["confirmed_line_ready"], "2026-01-20T08:50-05:00")
        self.assertEqual(scenario.review(original), first)

    def test_restage_policy_changes_no_physical_evidence(self):
        data = scenario.load()
        current = scenario.review({**data, "as_of": "2026-01-21T12:00Z"})
        self.assertEqual(current["purchasing"]["receipt"], "2026-01-19T08:00-05:00")
        self.assertTrue(current["purchasing"]["arrived_on_time"])
        self.assertEqual(current["timer"]["machine_seconds"], 555 * 60)

    def test_both_callers_in_second_zone(self):
        data = scenario.load()
        # These are fictional Chicago-local readings at the same clock labels.
        import json

        west = json.loads(
            json.dumps(data)
            .replace("America/New_York", "America/Chicago")
            .replace("-05:00", "-06:00")
        )
        west["calendar"]["plant"] = "River"
        answer = scenario.review(west)
        self.assertEqual(answer["purchasing"]["receipt"], "2026-01-20T08:00-06:00")
        self.assertEqual(answer["timer"]["eligible_wait_seconds"], 4)
        self.assertEqual(answer["timer"]["machine_seconds"], 75 * 60)
        self.assertIsNone(answer["confirmed_line_ready"])

    def test_cutoff_discontinuity(self):
        data = scenario.load()
        cal = PlantCalendar.open(data["calendar"], as_of=data["as_of"])
        error = forecast_error(cal, "2026-01-20T14:59", "2026-01-20T15:00")
        self.assertEqual(
            error,
            {
                "arrival_error_seconds": 60,
                "receipt_error_seconds": 1021 * 60,
                "receiving_day_changed": True,
                "false_immediate_receipt": True,
            },
        )

    def test_no_advance_clearance_or_double_release(self):
        data = scenario.load()
        data["releases"][0]["quantity"] = 11
        with self.assertRaisesRegex(ValueError, "exceeds"):
            scenario.review(data)
        data["releases"][0].update(quantity=6, effective_at="2026-01-20T08:32-05:00")
        with self.assertRaisesRegex(ValueError, "recording"):
            scenario.review(data)
