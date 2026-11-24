# Ski Trip Ranker

Ranks Ikon and Epic ski weekends from Raleigh by fresh snow, weather, travel time, and trip cost, so you can see in one page whether this weekend is worth a flight to Utah or a drive to West Virginia.

## How it works

1. `resorts.csv` lists 32 resorts (20 Ikon, 12 Epic) with coordinates, elevation, pass, Ikon Base access, 2026-27 opening date, travel mode, one way travel hours from Raleigh, and a rough trip cost.
2. `forecast.py` asks the free [Open Meteo](https://open-meteo.com) API for every resort in one request: daily snowfall, rain, and max wind gust, plus hourly snow depth turned into a daily number. It covers the last 7 days plus the next 16. No API key.
3. `ranker.py` scores each open resort for each upcoming weekend:
   - plus 10 points per inch of fresh snow (Wednesday to Sunday)
   - plus snow from the week before, counted at half
   - minus 2 points per mph of the worst weekend gust above 35 mph (high wind closes lifts)
   - minus 30 points per inch of rain Wednesday to Sunday
   - minus 1 point per inch the modeled base is under 24 inches
   - minus 3 points per hour of travel and 2 points per $100 of trip cost
   Resorts are skipped before their opening date and when your pass doesn't cover them. Ikon Base skips Alta and Jackson Hole and the 2026-27 blackout weekends (Dec 26 to 30, Jan 16 to 17, Feb 13 to 14). Weekends more than 7 days out are marked "rough guess."
4. `summary.py` asks Claude (`claude-opus-5-5`) for a two sentence plain English pick from the top 8 trips. It only runs if you add an API key (below), and caches each answer for 3 hours.
5. `app.py` is the Streamlit page. Pick your pass, how you'll travel, a trip style (Balanced, Powder hunter, or Cheap and close), and when (This weekend, Next weekend, Next 2 weekends, All 16 days, or Pick dates). A first visit tip explains the page until you press Got it. The headline gives the pick and a one word snow quality (Powder, Packed, Firm or icy, or Slush, from fresh snow, temperature, and rain); when nothing is worth it, it says "Stay home this weekend" and names the next good chance. Star favorite resorts in the sidebar to get a Your favorites section, a ⭐ in the ranking, and a white ring on the map. Each Best bets card is four short lines (hover the verdict for the score details) and shows Friday to Sunday sky, high, and low, and a Details button that loads that resort into Compare and Snow charts (clicking a row in Ranking does the same). Share this trip gives copyable text for friends, and the map has All, East, and West views. A one line answer sits at the top ("This weekend: Palisades Tahoe, CA"), with a note on which resorts are hidden and why, and when the forecast was last updated (with a Refresh button). Tabs hold the rest: Best bets, Ranking (hover a column name for help), Compare (two resorts side by side), Map, and Snow charts. The sidebar sets your home city and airport for the links. Best bets shows the top 3 trips as cards with a Go, Maybe, or Skip verdict, the reason behind each score, and links to Google Flights from RDU (or driving directions) and the resort's snow report. Below that: Claude's pick, a numbered ranking of every resort, a map, a running snow total chart, and daily snowfall and wind charts. Advanced sliders and editable travel numbers sit in the sidebar. Your pass, travel, and style are saved in the page link, so a bookmark opens with your settings.
6. `alerts.py` checks the forecast and alerts you when a weekend scores above a threshold, once per trip.

## Look

The page uses a Spotify inspired dark theme set in `.streamlit/config.toml`: near black backgrounds, Spotify green accents, and pill shaped buttons. Change any color there and restart the page to see it.

## Run it

```bash
cd "/Users/jacksonhomnick/Desktop/Claude/Portfolio Projects/ski-trip-ranker"
```

```bash
python3 -m venv .venv
```

```bash
.venv/bin/pip install -r requirements.txt
```

```bash
.venv/bin/streamlit run app.py
```

Or print the top 15 trips in the terminal:

```bash
.venv/bin/python ranker.py
```

## Claude's pick (optional)

Create a file named `.env` in this folder with one line, using your key from console.anthropic.com:

```
ANTHROPIC_API_KEY=your key here
```

`.env` is in `.gitignore`, so the key never goes to GitHub. Each pick costs a fraction of a cent.

## Storm alerts

Run a check by hand:

```bash
.venv/bin/python alerts.py --threshold 100 --pass Ikon
```

Options: `--threshold` (score needed), `--pass` (`Any pass`, `Ikon`, `Ikon Base`, `Epic`), `--drive-only`. It alerts only on forecasts 7 days out or less, and only once per resort and weekend (tracked in `alerts_sent.json`).

It always shows a Mac notification. For email, add these to `.env`: `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `ALERT_TO`. For Gmail use `smtp.gmail.com`, port `587`, and an app password, not your normal password. For a text message, set `ALERT_TO` to your carrier's email to text address.

To run it every day at 7 AM and 6 PM, install the included schedule:

```bash
cp ski-alerts.plist ~/Library/LaunchAgents/
```

```bash
launchctl load ~/Library/LaunchAgents/ski-alerts.plist
```

To stop it:

```bash
launchctl unload ~/Library/LaunchAgents/ski-alerts.plist
```

## Known gaps (good next changes to make yourself)

- **Data is from Nov 18, 2026.** Opening dates come from ikonpass.com, Vail Resorts, and OnTheSnow; Brighton, Blue Mountain PA, and Camelback are estimates. Alta's Ikon Base status was conflicting across sources (set to no). Check before you book.
- **Modeled base depth is rough.** Weather models often overstate snow depth in the mountains. The ranking only uses it to penalize thin bases.
- **Travel numbers are guesses.** Edit them on the page and press Save.
- **Tests.** There are none yet. A first test: give `rank_trips` a tiny made up weather table and check the order it returns.

## Reading guide

Read the files in this order. For each function, write one sentence in your own words about what it does before moving on.

1. `resorts.csv`: the data. Change a number and watch the ranking change.
2. `forecast.py`: `load_resorts`, then `fetch_weather`. Look at how one URL carries every resort, and how hourly snow depth becomes one number per day.
3. `ranker.py`: `Weights`, `allowed_on_pass`, then `rank_trips`. The score is one line near the bottom; find the six things it adds and subtracts.
4. `summary.py`: one Claude request with a short system prompt.
5. `alerts.py`: `main` reads top to bottom: rank, filter, skip what was sent, notify, remember.
6. `app.py`: top to bottom. Every slider feeds one field of `Weights`.
