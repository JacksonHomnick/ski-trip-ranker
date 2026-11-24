"""Get daily snowfall, wind, rain, and snow depth for every resort from Open Meteo.

One request covers all resorts. No API key is needed.
"""

import json
import ssl
import urllib.parse
import urllib.request
from pathlib import Path

import certifi
import pandas as pd

API_URL = "https://api.open-meteo.com/v1/forecast"
PAST_DAYS = 7       # recent snow, so we know if the base is fresh
FORECAST_DAYS = 16  # the most Open Meteo gives
METERS_TO_INCHES = 39.37

# The python.org build of Python ships without root certificates, so use certifi's.
SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())

RESORTS_FILE = Path(__file__).parent / "resorts.csv"


def load_resorts(path=RESORTS_FILE):
    """Read the resort list. Edit the CSV to add resorts or fix travel numbers."""
    resorts = pd.read_csv(path)
    resorts["opening_date"] = pd.to_datetime(resorts["opening_date"]).dt.date
    resorts["ikon_base"] = resorts["ikon_base"].fillna("")
    resorts["airport"] = resorts["airport"].fillna("")
    return resorts


def fetch_weather(resorts):
    """Return one row per resort per day.

    Columns: name, date, snowfall_in, wind_gust_mph, rain_in, snow_depth_in.

    Open Meteo takes comma separated lists of coordinates and returns a list
    of results in the same order, so resort i matches result i.
    """
    params = {
        "latitude": ",".join(str(x) for x in resorts["latitude"]),
        "longitude": ",".join(str(x) for x in resorts["longitude"]),
        # Forecast at the elevation we give, not the valley floor.
        "elevation": ",".join(str(x) for x in resorts["elevation_m"]),
        "daily": "snowfall_sum,rain_sum,wind_gusts_10m_max,temperature_2m_max,"
                 "temperature_2m_min,weather_code",
        # Snow depth only comes hourly. It is always in meters.
        "hourly": "snow_depth",
        "precipitation_unit": "inch",
        "wind_speed_unit": "mph",
        "temperature_unit": "fahrenheit",
        "past_days": PAST_DAYS,
        "forecast_days": FORECAST_DAYS,
        "timezone": "auto",
    }
    url = API_URL + "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=60, context=SSL_CONTEXT) as response:
        results = json.load(response)

    # With one resort the API returns a single object, not a list.
    if isinstance(results, dict):
        results = [results]

    tables = []
    for name, result in zip(resorts["name"], results):
        daily = pd.DataFrame({
            "date": result["daily"]["time"],
            "snowfall_in": result["daily"]["snowfall_sum"],
            "rain_in": result["daily"]["rain_sum"],
            "wind_gust_mph": result["daily"]["wind_gusts_10m_max"],
            "high_f": result["daily"]["temperature_2m_max"],
            "low_f": result["daily"]["temperature_2m_min"],
            # A standard weather code: clear, cloudy, rain, snow, storms. See sky_icon().
            "weather_code": result["daily"]["weather_code"],
        })

        # Turn hourly snow depth into one number per day: the deepest it gets.
        hourly = pd.DataFrame({
            "time": result["hourly"]["time"],
            "snow_depth_m": result["hourly"]["snow_depth"],
        })
        hourly["date"] = hourly["time"].str[:10]
        depth = hourly.groupby("date")["snow_depth_m"].max() * METERS_TO_INCHES
        daily["snow_depth_in"] = daily["date"].map(depth).round(1)

        daily.insert(0, "name", name)
        tables.append(daily)

    table = pd.concat(tables, ignore_index=True).fillna(0.0)
    table["weather_code"] = table["weather_code"].astype(int)
    table["date"] = pd.to_datetime(table["date"]).dt.date
    return table


def sky_icon(code):
    """Turn a WMO weather code into one emoji."""
    if code in (0, 1):
        return "☀️"
    if code in (2, 3):
        return "⛅"
    if code in (45, 48):
        return "🌫️"
    if 71 <= code <= 77 or code in (85, 86):
        return "❄️"
    if code >= 95:
        return "⛈️"
    if 51 <= code <= 67 or 80 <= code <= 82:
        return "🌧️"
    return "⛅"
