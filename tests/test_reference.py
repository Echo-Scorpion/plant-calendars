"""Check the minute-by-minute model against the original hand-calculated cases."""

import json
import unittest

from tests.minute_reference import reference
from tests.test_contract import ROOT, packet


class MinuteReference(unittest.TestCase):
    def test_fourteen_existing_cases(self):
        for number in range(1, 15):
            with self.subTest(number=number):
                answer = next((ROOT / "expected").glob(f"{number:02d}-*.json"))
                self.assertEqual(reference(packet(number)), json.loads(answer.read_bytes()))
