"""Tests for the 20 season history lookup. No internet needed.

Run:  .venv/bin/python -m unittest discover tests
"""

import sys
import unittest
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from history import add_history, load_history, week_of_season  # noqa: E402


class WeekOfSeasonTests(unittest.TestCase):
    def test_season_starts_nov_1(self):
        self.assertEqual(week_of_season(date(2026, 11, 1)), 1)
        self.assertEqual(week_of_season(date(2026, 11, 8)), 2)

    def test_january_belongs_to_the_season_before(self):
        # Jan 3, 2027 is 63 days after Nov 1, 2026: week 10.
        self.assertEqual(week_of_season(date(2027, 1, 3)), 10)

    def test_last_days_of_april_are_week_26(self):
        self.assertEqual(week_of_season(date(2027, 4, 30)), 26)

    def test_summer_has_no_week(self):
        self.assertIsNone(week_of_season(date(2027, 7, 4)))


class AddHistoryTests(unittest.TestCase):
    def setUp(self):
        self.history = pd.DataFrame({
            "resort_name": ["Alta", "Alta"],
            "week_of_season": [15, 16],
            "avg_snowfall_in": [6.3, 4.0],
            "pct_weeks_6in_snow": [45.0, 30.0],
            "pct_weeks_rain": [0.0, 5.0],
            "best_week_rank": pd.array([1, pd.NA], dtype="Int64"),
        })

    def test_top_week_says_so(self):
        # Feb 13, 2027 is 104 days after Nov 1, 2026: week 15.
        trips = pd.DataFrame({"name": ["Alta"], "weekend": [date(2027, 2, 13)]})
        result = add_history(trips, self.history)
        self.assertEqual(result.loc[0, "history"], "Historically a top 3 week here (#1 of 26)")

    def test_ordinary_week_gives_averages(self):
        trips = pd.DataFrame({"name": ["Alta"], "weekend": [date(2027, 2, 20)]})
        result = add_history(trips, self.history)
        self.assertEqual(result.loc[0, "history"],
                         "Historically 4 in of snow this week; 6 inch weeks in 30% of seasons")

    def test_missing_history_leaves_it_blank(self):
        trips = pd.DataFrame({"name": ["Nowhere"], "weekend": [date(2027, 2, 13)]})
        self.assertEqual(add_history(trips, self.history).loc[0, "history"], "")
        self.assertEqual(add_history(trips, pd.DataFrame()).loc[0, "history"], "")

    def test_keeps_trip_order(self):
        trips = pd.DataFrame({"name": ["Nowhere", "Alta"],
                              "weekend": [date(2027, 2, 13), date(2027, 2, 13)]})
        self.assertEqual(list(add_history(trips, self.history)["name"]), ["Nowhere", "Alta"])

    def test_real_file_covers_every_resort(self):
        history = load_history()
        resorts = pd.read_csv(ROOT / "resorts.csv")
        self.assertEqual(set(history["resort_name"]), set(resorts["name"]))
        self.assertEqual(history["best_week_rank"].notna().sum(), 3 * len(resorts))


if __name__ == "__main__":
    unittest.main()
