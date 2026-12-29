import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from plant_calendars import capture, compare
from tests.test_archive import cli
from tests.test_contract import ROOT, packet


def display(number):
    case = next((ROOT / "examples").glob(f"{number:02d}-*"))
    status, out, err = cli(case, "--explain")
    if status != 0:
        raise AssertionError(err)
    return json.loads(out), err


class Review(unittest.TestCase):
    def test_offer_both_instants_and_no_imaginary_replacement_for_a_gap(self):
        _, repeated = display(8)
        self.assertIn("2026-11-01T05:30Z", repeated)
        self.assertIn("2026-11-01T06:30Z", repeated)
        _, gap = display(9)
        self.assertIn("nonexistent_time", gap)
        self.assertNotIn("Choose", gap)

    def test_avoid_double_counting_when_the_receiving_wait_is_in_the_window(self):
        _, friday = display(1)
        self.assertEqual(friday.count("closed_date"), 1)
        self.assertIn("480 min", friday)
        self.assertIn("5,310 min", friday)
        self.assertEqual(friday.count("3,840 min"), 1)
        _, different = display(23)
        self.assertIn("Wait before receiving", different)
        self.assertIn("off_shift (dock)", different)
        _, exact = display(34)
        self.assertIn("5 staffed s", exact)
        self.assertIn("12 elapsed s", exact)

    def test_compare_shows_the_consequence_even_when_the_total_is_the_same(self):
        with TemporaryDirectory() as tmp:
            file = Path(tmp) / "old.json"
            self.assertEqual(cli(ROOT / "examples" / "01-friday-holiday", "--save", file)[0], 0)
            status, out, err = cli(
                ROOT / "examples" / "12-holiday-removed", "--compare", file, "--explain"
            )
            self.assertEqual(status, 0, err)
            result = json.loads(out)
            self.assertTrue(result["trace_changed"])
            self.assertIn("staffed_minutes  90 -> 570", err)
            self.assertIn("first_usable  2026-01-20T08:00-05:00 -> 2026-01-19T08:00-05:00", err)
        case = packet(21)
        saved = capture(case)
        event = case["calendar"]["outages"][0]
        event.update(start="2026-01-20T08:15-05:00", end="2026-01-20T08:30-05:00")
        compared = compare(saved, case)
        self.assertEqual(compared["changed_fields"], [])
        self.assertTrue(compared["trace_changed"])
        self.assertTrue(compared["policy_changed"])
        self.assertFalse(compared["request_changed"])

    def test_closed_destination_still_shows_the_confirmed_departure_and_arrival(self):
        result, text = display(38)
        self.assertEqual(result["code"], "search_exhausted")
        self.assertIn("2026-01-20T13:00Z", text)
        self.assertIn("2026-01-20T07:30-06:00", text)
