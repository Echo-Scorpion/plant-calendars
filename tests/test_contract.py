"""Fixtures have hand-calculated answers. Keep verify.py independent."""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import verify

ROOT = Path(__file__).resolve().parents[1]


def packet(number=1):
    path = next((ROOT / "examples").glob(f"{number:02d}-*/input.json"))
    return json.loads(path.read_text(encoding="utf-8"))


class Contract(unittest.TestCase):
    def test_checker_runs_bare_python_in_its_own_environment(self):
        probe = "import json, sys; print(json.dumps({'same': sys.executable == sys.argv[1]}))"
        with patch.dict(os.environ, {"PATH": ""}):
            verify.run_case(["python", "-c", probe, sys.executable], [], {"same": True})

    def test_public_timer_and_receiving(self):
        from plant_calendars import PlantCalendar

        case = packet()
        cal = PlantCalendar.open(case["calendar"])
        window = cal.staffed_between(case["start"], case["end"])
        self.assertEqual((window.staffed_minutes, window.elapsed_minutes), (90, 5370))
        self.assertEqual(cal.next_receiving(case["start"]).local_time, "2026-01-20T08:00-05:00")
        self.assertEqual(sum(piece.seconds for piece in window.segments), 5370 * 60)

    def test_friday_from_cli(self):
        """30 minutes on Friday plus 60 on Tuesday. Receiving reopens at 08:00."""
        result = subprocess.run(
            [sys.executable, "app.py", "examples/01-friday-holiday"],
            cwd=ROOT,
            timeout=30,
            capture_output=True,
            encoding="utf-8",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        self.assertEqual(
            json.loads(result.stdout),
            {
                "status": "ok",
                "version": "plant-1",
                "calendar_days": 4,
                "elapsed_minutes": 5370,
                "staffed_minutes": 90,
                "by_start_date": [["2026-01-16", 30], ["2026-01-20", 60]],
                "first_usable": "2026-01-20T08:00-05:00",
            },
        )
