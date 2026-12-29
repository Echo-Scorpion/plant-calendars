"""A calendar owner reviews concrete effects before adopting a proposed edit."""

import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from plant_calendars import (
    PlantCalendar,
    PolicyError,
    ZoneRules,
    amend,
    capture,
    evaluate,
    preview,
    save_record,
)
from tests.test_archive import cli
from tests.test_contract import ROOT, packet


class Amendments(unittest.TestCase):
    def test_shared_python_containers_have_the_same_scope_as_json(self):
        hours = {"tue": [["08:00", "09:00"]]}
        shared = []
        base = {
            "zone": "America/New_York",
            "version": "day",
            "weekly": hours,
            "resources": {"line": {"weekly": hours}},
            "closed_dates": shared,
            "outages": shared,
        }
        saved = capture(
            {
                "calendar": base,
                "start": "2026-01-20T08:00",
                "end": "2026-01-20T10:00",
                "resources": ["line"],
            }
        )
        edit = {"weekly": {"tue": [["08:00", "10:00"]]}}
        py_result = preview([saved], base, change=edit)
        json_result = preview([saved], json.loads(json.dumps(base)), change=edit)
        self.assertEqual(py_result["decisions"][0]["after"]["staffed_minutes"], 60)
        self.assertEqual(py_result, json_result)
        self.assertEqual(amend(base, edit)["resources"]["line"]["weekly"], hours)
        event = {
            "kind": "maintenance",
            "reason": "Check",
            "start": "2026-01-20T08:10-05:00",
            "end": "2026-01-20T08:15-05:00",
        }
        self.assertEqual(amend(base, {"outages": [event]})["closed_dates"], [])
        self.assertEqual(shared, [])

    def test_later_revision_must_not_hide_an_invalid_join(self):
        safe = {
            "version": "later",
            "effective_from": "2026-01-17",
            "recorded_at": "2026-02-01T12:00Z",
            "weekly": {"sat": [["08:00", "16:00"]]},
        }
        base = {
            "version": "night",
            "zone": "America/New_York",
            "weekly": {"fri": [["22:00", "06:00"]]},
            "revisions": [safe],
        }
        change = {
            "version": "early",
            "effective_from": "2026-01-17",
            "recorded_at": "2026-01-10T12:00Z",
            "weekly": {"fri": [], "sat": [["04:00", "08:00"]]},
        }
        with self.assertRaisesRegex(PolicyError, "overlaps revision"):
            amend(base, change)

        # The edit is safe at its own recording. A later Saturday recording
        # conflicts, then another one supersedes it. Check the middle interval too.
        unsafe = {**change, "recorded_at": "2026-01-20T12:00Z"}
        base.update(weekly={}, revisions=[safe, unsafe])
        change.update(effective_from="2026-01-16", weekly={"fri": [["22:00", "06:00"]]})
        with self.assertRaisesRegex(PolicyError, "overlaps revision"):
            amend(base, change)

    def test_move_a_line_window_without_altering_a_single_result_field(self):
        from plant_calendars.review import changes

        base = packet(12)["calendar"]
        base["resources"] = {"line": {"weekly": {"tue": [["08:00", "09:00"]]}}}
        request = {
            "calendar": base,
            "start": "2026-01-20T08:00",
            "end": "2026-01-20T10:00",
            "resources": ["line"],
        }
        move = {"resources": {"line": {"weekly": {"tue": [["09:00", "10:00"]]}}}}
        report = preview([capture(request)], base, change=move)
        self.assertEqual(report["outcomes_changed"], 0)
        self.assertEqual(report["availability_changes"], 1)
        (entry,) = report["decisions"]
        self.assertEqual(entry["changed_fields"], [])
        self.assertTrue(entry["availability_changed"])
        self.assertIn("2026-01-20T08:00-05:00 -> 2026-01-20T09:00-05:00", changes(entry))
        self.assertIn("2026-01-20T09:00-05:00 -> 2026-01-20T10:00-05:00", changes(entry))
        self.assertNotIn("Operational result unchanged", changes(entry))

    def test_cutoff_partitions_do_not_count_as_moved_staffing(self):
        base = packet(2)["calendar"]
        report = preview([capture(packet(2))], base, change={"cutoff": "15:01"})
        self.assertEqual(report["outcomes_changed"], 1)
        self.assertEqual(report["availability_changes"], 0)

    def test_one_holiday_edit_with_a_held_out_neighbor(self):
        base = packet(12)["calendar"]
        edit = json.loads((ROOT / "demo/holiday.json").read_bytes())
        revised = amend(base, edit)
        saved = [capture({**packet(n), "calendar": base}) for n in (12, 2)]
        before = copy.deepcopy((base, edit, saved))
        with patch.object(ZoneRules, "installed", side_effect=AssertionError("live provider")):
            report = preview(saved, base, change=edit)
        self.assertEqual((base, edit, saved), before)
        self.assertEqual((report["reviewed"], report["outcomes_changed"]), (2, 1))
        holiday, neighbor = report["decisions"]
        self.assertEqual(holiday["before"]["staffed_minutes"], 570)
        self.assertEqual(holiday["after"]["staffed_minutes"], 90)
        self.assertEqual(holiday["after"]["first_usable"], "2026-01-20T08:00-05:00")
        self.assertEqual(holiday["before_trace"], saved[0]["trace"])
        self.assertEqual(
            holiday["after_trace"], capture({**packet(12), "calendar": revised})["trace"]
        )
        self.assertEqual(neighbor["changed_fields"], ["version"])
        self.assertEqual(neighbor["before"]["staffed_minutes"], 60)
        self.assertEqual(amend(revised, {"version": "plant-2", "reopen": ["2026-01-19"]}), base)
        revised["weekly"]["mon"].clear()
        self.assertEqual((base, edit, saved), before)

    def test_overnight_replaces_a_weekday_and_retains_the_others(self):
        base = packet(12)["calendar"]
        change = {"weekly": {"fri": [["22:00", "06:00"]]}, "close": ["2026-01-17"], "cutoff": None}
        edited = amend(base, change)
        change["weekly"]["fri"].clear()
        cal = PlantCalendar.open(edited)
        self.assertEqual(
            cal.staffed_between("2026-01-16T08:00", "2026-01-16T16:00").staffed_minutes, 0
        )
        self.assertEqual(
            cal.staffed_between("2026-01-17T01:00", "2026-01-17T07:00").staffed_minutes, 300
        )
        self.assertEqual(cal.next_receiving("2026-01-17T01:00").wait_seconds, 0)
        self.assertEqual(edited["weekly"]["mon"], base["weekly"]["mon"])

    def test_resource_edit_is_scoped_and_an_outage_does_not_replace_prior_entries(self):
        base = {**packet(12)["calendar"], "resources": {"line": {}, "dock": {}}}
        hours = {"weekly": {"tue": [["08:15", "09:00"]]}}
        p = amend(base, {"resources": {"line": hours}})
        for start, end in (("08:30", "08:40"), ("08:35", "08:45")):
            p = amend(
                p,
                {
                    "outages": [
                        {
                            "kind": "maintenance",
                            "reason": "Guard",
                            "resource": "line",
                            "start": f"2026-01-20T{start}-05:00",
                            "end": f"2026-01-20T{end}-05:00",
                        }
                    ]
                },
            )
        self.assertEqual(len(p["outages"]), 2)
        for resource, expected in (("line", 30), ("dock", 60)):
            cal = PlantCalendar.open(p)
            w = cal.staffed_between("2026-01-20T08:00", "2026-01-20T09:00", resources=[resource])
            self.assertEqual(w.staffed_minutes, expected)

    def test_dated_change_uses_what_was_known_and_keeps_future_revisions(self):
        request = packet(24)
        base = request["calendar"]
        edit = {
            "version": "trial",
            "effective_from": "2026-01-19",
            "recorded_at": "2026-01-20T12:00Z",
            "cutoff": "14:00",
        }
        p = amend(base, edit)
        self.assertEqual(len(p["revisions"]), 2)
        self.assertEqual(p["revisions"][0], base["revisions"][0])
        now = PlantCalendar.open(p, as_of=edit["recorded_at"])
        self.assertEqual(now.next_receiving("2026-01-20T14:00").wait_seconds, 18 * 3600)
        self.assertEqual(evaluate({**request, "calendar": p})["staffed_minutes"], 570)
        self.assertEqual(evaluate({**packet(25), "calendar": p})["staffed_minutes"], 90)
        earlier = capture({**request, "as_of": "2026-01-20T11:59:59Z"})
        before = preview([earlier], base, change=edit)["decisions"][0]
        self.assertEqual(before["original"], before["current"])
        self.assertNotIn("trial", json.dumps(before))
        # A new amendment starts from the visible 14:00 version, not the base 15:00.
        next_edit = {
            **edit,
            "effective_from": "2026-01-20",
            "recorded_at": "2026-01-20T12:01Z",
            "version": "second",
            "close": ["2026-01-22"],
        }
        del next_edit["cutoff"]
        self.assertEqual(amend(p, next_edit)["revisions"][-1]["cutoff"], "14:00")

    def test_mismatched_sources_and_unsafe_or_ambiguous_edits_fail(self):
        base = packet(12)["calendar"]
        for edit in (
            {},
            {"cutof": "13:00"},
            {"weekly": {"mon": [["08:00", "08:00"]]}},
            {"resources": {"unknown": {}}},
            {"close": ["2026-02-29"]},
            {"close": ["2026-01-19"], "reopen": ["2026-01-19"]},
            {"reopen": ["2026-01-19"]},
            {"close": ["2026-01-19", "2026-01-19"]},
            {"weekly": {}},
            {"outages": []},
            {"recorded_at": "2026-01-21T14:00Z", "cutoff": "14:30"},
            {"effective_from": "2026-01-20", "recorded_at": "2026-01-21T14:00Z", "cutoff": "14:30"},
        ):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                amend(base, edit)
        with self.assertRaises(PolicyError):
            amend(packet(24)["calendar"], {"cutoff": None})
        with self.assertRaisesRegex(ValueError, "base"):
            preview([capture(packet(1))], base, change={"cutoff": None})

    def test_cli_prints_both_ledgers_and_leaves_files_untouched(self):
        with tempfile.TemporaryDirectory() as tmp:
            record = Path(tmp, "saved decision.json")
            save_record(record, capture(packet(12)))
            files = [ROOT / "demo/reopen.json", ROOT / "demo/holiday.json", record]
            before = [f.read_bytes() for f in files]
            status, out, err = cli(
                "--preview", files[0], "--change", files[1], "--record", record, "--explain"
            )
            self.assertEqual(status, 0, err)
            self.assertEqual(json.loads(out)["outcomes_changed"], 1)
            self.assertIn("570 staffed", err)
            self.assertIn("90 staffed", err)
            self.assertIn("5,310 min", err)
            self.assertIn("2026-01-19", err)
            self.assertEqual([f.read_bytes() for f in files], before)
