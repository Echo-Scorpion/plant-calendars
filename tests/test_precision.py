"""Check public operations at non-integral minutes and resource boundaries."""

import json
import unittest

from plant_calendars import PlantCalendar, PolicyError, ZoneRules, capture, evaluate, replay
from tests.test_contract import packet


def short_outage():
    a = "2026-01-20T08:00"
    policy = {
        **packet()["calendar"],
        "outages": [
            {"kind": "emergency", "reason": "Alarm", "start": a + "-05:00", "end": a + ":07-05:00"},
        ],
    }
    return {"calendar": policy, "start": a, "end": a}


class PrecisionTests(unittest.TestCase):
    def test_enforce_the_same_iana_spelling_on_every_os(self):
        self.assertEqual(ZoneRules.installed("America/New_York").zone, "America/New_York")
        self.assertEqual(ZoneRules.installed("UTC").zone, "UTC")
        for key in ("america/new_york", "america/New_York", "America/NEW_YORK", "tzdata.zi"):
            with self.subTest(zone=key), self.assertRaises(PolicyError):
                ZoneRules.installed(key)

    def test_do_not_mix_whole_minute_profile_with_seconds(self):
        item = short_outage()
        with self.assertRaisesRegex(ValueError, "receiving"):
            evaluate(item)
        with self.assertRaisesRegex(ValueError, "intervals"):
            evaluate({**item, "end": "2026-01-20T08:02"})
        with self.assertRaisesRegex(ValueError, "intervals"):
            evaluate({**item, "end": "2026-01-20T08:02:01"})

    def test_measure_work_even_if_the_dock_never_opens(self):
        item = short_outage()
        item["calendar"]["cutoff"] = "00:00"
        item.update(operation="intervals", end="2026-01-20T08:00:12")
        saved = capture(item)
        answer = replay(json.loads(json.dumps(saved)))
        self.assertEqual(answer["elapsed_seconds"], 12)
        self.assertEqual(answer["staffed_seconds"], 5)
        self.assertEqual(
            answer["intervals"], [["2026-01-20T08:00:07-05:00", "2026-01-20T08:00:12-05:00"]]
        )
        self.assertNotIn("first_usable", answer)

    def test_exact_receiving_search_requires_no_work_window(self):
        item = short_outage()
        del item["end"]
        item["operation"] = "receiving"
        response = evaluate(item)
        self.assertEqual(response["first_usable"], "2026-01-20T08:00:07-05:00")
        self.assertEqual(response["wait_seconds"], 7)
        self.assertEqual(evaluate({**item, "start": response["first_usable"]})["wait_seconds"], 0)

    def test_resource_holiday_and_absence_of_a_resource_shift_differ(self):
        item = short_outage()
        item["calendar"].update(
            outages=[],
            resources={
                "line": {
                    "weekly": {"tue": [["08:15", "09:00"]]},
                    "closed_dates": ["2026-01-20"],
                }
            },
        )
        cal = PlantCalendar.open(item["calendar"])
        w = cal.staffed_between(item["start"], "2026-01-20T09:00", resources=["line"])
        self.assertEqual(w.staffed_seconds, 0)
        self.assertEqual(
            [s.exclusions for s in w.segments], [("off_shift (line)",), ("closed_date (line)",)]
        )

    def test_revision_checks_default_resource_hours_against_a_new_template(self):
        policy = {**packet(4)["calendar"], "resources": {"mill": {}}}
        policy["revisions"] = [
            {
                "effective_from": "2026-01-17",
                "recorded_at": "2026-01-01T00:00Z",
                "version": "changed",
                "weekly": {"sat": [["07:00", "14:00"]]},
                "resources": {"mill": {"weekly": {"sat": [["05:00", "12:00"]]}}},
            }
        ]
        with self.assertRaisesRegex(PolicyError, "overlap"):
            PlantCalendar.open(policy, as_of="2026-01-16T12:00Z")
