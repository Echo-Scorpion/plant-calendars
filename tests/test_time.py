import unittest
from datetime import UTC, datetime

from plant_calendars import PlantCalendar, TimeError
from tests.test_contract import packet


class Resolution(unittest.TestCase):
    def setUp(self):
        self.cal = PlantCalendar.open(packet(7)["calendar"])

    def test_repeated_label_yields_distinct_instants(self):
        first, last = packet(7)["start"], packet(7)["end"]
        self.assertEqual(self.cal.instant(first), datetime(2026, 11, 1, 5, 30, tzinfo=UTC))
        self.assertEqual(self.cal.instant(last), datetime(2026, 11, 1, 6, 30, tzinfo=UTC))
        with self.assertRaises(TimeError) as caught:
            self.cal.instant("2026-11-01T01:30")
        self.assertEqual(caught.exception.code, "ambiguous_time")
        self.assertEqual(caught.exception.options, (first, last))

    def test_gap_versus_bad_offset(self):
        for value, code in (
            ("2026-03-08T02:30", "nonexistent_time"),
            ("2026-03-08T02:30-05:00", "nonexistent_time"),
            ("2026-03-08T03:30-05:00", "invalid_offset"),
        ):
            with self.subTest(value=value), self.assertRaises(TimeError) as caught:
                self.cal.instant(value)
            self.assertEqual(caught.exception.code, code)
