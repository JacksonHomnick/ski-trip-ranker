"""Rank ski weekends from Raleigh by snow, weather, travel time, and cost.

Run it from the command line to print the top trips:
    python ranker.py
"""

import math
from dataclasses import dataclass
from datetime import date, timedelta

import pandas as pd

from forecast import fetch_weather, load_resorts

RELIABLE_FORECAST_DAYS = 7  # past this, forecasts are rough guesses
WINDY_GUST_MPH = 35         # gusts above this start closing upper lifts
GOOD_BASE_IN = 24           # a base below this skis thin
STORM_AREA_KM = 200         # resorts this close usually get the same storms

PASSES = ["Any pass", "Ikon", "Ikon Base", "Epic"]

# Ikon Base Pass blackout dates for 2026-27 (from ikonpass.com). Full Ikon and Epic have none.
IKON_BASE_BLACKOUTS = [
    (date(2026, 12, 26), date(2026, 12, 30)),
    (date(2027, 1, 16), date(2027, 1, 17)),
    (date(2027, 2, 13), date(2027, 2, 14)),
]


def snow_quality(fresh, recent, high_f, rain):
    """One word for how the snow will ski, from new snow, temperature, and rain."""
    if rain >= 0.1 or high_f > 38:
        return "Slush"
    if fresh >= 6 and high_f <= 32:
        return "Powder"
    if fresh >= 1 or recent >= 4:
        return "Packed"
    return "Firm or icy"


@dataclass
class Weights:
    """How many points each thing is worth. The web page lets you change these."""
    per_inch_fresh: float = 10    # each inch of fresh snow
    recent_share: float = 0.5     # older snow counts this fraction of fresh
    per_travel_hour: float = 3    # each hour of one way travel
    per_100_dollars: float = 2    # each $100 of trip cost
    per_mph_wind: float = 2       # each mph of gust above WINDY_GUST_MPH
    per_inch_rain: float = 30     # each inch of rain Wednesday to Sunday
    per_inch_thin: float = 1      # each inch the base is below GOOD_BASE_IN


def upcoming_weekends(weather, today=None):
    """Return each Saturday whose Friday to Sunday trip fits in the forecast."""
    last_day = weather["date"].max()
    today = date.today() if today is None else today
    saturday = today + timedelta(days=(5 - today.weekday()) % 7)
    weekends = []
    while saturday + timedelta(days=1) <= last_day:
        weekends.append(saturday)
        saturday += timedelta(days=7)
    return weekends


def days_between(weather, name, start, end):
    """Rows for one resort from start to end, both days included."""
    return weather[
        (weather["name"] == name)
        & (weather["date"] >= start)
        & (weather["date"] <= end)
    ]


def km_between(lat1, lon1, lat2, lon2):
    """Straight line distance in km over the earth's surface."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(a))


def storm_area(resorts, name, radius_km=STORM_AREA_KM):
    """The resort and every resort within radius_km of it, nearest first.

    200 km keeps groups that share storms together: Vermont, the Cottonwood
    canyons and Park City, Summit County, the Sierra.
    """
    anchor = resorts.loc[resorts["name"] == name].iloc[0]
    distances = [
        (km_between(anchor["latitude"], anchor["longitude"], r.latitude, r.longitude), r.name)
        for r in resorts.itertuples()
    ]
    return [n for km, n in sorted(distances) if km <= radius_km]


def in_blackout(friday, sunday):
    """True if a Friday to Sunday trip touches any Ikon Base blackout day."""
    return any(friday <= end and sunday >= start for start, end in IKON_BASE_BLACKOUTS)


def allowed_on_pass(resort, pass_type, friday, sunday):
    """Can someone with this pass ski this resort this weekend?"""
    if pass_type == "Any pass":
        return True
    if pass_type == "Epic":
        return resort.pass_ == "Epic"
    if pass_type == "Ikon":
        return resort.pass_ == "Ikon"
    # Ikon Base: only some Ikon resorts, and not on blackout weekends.
    return (resort.pass_ == "Ikon" and resort.ikon_base == "yes"
            and not in_blackout(friday, sunday))


def rank_trips(resorts, weather, weights=None, pass_type="Any pass", hide_closed=True,
               today=None):
    """Score every resort for every upcoming weekend. Higher is better.

    Fresh snow and rain: Wednesday through Sunday, so it covers the storm
    before the trip and the days you ski. Recent snow: the 7 days before that.
    Wind: the gustiest of Saturday and Sunday. Base: snow depth on Saturday.
    """
    weights = weights or Weights()
    today = date.today() if today is None else today
    # "pass" is a Python keyword, so give the column a usable name for itertuples.
    resorts = resorts.rename(columns={"pass": "pass_"})

    rows = []
    for saturday in upcoming_weekends(weather, today=today):
        friday = saturday - timedelta(days=1)
        sunday = saturday + timedelta(days=1)
        wednesday = saturday - timedelta(days=3)
        week_before = wednesday - timedelta(days=7)
        days_out = (saturday - today).days

        for resort in resorts.itertuples():
            is_open = resort.opening_date <= saturday
            if hide_closed and not is_open:
                continue
            if not allowed_on_pass(resort, pass_type, friday, sunday):
                continue

            trip = days_between(weather, resort.name, wednesday, sunday)
            before = days_between(weather, resort.name, week_before,
                                  wednesday - timedelta(days=1))
            ski_days = days_between(weather, resort.name, saturday, sunday)

            fresh = round(trip["snowfall_in"].sum(), 1)
            recent = round(before["snowfall_in"].sum(), 1)
            rain = round(trip["rain_in"].sum(), 2)
            gust = round(ski_days["wind_gust_mph"].max(), 0)
            base = ski_days["snow_depth_in"].iloc[0] if len(ski_days) else 0.0
            high = round(ski_days["high_f"].max(), 0)
            low = round(ski_days["low_f"].min(), 0)

            snow_points = (fresh + recent * weights.recent_share) * weights.per_inch_fresh
            wind_points = max(0, gust - WINDY_GUST_MPH) * weights.per_mph_wind
            rain_points = rain * weights.per_inch_rain
            thin_points = max(0, GOOD_BASE_IN - base) * weights.per_inch_thin
            travel_points = resort.travel_hours * weights.per_travel_hour
            cost_points = resort.trip_cost_usd / 100 * weights.per_100_dollars

            score = (snow_points - wind_points - rain_points - thin_points
                     - travel_points - cost_points)

            rows.append({
                "weekend": saturday,
                "resort": f"{resort.name}, {resort.state}",
                "pass": resort.pass_,
                "fresh_snow_in": fresh,
                "recent_snow_in": recent,
                "base_in": base,
                "max_gust_mph": gust,
                "rain_in": rain,
                "high_f": high,
                "low_f": low,
                "quality": snow_quality(fresh, recent, high, rain),
                "travel": f"{resort.travel_mode}, {resort.travel_hours:g} h",
                "trip_cost_usd": resort.trip_cost_usd,
                "score": round(score, 1),
                # The three parts of the score, so the page can explain it.
                "snow_points": round(snow_points),
                "weather_points": round(-(wind_points + rain_points + thin_points)),
                "travel_points": round(-(travel_points + cost_points)),
                "open": "yes" if is_open else f"opens {resort.opening_date:%b %d}",
                "forecast": "reliable" if days_out <= RELIABLE_FORECAST_DAYS else "rough guess",
            })

    ranked = pd.DataFrame(rows)
    if ranked.empty:
        return ranked
    return ranked.sort_values("score", ascending=False).reset_index(drop=True)


if __name__ == "__main__":
    resorts = load_resorts()
    weather = fetch_weather(resorts)
    ranked = rank_trips(resorts, weather)
    pd.set_option("display.width", 200)
    print(ranked.head(15).to_string(index=False))
