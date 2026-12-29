"""End-to-end checks for the caller-owned evidence, even without today's zone files."""

import json
import unittest
from unittest.mock import patch

from demo import scenario
from plant_calendars import ArchiveError, ZoneRules


class ObservedFacts(unittest.TestCase):
    def test_freeze_filters_future_records_and_reopens_the_exact_handoff(self):
        data = scenario.load()
        planning = scenario.review(data)
        record = json.loads(json.dumps(scenario.freeze(data)))
        self.assertNotIn("09:05", json.dumps(record))
        self.assertNotIn("reopened", json.dumps(record))
        data["calendar"]["closed_dates"].clear()
        data["releases"][0]["quantity"] = 4
        self.assertNotEqual(scenario.review(data), planning)
        with patch.object(ZoneRules, "installed", side_effect=AssertionError("provider used")):
            self.assertEqual(scenario.reopen(record), planning)
        record["inputs"]["required"] = 6
        with self.assertRaises(ArchiveError):
            scenario.reopen(record)

    def test_second_plant_uses_a_different_shift_and_evidence(self):
        data = scenario.load("river")
        record = scenario.freeze(data)
        answer = scenario.reopen(record)
        self.assertEqual(answer["purchasing"]["receipt"], "2026-01-19T07:30-06:00")
        self.assertEqual(answer["inspection_estimate"], "2026-01-19T08:00-06:00")
        self.assertEqual(answer["timer"]["staffed_seconds"], 120 * 60)
        self.assertEqual(answer["timer"]["machine_seconds"], 110 * 60)
        self.assertEqual(answer["timer"]["eligible_wait_seconds"], 4)
        self.assertEqual(answer["confirmed_line_ready"], "2026-01-19T08:20:02-06:00")

    def test_one_of_two_at_wednesday_cutoff_still_open_on_friday(self):
        data = scenario.load()
        data.update(
            start="2026-01-21T15:00-05:00",
            end="2026-01-23T09:00-05:00",
            due_date="2026-01-21",
            forecast_end="2026-01-22T16:00-05:00",
            as_of="2026-01-23T09:00-05:00",
            arrived=1,
            required=2,
            receipt_event={
                "quantity": 1,
                "effective_at": "2026-01-22T08:00-05:00",
                "recorded_at": "2026-01-22T08:02-05:00",
            },
            machine_free="2026-01-22T08:00-05:00",
            kit_checked="2026-01-22T08:30-05:00",
            releases=[
                {
                    "quantity": 1,
                    "effective_at": "2026-01-22T08:31-05:00",
                    "recorded_at": "2026-01-22T08:45-05:00",
                }
            ],
        )
        record = scenario.freeze(data)
        result = scenario.reopen(record)
        self.assertEqual(result["purchasing"]["receipt"], "2026-01-22T08:00-05:00")
        self.assertEqual(result["inspection_estimate"], "2026-01-22T08:30-05:00")
        self.assertEqual(result["purchasing"]["short"], 1)
        self.assertIsNone(result["confirmed_line_ready"])
        data["calendar"]["revisions"][0]["cutoff"] = "15:01"
        self.assertEqual(scenario.review(data)["purchasing"]["receipt"], data["start"])
        self.assertEqual(scenario.reopen(record), result)

    def test_receiving_opportunity_does_not_prove_a_recorded_receipt(self):
        data = scenario.load()
        data.update(required=6)
        data["receipt_event"] = {
            "quantity": 10,
            "effective_at": "2026-01-20T08:00-05:00",
            "recorded_at": "2026-01-20T09:02-05:00",
        }
        saved = scenario.freeze(data)
        original = scenario.reopen(saved)
        self.assertNotIn("09:02", json.dumps(saved))
        self.assertEqual(original["purchasing"]["cleared"], 6)
        self.assertEqual(original["purchasing"]["received"], 0)
        self.assertEqual(original["purchasing"]["short"], 6)
        self.assertIsNone(original["confirmed_line_ready"])
        data["as_of"] = "2026-01-20T09:02-05:00"
        updated = scenario.review(data)
        self.assertEqual(updated["purchasing"]["received"], 10)
        self.assertEqual(updated["purchasing"]["short"], 0)
        self.assertEqual(updated["confirmed_line_ready"], "2026-01-20T08:45:02-05:00")

    def test_do_not_claim_release_of_unreceived_pieces(self):
        data = scenario.load()
        data["receipt_event"] = {
            "quantity": 5,
            "effective_at": "2026-01-20T08:00-05:00",
            "recorded_at": "2026-01-20T08:02-05:00",
        }
        with self.assertRaisesRegex(ValueError, "receipt"):
            scenario.review(data)
        data["receipt_event"]["quantity"] = 11
        with self.assertRaisesRegex(ValueError, "delivery"):
            scenario.review(data)

    def test_a_future_kit_observation_is_not_a_recorded_fact(self):
        data = scenario.load()
        data["kit_checked"] = "2026-01-20T10:00-05:00"
        with self.assertRaisesRegex(ValueError, "observation"):
            scenario.review(data)
