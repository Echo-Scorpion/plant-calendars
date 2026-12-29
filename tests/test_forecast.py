"""Independent outcomes for the purchasing forecast and production decision."""

import unittest

from demo import scenario


class Forecast(unittest.TestCase):
    def test_a_line_opportunity_never_substitutes_for_clearance(self):
        data = scenario.load()
        result = scenario.review(data)
        self.assertEqual(result["inspection_estimate"], "2026-01-20T08:30-05:00")
        self.assertEqual(result["conditional_line_ready"], "2026-01-20T08:45:02-05:00")
        self.assertIsNone(result["confirmed_line_ready"])
        data["required"] = 11
        self.assertIsNone(scenario.review(data)["conditional_line_ready"])

    def test_cutoff_can_create_a_falsely_early_promise(self):
        data = scenario.load()
        error = scenario.sensitivity(data, "2026-01-20T14:59", "2026-01-20T15:00")
        self.assertTrue(error["crossed_cutoff"])
        self.assertTrue(error["false_early_promise"])
        self.assertEqual(error["predicted_ready"], "2026-01-20T15:29-05:00")
        self.assertEqual(error["revised_ready"], "2026-01-21T08:30-05:00")
        self.assertEqual(error["arrival_error_seconds"], 60)
        self.assertEqual(error["readiness_error_seconds"], 1021 * 60)

    def test_error_can_be_absorbed_by_another_constraint(self):
        data = scenario.load()
        error = scenario.sensitivity(data, "2026-01-20T08:00", "2026-01-20T08:05")
        self.assertEqual(error["receipt_error_seconds"], 300)
        self.assertEqual(error["readiness_error_seconds"], 0)
        self.assertFalse(error["false_early_promise"])
        self.assertFalse(error["crossed_cutoff"])

    def test_forecast_beyond_the_horizon_is_unknown(self):
        data = scenario.load()
        data["forecast_end"] = "2026-01-20T15:45"
        error = scenario.sensitivity(data, "2026-01-20T14:59", "2026-01-20T15:00")
        self.assertIsNone(error["revised_ready"])
        self.assertIsNone(error["readiness_error_seconds"])
        self.assertIsNone(error["false_early_promise"])

    def test_clearance_recording_is_an_absolute_timestamp(self):
        data = scenario.load()
        original = scenario.freeze(data)
        data["releases"][0]["recorded_at"] = "2026-01-20T13:31Z"
        self.assertEqual(scenario.reopen(scenario.freeze(data)), original["decision"])
        data["releases"][0]["recorded_at"] = "2026-01-20T08:31"
        with self.assertRaisesRegex(ValueError, "offset"):
            scenario.review(data)
