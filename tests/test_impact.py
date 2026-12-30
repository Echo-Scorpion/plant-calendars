"""One recurring review over a shared plant policy, including protected timings."""

import contextlib
import io
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from plant_calendars import capture

from report.impact import main, review, summary
from tests.test_contract import ROOT


def run(*args):
    output, errors = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
        status = main([str(arg) for arg in args])
    return status, output.getvalue(), errors.getvalue()


class ImpactReview(unittest.TestCase):
    def test_worked_edit_preserves_a_prior_exception_and_moves_only_the_line(self):
        guide = (ROOT / "report/README.md").read_text(encoding="utf-8")
        section = guide.split("### Keep an existing line closure", 1)[1]
        code = re.search(r"```python\n(.*?)```", section, flags=re.S)
        self.assertIsNotNone(code)
        scope = {}
        with contextlib.chdir(ROOT):
            exec(compile(code.group(1), "report/README.md", "exec"), scope)
        self.assertEqual(scope["lost"]["protected_changes"], ["shutdown"])
        self.assertEqual(scope["lost"]["decisions"][1]["after"]["staffed_minutes"], 45)
        kept = scope["kept"]
        self.assertEqual(kept["protected_changes"], [])
        self.assertEqual((kept["outcomes_changed"], kept["availability_changes"]), (0, 1))
        line, shutdown, dock = kept["decisions"]
        self.assertTrue(line["availability_changed"])
        self.assertEqual(
            [entry["after"]["staffed_minutes"] for entry in (line, shutdown, dock)], [45, 0, 60]
        )
        self.assertIn("before 2026-01-27T08:15-05:00 -> 2026-01-27T09:00-05:00", summary(kept))
        self.assertIn("after 2026-01-27T08:00-05:00 -> 2026-01-27T08:45-05:00", summary(kept))

    def test_two_callers_share_one_request_and_guard_it_by_either_name(self):
        demo = ROOT / "demo"
        base = json.loads((demo / "reopen.json").read_bytes())
        work = json.loads((demo / "windows.json").read_bytes())["windows"]["shipment"]
        change = {"close": ["2026-01-19"]}
        plan = {
            "windows": {"purchasing": work, "production": dict(reversed(list(work.items())))},
            "protect": ["production"],
        }
        with patch("report.impact.capture", wraps=capture) as measure:
            report = review(base, plan, change)
        self.assertEqual(measure.call_count, 1)
        self.assertEqual(report["reviewed"], 1)
        self.assertEqual(report["outcomes_changed"], 1)
        self.assertEqual(report["protected_changes"], ["production"])
        self.assertEqual(report["decisions"][0]["names"], ["purchasing", "production"])
        display = summary(report)
        self.assertEqual(display.count("staffed 570 -> 90 min"), 1)
        self.assertIn("purchasing", display)
        self.assertIn("production", display)

    def test_close_monday_once_and_keep_the_adjacent_cutoff(self):
        paths = [ROOT / "demo" / name for name in ("reopen.json", "windows.json", "holiday.json")]
        originals = [path.read_bytes() for path in paths]
        status, out, error = run(*paths)
        self.assertEqual((status, error), (0, ""))
        self.assertIn("staffed 570 -> 90 min", out)
        self.assertIn("wait 3870 -> 5310 min", out)
        self.assertIn("2026-01-19T08:00-05:00 -> 2026-01-20T08:00-05:00", out)
        self.assertIn("cutoff [protected, unchanged]", out)
        self.assertLessEqual(max(map(len, out.splitlines())), 80)
        status, out, error = run(*paths, "--json")
        self.assertEqual((status, error), (0, ""))
        result = json.loads(out)
        self.assertEqual(result["protected_changes"], [])
        changed, stable = result["decisions"]
        self.assertEqual([changed["names"], stable["names"]], [["shipment"], ["cutoff"]])
        self.assertEqual(
            changed["after"]["by_start_date"], [["2026-01-16", 30], ["2026-01-20", 60]]
        )
        self.assertEqual(stable["after"]["first_usable"], "2026-01-21T08:00-05:00")
        self.assertTrue(changed["before_trace"]["staffing"])
        self.assertTrue(changed["after_trace"]["receiving_wait"])
        self.assertEqual(originals, [path.read_bytes() for path in paths])

    def test_guard_fails_on_a_moved_slot_even_with_unchanged_minutes_and_receipt(self):
        base = json.loads((ROOT / "demo/reopen.json").read_bytes())
        base["resources"] = {"line": {"weekly": {"tue": [["08:00", "09:00"]]}}}
        plan = {
            "windows": {
                "press": {
                    "start": "2026-01-20T08:00",
                    "end": "2026-01-20T10:00",
                    "resources": ["line"],
                }
            },
            "protect": ["press"],
        }
        shift = {"resources": {"line": {"weekly": {"tue": [["09:00", "10:00"]]}}}}
        with tempfile.TemporaryDirectory() as folder:
            files = [Path(folder) / f"part {n}.json" for n in range(3)]
            for file, content in zip(files, (base, plan, shift), strict=True):
                file.write_text(json.dumps(content), encoding="utf8")
            status, out, error = run(*files)
            self.assertEqual((status, error), (1, ""))
            self.assertIn("press [protected, changed, slots changed]", out)
            self.assertIn("staffed 60 min | wait 0 min", out)
            self.assertIn("before 2026-01-20T08:00-05:00 -> 2026-01-20T09:00-05:00", out)
            self.assertIn("after 2026-01-20T09:00-05:00 -> 2026-01-20T10:00-05:00", out)
            status, out, error = run(*files, "--json")
            self.assertEqual((status, error), (1, ""))
            result = json.loads(out)
            self.assertEqual(result["protected_changes"], ["press"])
            self.assertEqual(result["decisions"][0]["changed_fields"], [])
            self.assertEqual(result["availability_changes"], 1)

    def test_guard_distinguishes_an_earlier_receipt_from_a_relabelled_policy(self):
        demo = ROOT / "demo"
        base = json.loads((demo / "reopen.json").read_bytes())
        plan = json.loads((demo / "windows.json").read_bytes())
        # 15:00 is now strictly before cutoff. No staffing interval has moved.
        earlier = review(base, plan, {"cutoff": "15:01"})
        self.assertEqual(earlier["protected_changes"], ["cutoff"])
        self.assertEqual(earlier["availability_changes"], 0)
        self.assertEqual(earlier["decisions"][1]["changed_fields"], ["first_usable"])
        self.assertIn("staffed 60 min | wait 1020 -> 0 min", summary(earlier))
        # A closure the next week changes the label but neither January window.
        later = review(base, plan, {"version": "next-week", "close": ["2026-01-26"]})
        self.assertEqual(later["protected_changes"], [])
        self.assertEqual(later["outcomes_changed"], 0)
        for decision in later["decisions"]:
            self.assertEqual(decision["changed_fields"], ["version"])
            self.assertFalse(decision["timing_changed"])

    def test_guard_requires_a_comparable_answer_after_the_change(self):
        # A Monday closure pushes receiving past the last searchable date.
        demo = ROOT / "demo"
        with tempfile.TemporaryDirectory() as folder:
            plan = Path(folder) / "plan.json"
            windows = json.loads((demo / "windows.json").read_bytes())["windows"]
            windows["shipment"]["search_days"] = 3
            plan.write_text(
                json.dumps({"windows": windows, "protect": ["shipment"]}), encoding="utf8"
            )
            status, out, error = run(demo / "reopen.json", plan, demo / "holiday.json", "--json")
            self.assertEqual((status, out), (2, ""))
            self.assertIn("shipment", error)
            self.assertIn("search_exhausted", error)

    def test_report_is_all_or_nothing_for_a_bad_neighbor(self):
        demo = ROOT / "demo"
        windows = json.loads((demo / "windows.json").read_bytes())["windows"]
        for plan in (
            {},
            {"windows": windows, "protect": ["missing"]},
            {"windows": windows, "protect": ["shipment", "shipment"]},
            {"windows": windows, "protec": ["cutoff"]},
            {"windows": {"first": windows["shipment"], "other": {"calendar": {}}}},
            {"windows": {"bad": {"operation": "intervals"}}},
            {
                "windows": {
                    "first": windows["shipment"],
                    "bad": {"start": "2026-11-01T01:30", "end": "2026-11-01T03:00"},
                }
            },
        ):
            with self.subTest(plan=plan), tempfile.TemporaryDirectory() as folder:
                manifest = Path(folder) / "windows.json"
                manifest.write_text(json.dumps(plan), encoding="utf8")
                code, out, error = run(demo / "reopen.json", manifest, demo / "holiday.json")
                self.assertEqual((code, out), (2, ""))
                self.assertIn("impact", error)

    def test_exact_recording_boundary_and_unchanged_earlier_snapshot(self):
        base = json.loads((ROOT / "demo/reopen.json").read_bytes())
        work = json.loads((ROOT / "demo/windows.json").read_bytes())["windows"]["shipment"]
        time = "2026-01-21T12:00Z"
        plan = {
            "windows": {
                "before": {**work, "as_of": "2026-01-21T11:59:59Z"},
                "at": {**work, "as_of": time},
            },
            "protect": ["before"],
        }
        change = {
            "close": ["2026-01-19"],
            "effective_from": "2026-01-19",
            "recorded_at": time,
            "version": "late",
        }
        data = review(base, plan, change)
        first, second = data["decisions"]
        self.assertEqual(first["original"], first["current"])
        self.assertEqual(first["after"]["staffed_minutes"], 570)
        self.assertEqual(second["after"]["staffed_minutes"], 90)
        self.assertEqual(data["protected_changes"], [])
        self.assertIn("before [protected, unchanged]", summary(data))
