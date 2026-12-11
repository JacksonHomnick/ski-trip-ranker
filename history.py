"""How each weekend usually goes at each resort, from 20 seasons of history.

history/resort_week_history.csv comes from the Ski Snow History project
(github.com/JacksonHomnick/ski-snow-history): one row per resort per week of
the season, averaged over the 2006 to 07 through 2025 to 26 seasons. Week 1
starts Nov 1. Snowfall there is modeled, so it shows timing better than
amounts; compare weeks with each other, not with snow reports.

The history only adds context to the page. It doesn't change any score.
"""

from datetime import date
from pathlib import Path

import pandas as pd

HISTORY_FILE = Path(__file__).parent / "history" / "resort_week_history.csv"
LAST_WEEK = 26  # the week starting Apr 25 runs to Apr 30


def week_of_season(day):
    """Week of the ski season for a date: 1 starts Nov 1. None from May to Oct."""
    if day.month >= 11:
        start = date(day.year, 11, 1)
    elif day.month <= 4:
        start = date(day.year - 1, 11, 1)
    else:
        return None
    return min(LAST_WEEK, (day - start).days // 7 + 1)


def load_history(path=HISTORY_FILE):
    """Read the history file. Returns an empty table if it's missing, so the page still works."""
    if not Path(path).exists():
        return pd.DataFrame()
    history = pd.read_csv(path)
    history["best_week_rank"] = history["best_week_rank"].astype("Int64")
    return history


def history_note(row):
    """One short line on how this weekend usually goes at this resort."""
    if pd.isna(row.get("hist_avg_snow_in")):
        return ""
    if pd.notna(row.get("hist_best_rank")):
        return f"Historically a top 3 week here (#{row['hist_best_rank']} of 26)"
    return (f"Historically {row['hist_avg_snow_in']:g} in of snow this week; "
            f"6 inch weeks in {row['hist_pct_6in']:.0f}% of seasons")


def add_history(trips, history):
    """Add each trip's weekend history. Trips need a resort "name" and a "weekend" (a Saturday)."""
    trips = trips.copy()
    trips["week_of_season"] = trips["weekend"].map(week_of_season)
    if history.empty:
        trips["hist_avg_snow_in"] = pd.NA
        trips["hist_pct_6in"] = pd.NA
        trips["hist_pct_rain"] = pd.NA
        trips["hist_best_rank"] = pd.NA
    else:
        picked = history.rename(columns={
            "resort_name": "name",
            "avg_snowfall_in": "hist_avg_snow_in",
            "pct_weeks_6in_snow": "hist_pct_6in",
            "pct_weeks_rain": "hist_pct_rain",
            "best_week_rank": "hist_best_rank",
        })[["name", "week_of_season", "hist_avg_snow_in", "hist_pct_6in",
            "hist_pct_rain", "hist_best_rank"]]
        trips = trips.merge(picked, on=["name", "week_of_season"], how="left")
    trips["history"] = trips.apply(history_note, axis=1)
    return trips
