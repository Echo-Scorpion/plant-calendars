import copy
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from plant_calendars import ArchiveError, ZoneRules, capture, compare, replay, save_record
from plant_calendars.cli import main
from plant_calendars.history import digest
from tests.test_contract import ROOT, packet


def cli(*args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        status = main([str(a) for a in args])
    return status, out.getvalue(), err.getvalue()


class EvidenceTests(unittest.TestCase):
    def test_read_a_real_prior_engine_handoff_without_reissuing_its_identity(self):
        from demo.scenario import reopen
        from plant_calendars import __version__

        previous = json.loads((ROOT / "demo" / "lake-0.1.0.json").read_bytes())
        original = copy.deepcopy(previous)
        self.assertEqual(
            previous["id"], "e1abf029d54ce417dcf5a006a75a2c3c9c9a2803eac1487df44f6266a2e923f5"
        )
        evidence = previous["calendar_record"]
        self.assertEqual(evidence["engine"], "0.1.0")
        self.assertNotEqual(evidence["engine"], __version__)
        with patch.object(ZoneRules, "installed", side_effect=AssertionError("provider used")):
            self.assertEqual(replay(evidence)["staffed_minutes"], 75)
            self.assertEqual(reopen(previous)["purchasing"]["short"], 2)
        self.assertEqual(previous, original)
        current = capture(evidence["packet"])
        self.assertEqual(current["engine"], __version__)
        self.assertNotEqual(current["id"], evidence["id"])
        self.assertEqual(current["trace"], evidence["trace"])
        self.assertEqual(current["result"], evidence["result"])

    def test_replay_requires_no_current_zone_provider(self):
        original = capture(packet(7))
        with patch.object(ZoneRules, "installed", side_effect=AssertionError("provider used")):
            self.assertEqual(replay(original)["staffed_minutes"], 60)
        self.assertEqual(
            original["trace"]["staffing"][0]["utc"],
            ["2026-11-01T05:30+00:00", "2026-11-01T06:30+00:00"],
        )

    def test_detect_stale_answer_even_with_fresh_checksum(self):
        original = capture(packet())
        original["result"]["staffed_minutes"] = 91
        with self.assertRaisesRegex(ArchiveError, "identity"):
            replay(original)
        original.pop("id")
        original["id"] = digest(original)
        with self.assertRaisesRegex(ArchiveError, "disagrees"):
            replay(original)

    def test_reject_incompatible_or_incomplete_evidence(self):
        original = capture(packet())
        for change in ({"engine": "unknown"}, {"zones": {}}, {"trace": {}}, {"packet": None}):
            damaged = copy.deepcopy(original)
            damaged.update(change)
            damaged.pop("id")
            damaged["id"] = digest(damaged)
            with self.subTest(change=change), self.assertRaises(ArchiveError):
                replay(damaged)

    def test_retry_collision_and_interrupted_save(self):
        record = capture(packet())
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "archive.json")
            with patch("os.link", side_effect=OSError("interrupted")), self.assertRaises(OSError):
                save_record(path, record)
            self.assertEqual(list(path.parent.iterdir()), [])
            save_record(path, record)
            before = path.stat().st_mtime_ns
            save_record(path, record)
            self.assertEqual(path.stat().st_mtime_ns, before)
            with self.assertRaises(ArchiveError):
                save_record(path, capture(packet(12)))
            self.assertEqual(json.loads(path.read_bytes()), record)

    def test_receiving_and_machine_traces_are_distinct(self):
        evidence = capture(packet(23))
        self.assertEqual(evidence["trace"]["receiving_wait"][0]["seconds"], 15 * 60)
        self.assertEqual(evidence["trace"]["receiving_wait"][0]["exclusions"], ["off_shift (dock)"])
        self.assertEqual(sum(s["seconds"] for s in evidence["trace"]["staffing"]), 3600)

    def test_all_packets_round_trip(self):
        for example in sorted((ROOT / "examples").iterdir()):
            with self.subTest(example=example.name):
                case = json.loads((example / "input.json").read_bytes())
                archive = capture(case)
                self.assertEqual(replay(archive), archive["result"])
                self.assertEqual(compare(archive, case)["changed_fields"], [])

    def test_cli_preserves_inputs_and_json_in_explain_mode(self):
        with tempfile.TemporaryDirectory(prefix="review path ") as folder:
            path = Path(folder) / "saved decision.json"
            case = ROOT / "examples" / "01-friday-holiday"
            first = cli(case, "--save", path, "--explain")
            self.assertEqual(first[0], 0, first[2])
            self.assertEqual(json.loads(first[1])["first_usable"], "2026-01-20T08:00-05:00")
            self.assertIn("closed_date", first[2])
            self.assertIn("cutoff", first[2])
            self.assertEqual(cli("--replay", path, "--explain"), first)
            result = cli(ROOT / "examples" / "12-holiday-removed", "--compare", path)
            self.assertEqual(json.loads(result[1])["after"]["staffed_minutes"], 570)
            self.assertEqual(cli(case, "--save", case / "input.json")[0], 2)

    def test_invalid_time_and_structural_errors(self):
        status, out, err = cli(ROOT / "examples" / "08-ambiguous-local", "--explain")
        self.assertEqual(status, 0)
        self.assertEqual(json.loads(out)["code"], "ambiguous_time")
        self.assertIn("01:30-04:00", err)
        self.assertIn("01:30-05:00", err)
        with tempfile.TemporaryDirectory() as folder:
            for value in ('{"a":1,"a":2}', "null", '{"a":NaN}', "broken"):
                path = Path(folder, "input.json")
                path.write_text(value, encoding="utf8")
                status, out, err = cli(folder)
                self.assertNotEqual(status, 0)
                self.assertEqual(out, "")
                self.assertIn("plant-calendars", err)
                self.assertNotIn("Traceback", err)
                self.assertEqual(path.read_text(encoding="utf8"), value)
