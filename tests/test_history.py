"""Corrections must never become evidence of what the planner knew earlier."""

import copy
import unittest

from plant_calendars import PlantCalendar, PolicyError
from tests.test_contract import packet


class History(unittest.TestCase):
    def test_no_implicit_now_or_duplicate_knowledge(self):
        history = packet(25)
        with self.assertRaises(PolicyError):
            PlantCalendar.open(history["calendar"])
        records = history["calendar"]["revisions"]
        records.append({**records[0], "recorded_at": "2026-01-21T07:00-05:00"})
        with self.assertRaisesRegex(PolicyError, "Duplicate"):
            PlantCalendar.open(history["calendar"], as_of=history["as_of"])

    def test_most_recent_known_correction_wins_in_any_order(self):
        policy = packet(25)["calendar"]
        original = policy["revisions"][0]
        new = {
            **original,
            "version": "reopened",
            "closed_dates": [],
            "recorded_at": "2026-01-22T10:00Z",
        }
        policy["revisions"].insert(0, new)
        for as_of, hours, version in (
            ("2026-01-21T11:59Z", 8, "east-day"),
            ("2026-01-21T12:00Z", 0, "holiday-fix"),
            ("2026-01-22T10:00Z", 8, "reopened"),
        ):
            with self.subTest(as_of=as_of):
                cal = PlantCalendar.open(policy, as_of=as_of)
                window = cal.staffed_between("2026-01-19T08:00", "2026-01-19T16:00")
                self.assertEqual(window.staffed_minutes, hours * 60)
                self.assertEqual(window.segments[0].version, version)

    def test_immutable_policy_and_reused_label(self):
        item = packet()
        a = PlantCalendar.open(item["calendar"])
        b = PlantCalendar.open(packet(2)["calendar"])
        self.assertEqual(a.schedule.version, b.schedule.version)
        self.assertNotEqual(a.policy_id, b.policy_id)
        before = a.policy_id
        item["calendar"]["closed_dates"].clear()
        a.policy["weekly"].clear()
        self.assertEqual(a.policy_id, before)
        self.assertEqual(a.staffed_between(item["start"], item["end"]).staffed_minutes, 90)

    def test_outage_is_unknown_until_recorded(self):
        data = packet(27)
        before = PlantCalendar.open(data["calendar"], as_of="2026-01-20T13:19:59Z")
        self.assertEqual(before.policy["outages"], [])
        self.assertEqual(before.staffed_between(data["start"], data["end"]).staffed_minutes, 60)

    def test_overnight_cannot_overlap_next_revision(self):
        policy = copy.deepcopy(packet(4)["calendar"])
        policy["revisions"] = [
            {
                "recorded_at": "2026-01-08T12:00Z",
                "effective_from": "2026-01-17",
                "version": "day",
                "weekly": {"sat": [["05:00", "14:00"]]},
            }
        ]
        with self.assertRaisesRegex(PolicyError, "overlap"):
            PlantCalendar.open(policy, as_of="2026-01-15T12:00Z")


class HistoricalEvidence(unittest.TestCase):
    def test_frozen_and_current_interpretations_survive_together(self):
        from plant_calendars import capture, compare, replay

        saved = capture(packet(24))
        self.assertEqual(saved["packet"]["calendar"]["revisions"], [])
        changed = compare(saved, packet(25))
        self.assertEqual(changed["before"]["staffed_minutes"], 570)
        self.assertEqual(changed["after"]["staffed_minutes"], 90)
        self.assertEqual(replay(saved)["first_usable"], "2026-01-19T08:00-05:00")
        self.assertIn("staffed_minutes", changed["changed_fields"])
        self.assertEqual(saved["result"], replay(saved))
