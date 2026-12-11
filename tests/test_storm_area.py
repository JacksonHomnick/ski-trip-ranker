"""Tests for the storm area grouping. No internet needed.

Run:  .venv/bin/python -m unittest discover tests
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from forecast import load_resorts  # noqa: E402
from ranker import km_between, storm_area  # noqa: E402


class StormAreaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.resorts = load_resorts()

    def test_distance(self):
        # Alta to Snowbird is about 1.5 km; Alta to Vail is about 500 km.
        self.assertLess(km_between(40.5884, -111.6386, 40.583, -111.6508), 2)
        self.assertGreater(km_between(40.5884, -111.6386, 39.6061, -106.355), 450)

    def test_utah_group(self):
        self.assertEqual(storm_area(self.resorts, "Alta"),
                         ["Alta", "Snowbird", "Brighton", "Park City"])

    def test_resort_comes_first(self):
        for name in self.resorts["name"]:
            self.assertEqual(storm_area(self.resorts, name)[0], name)

    def test_far_apart_regions_stay_apart(self):
        vermont = storm_area(self.resorts, "Stowe")
        self.assertIn("Killington", vermont)
        self.assertNotIn("Snowshoe", vermont)
        self.assertNotIn("Tremblant", vermont)

    def test_lonely_resort(self):
        self.assertEqual(storm_area(self.resorts, "Taos"), ["Taos"])


if __name__ == "__main__":
    unittest.main()
