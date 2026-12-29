"""Execute the checked-in public examples against whichever package is under test."""

import contextlib
import io
import json
import re
import shlex
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from plant_calendars import PlantCalendar
from tests.test_archive import cli
from tests.test_contract import ROOT


class Documentation(unittest.TestCase):
    def test_readme_json_is_the_complete_first_cli_result(self):
        content = (ROOT / "README.md").read_text(encoding="utf8")
        (expected,) = re.findall(r"```json\n(.*?)```", content, flags=re.S)
        command = "python -m plant_calendars examples/01-friday-holiday"
        self.assertIn(command, content.splitlines())
        status, out, err = cli(ROOT / "examples/01-friday-holiday")
        self.assertEqual((status, err), (0, ""))
        self.assertEqual(out, expected)

    def test_library_examples_and_policy(self):
        count = 0
        with contextlib.chdir(ROOT), contextlib.redirect_stdout(io.StringIO()):
            for name in ("README.md", "docs/policy.md"):
                content = (ROOT / name).read_text(encoding="utf8")
                for block in re.findall(r"```python\n(.*?)```", content, flags=re.S):
                    # These are trusted, version-controlled examples in this distribution.
                    with self.subTest(document=name):
                        exec(compile(block, name, "exec"), {})
                    count += 1
        self.assertGreaterEqual(count, 3)
        text = (ROOT / "docs/policy.md").read_text(encoding="utf8")
        (policy,) = re.findall(r"```json\n(.*?)```", text, flags=re.S)
        plant = PlantCalendar.open(json.loads(policy))
        window = ("2026-01-20T08:00", "2026-01-20T09:00")
        for resources, minutes in (([], 60), (["line"], 45), (["dock", "line"], 30)):
            self.assertEqual(
                plant.staffed_between(*window, resources=resources).staffed_minutes, minutes
            )
        self.assertEqual(plant.next_receiving(window[0], resources=["dock"]).wait_seconds, 900)

    def test_readme_cli_sequence_with_temporary_record_paths(self):
        content = (ROOT / "README.md").read_text(encoding="utf8")
        commands = re.findall(r"^python app\.py (.+)$", content, flags=re.M)
        self.assertGreaterEqual(len(commands), 8)
        with TemporaryDirectory() as tmp, contextlib.chdir(ROOT):
            results = []
            for cmd in commands:
                args = [
                    str(Path(tmp, s)) if s in {"friday.json", "cutoff.json"} else s
                    for s in shlex.split(cmd)
                ]
                status, out, err = cli(*args)
                self.assertEqual(status, 0, err)
                results.append(json.loads(out))
            self.assertEqual(results[0], results[1])
            self.assertEqual(results[2]["after"]["staffed_minutes"], 570)
            self.assertEqual(results[4]["outcomes_changed"], 1)
            self.assertEqual(results[-2]["code"], "ambiguous_time")
            self.assertEqual(results[-1]["staffed_seconds"], 5)

    def test_every_case_has_an_explanation_and_all_local_links_resolve(self):
        guide = (ROOT / "docs/cases.md").read_text(encoding="utf8")
        for expected in (ROOT / "expected").glob("*.json"):
            self.assertIn(f"../expected/{expected.name}", guide)
            self.assertIn(f"../examples/{expected.stem}/input.json", guide)
        manifest = (ROOT / "MANIFEST.in").read_text(encoding="utf8")
        sources = {
            ROOT / path
            for line in manifest.splitlines() if line.startswith("include ")
            for path in line.split()[1:]
        }
        for doc in sorted(sources):
            if doc.suffix != ".md":
                continue
            for link in re.findall(r"\]\(([^)]+)\)", doc.read_text(encoding="utf8")):
                if link.startswith(("https://", "http://")):
                    continue
                path, _, anchor = link.partition("#")
                target = (doc.parent / path).resolve() if path else doc
                members = target in sources or any(p.parent == target for p in sources)
                self.assertTrue(
                    members and target.exists(), f"Unresolved link {link} in {doc.name}"
                )
                if anchor:
                    headings = re.findall(
                        r"^#+ (.+)$", target.read_text(encoding="utf8"), flags=re.M
                    )
                    slugs = {re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in headings}
                    self.assertIn(anchor, slugs, f"Unresolved section {link} in {doc.name}")
