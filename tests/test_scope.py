"""An unrelated day or information learned later must not change a scoped decision."""

import unittest
from dataclasses import replace

from plant_calendars import PlantCalendar, PolicyError, ZoneRules, capture
from tests.test_contract import packet


class Scope(unittest.TestCase):
    def test_do_not_render_a_window_against_another_calendar(self):
        request = packet()
        cal = PlantCalendar.open(request["calendar"])
        window = cal.staffed_between(request["start"], request["end"])
        same = PlantCalendar.open(request["calendar"])
        self.assertEqual(cal.explain(window), same.explain(window))
        with self.assertRaisesRegex(ValueError, "different calendar"):
            PlantCalendar.open(packet(12)["calendar"]).explain(window)

    def test_archived_zone_bytes_must_be_immutable(self):
        rules = ZoneRules.installed("America/New_York")
        with self.assertRaises(PolicyError):
            replace(rules, data=bytearray(rules.data))

    def test_no_evidence_of_calendar_entries_not_yet_known(self):
        scheduled = packet(24)
        initial = packet(24)
        del initial["calendar"]["revisions"]
        initial["calendar"]["outages"] = []
        scheduled["calendar"]["outages"] = [
            {
                "recorded_at": "2026-01-30T01:00Z",
                "kind": "emergency",
                "reason": "Later event",
                "start": "2026-01-28T08:30-05:00",
                "end": "2026-01-28T08:40-05:00",
            }
        ]
        self.assertEqual(capture(scheduled), capture(initial))

    def test_skip_invalid_clock_on_an_unrelated_shift_date(self):
        policy = packet()["calendar"]
        policy["weekly"]["sun"] = [["02:30", "03:30"]]
        policy["resources"] = {"dock": {"weekly": policy["weekly"]}}
        cal = PlantCalendar.open(policy)
        before = cal.staffed_between("2026-03-07T22:00", "2026-03-08T00:00")
        self.assertEqual(before.staffed_minutes, 0)
        after = cal.staffed_between("2026-03-09T08:00", "2026-03-09T09:00", resources=["dock"])
        self.assertEqual(after.staffed_minutes, 60)
        self.assertEqual(cal.next_receiving("2026-03-09T08:00", resources=["dock"]).wait_seconds, 0)
        with self.assertRaisesRegex(PolicyError, "nonexistent"):
            cal.staffed_between("2026-03-08T00:00", "2026-03-08T04:00")

    def test_do_check_overnight_carry_and_its_original_revision(self):
        base = packet(4)["calendar"]
        base["revisions"] = [
            {
                "version": "Saturday day",
                "recorded_at": "2026-01-01T00:00Z",
                "effective_from": "2026-01-17",
                "weekly": {"sat": [["06:00", "12:00"]]},
            }
        ]
        cal = PlantCalendar.open(base, as_of="2026-01-02T01:00Z")
        window = cal.staffed_between("2026-01-17T05:30", "2026-01-17T06:30")
        self.assertEqual(
            [(s.version, s.seconds) for s in window.segments],
            [("night", 1800), ("Saturday day", 1800)],
        )
        self.assertEqual(len(window.intervals), 1)
