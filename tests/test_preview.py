"""One proposed calendar, multiple independently recorded decisions."""

import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from plant_calendars import ArchiveError, ZoneRules, capture, preview, save_record
from tests.test_archive import cli
from tests.test_contract import ROOT, packet


class ChangePreview(unittest.TestCase):
    def test_one_policy_two_reviews_without_lookup_or_record_mutation(self):
        old = [capture(packet(n)) for n in (1, 2)]
        copies = copy.deepcopy(old)
        with patch.object(ZoneRules, "installed", side_effect=AssertionError("current rules used")):
            summary = preview(old, packet(12)["calendar"])
        self.assertEqual(old, copies)
        self.assertEqual(summary["reviewed"], 2)
        self.assertEqual(summary["outcomes_changed"], 1)
        movement, same = summary["decisions"]
        self.assertEqual(movement["after"]["staffed_minutes"], 570)
        self.assertEqual(movement["after"]["first_usable"], "2026-01-19T08:00-05:00")
        self.assertEqual(same["changed_fields"], ["version"])
        self.assertFalse(same["zone_rules_changed"])
        self.assertFalse(same["request_changed"])

    def test_corrections_remain_invisible_at_the_old_cutoff(self):
        policy = packet(25)["calendar"]
        prior = [capture(packet(n)) for n in (24, 25)]
        self.assertEqual(preview(prior, policy)["outcomes_changed"], 0)
        removed = {**policy, "revisions": []}
        changes = preview(prior, removed)["decisions"]
        self.assertEqual(changes[0]["changed_fields"], [])
        self.assertEqual(changes[1]["after"]["staffed_minutes"], 570)

    def test_destination_selection_preserves_departure_and_transit(self):
        trip = packet(32)
        amended = copy.deepcopy(trip["destination"])
        amended["weekly"]["tue"] = [["07:15", "12:00"]]
        (diff,) = preview([capture(trip)], amended)["decisions"]
        self.assertEqual(diff["role"], "destination")
        self.assertEqual(diff["before"]["wait_seconds"], 1800)
        self.assertEqual(diff["after"]["wait_seconds"], 0)
        self.assertEqual(diff["before"]["arrival"], diff["after"]["arrival"])

    def test_reject_wrong_plants_duplicates_and_damaged_decisions(self):
        a = capture(packet(32))
        for records, policy in (
            ([], packet()["calendar"]),
            ([a], packet()["calendar"]),
            ([a, a], packet(32)["destination"]),
        ):
            with self.assertRaises(ValueError):
                preview(records, policy)
        a["id"] = "bad"
        with self.assertRaises(ArchiveError):
            preview([a], packet(32)["destination"])

    def test_cli_reviews_both_or_returns_no_partial_summary(self):
        with tempfile.TemporaryDirectory(prefix="record preview ") as folder:
            a, b = (Path(folder, name) for name in ("first.json", "second.json"))
            save_record(a, capture(packet(1)))
            save_record(b, capture(packet(2)))
            args = (
                "--preview",
                ROOT / "demo" / "reopen.json",
                "--record",
                a,
                "--record",
                b,
                "--explain",
            )
            status, out, err = cli(*args)
            self.assertEqual(status, 0, err)
            self.assertEqual(json.loads(out)["outcomes_changed"], 1)
            self.assertIn("staffed_minutes  90 -> 570", err)
            b.write_text("{}", encoding="utf8")
            status, out, _ = cli(*args)
            self.assertNotEqual(status, 0)
            self.assertEqual(out, "")
