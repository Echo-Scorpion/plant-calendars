"""One recurring edit against a prior line closure and a separate receiving dock."""

from copy import deepcopy
import unittest
from unittest.mock import patch

from plant_calendars import amend
from report.impact import review
from report.weekday import review_weekday

from tests.test_contract import packet


def fixture():
    old = packet(36)
    base = old["calendar"]
    base["weekly"]["wed"] = [["08:00", "16:00"]]
    line = base["resources"].pop("line")
    line["weekly"]["wed"] = [["08:20", "08:55"]]
    line["closed_dates"].append("2026-02-03")
    base["resources"] = {"press-2": line, "dock": {}}

    def hour(day, resource="press-2"):
        return {
            "start": day + "T08:00",
            "end": day + "T09:00",
            "resources": [resource],
            "receiving_resources": ["dock"],
        }

    windows = {
        "press": hour("2026-01-27"),
        "shutdown": hour("2026-01-20"),
        "dock": hour("2026-01-27", "dock"),
        "other day": hour("2026-01-28"),
    }
    return base, {"windows": windows, "protect": ["shutdown", "dock", "other day"]}


def available(entry, side):
    return [row["utc"] for row in entry[side + "_trace"]["staffing"] if not row["exclusions"]]


class WeekdayReview(unittest.TestCase):
    def test_move_only_the_requested_slot_and_keep_the_dock_and_closed_date(self):
        base, plan = fixture()
        shifts = [["08:00", "08:45"]]
        prior = deepcopy((base, plan, shifts))
        result = review_weekday(base, plan, "press-2", "tue", shifts)
        self.assertEqual((base, plan, shifts), prior)
        self.assertEqual(result["protected_changes"], [])
        self.assertEqual((result["outcomes_changed"], result["availability_changes"]), (0, 1))
        press, shutdown, dock, wednesday = result["decisions"]
        self.assertEqual(
            available(press, "before"), [["2026-01-27T13:15+00:00", "2026-01-27T14:00+00:00"]]
        )
        self.assertEqual(
            available(press, "after"), [["2026-01-27T13:00+00:00", "2026-01-27T13:45+00:00"]]
        )
        self.assertEqual(
            [r["after"]["staffed_minutes"] for r in (press, shutdown, dock, wednesday)],
            [45, 0, 60, 35],
        )
        self.assertEqual(press["after"]["first_usable"], "2026-01-27T08:00-05:00")

    def test_reuse_keeps_even_unlisted_exceptions_and_does_not_edit_a_shared_template(self):
        base, plan = fixture()
        base["resources"]["other"] = base["resources"]["press-2"]
        for closure in ("2026-02-10", "2026-02-17"):
            base["resources"]["press-2"]["closed_dates"].append(closure)
            before = deepcopy(base)
            with patch("report.weekday.review", wraps=review) as compare:
                review_weekday(base, plan, "press-2", "tue", [])
            expected = deepcopy(base)
            expected["resources"]["press-2"] = deepcopy(expected["resources"]["press-2"])
            expected["resources"]["press-2"]["weekly"]["tue"] = []
            self.assertEqual(amend(base, compare.call_args.args[2]), expected)
            self.assertEqual(base, before)

    def test_shortcut_rejects_a_missing_or_inherited_target_and_dated_policy(self):
        base, plan = fixture()
        shifts = [["08:00", "09:00"]]
        for resource, message in (("unknown", "Unknown resource"), ("dock", "inherits")):
            with self.subTest(resource=resource), self.assertRaisesRegex(ValueError, message):
                review_weekday(base, plan, resource, "tue", shifts)
        base["revisions"] = [
            {
                "version": "next",
                "effective_from": "2026-01-23",
                "recorded_at": "2026-01-24T12:00Z",
                "weekly": base["weekly"],
                "resources": base["resources"],
            }
        ]
        with self.assertRaisesRegex(ValueError, "dated"):
            review_weekday(base, plan, "press-2", "tue", shifts)

    def test_do_not_suggest_success_with_a_dock_only_plan_or_an_invalid_shift(self):
        base, plan = fixture()
        for weekday, shifts in (
            ("tuesday", []),
            ("tue", [["08:00", "08:00"]]),
            ("tue", [["08:00", "09:00"], ["08:50", "09:30"]]),
        ):
            with self.subTest(weekday=weekday, shifts=shifts), self.assertRaises(ValueError):
                review_weekday(base, plan, "press-2", weekday, shifts)
        dock = {"windows": {"dock": plan["windows"]["dock"]}}
        with self.assertRaisesRegex(ValueError, "window"):
            review_weekday(base, dock, "press-2", "tue", [])

    def test_guarding_the_moved_press_flags_the_slot_even_when_the_total_agrees(self):
        base, plan = fixture()
        plan["protect"].append("press")
        moved = review_weekday(base, plan, "press-2", "tue", [["08:00", "08:45"]])
        self.assertEqual(moved["protected_changes"], ["press"])
        same = review_weekday(base, plan, "press-2", "tue", [["08:15", "09:00"]])
        self.assertEqual(same["availability_changes"], 0)
        self.assertEqual(same["protected_changes"], [])
