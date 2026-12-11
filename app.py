"""Web page for the ski trip ranker. Start it with: streamlit run app.py"""

from datetime import date, datetime, timedelta
from urllib.parse import quote

import pydeck as pdk
import streamlit as st

from forecast import RESORTS_FILE, fetch_weather, load_resorts, sky_icon
from history import add_history, load_history
from ranker import (GOOD_BASE_IN, PASSES, RELIABLE_FORECAST_DAYS, STORM_AREA_KM,
                    WINDY_GUST_MPH, Weights, in_blackout, rank_trips, storm_area,
                    upcoming_weekends)
from summary import has_api_key, write_summary

st.set_page_config(page_title="Ski Trip Ranker", page_icon="🎿", layout="wide")

# ---------- Settings that shape the whole page ----------
TRAVEL_CHOICES = ["Drive or fly", "Drive only", "Fly only"]
DEFAULT_AIRPORT = "RDU"
DEFAULT_HOME = "Raleigh, NC"
RALEIGH = {"name": "Raleigh", "latitude": 35.7796, "longitude": -78.6382}

# Ready made weightings, so most people never touch a slider.
PRESETS = {
    "Balanced": Weights(),
    "Powder hunter": Weights(per_inch_fresh=20, recent_share=0.3,
                             per_travel_hour=1, per_100_dollars=0.5),
    "Cheap and close": Weights(per_inch_fresh=8, per_travel_hour=8, per_100_dollars=6),
}

GO_SCORE = 100    # at or above: go
MAYBE_SCORE = 0   # at or above: maybe; below: skip

# Friendly column names for every table on the page.
DISPLAY_NAMES = {
    "rank": "#", "verdict": "Verdict", "resort": "Resort", "pass": "Pass",
    "weekend_label": "Weekend", "score": "Score", "why": "Why",
    "fresh_snow_in": "Fresh snow (in)", "recent_snow_in": "Snow week before (in)",
    "total_snow_in": "Total snow, 23 days (in)", "base_in": "Modeled base (in)",
    "max_gust_mph": "Max gust (mph)", "quality": "Snow", "fav": "⭐", "rain_in": "Rain (in)", "travel": "Travel",
    "trip_cost_usd": "Trip cost", "forecast": "Forecast", "snow_report": "Snow report",
    "history": "20 season history",
}

# Hover help for the columns people ask about.
COLUMN_HELP = {
    "Verdict": f"Go: score {GO_SCORE} or more. Maybe: {MAYBE_SCORE} to {GO_SCORE}. Skip: below {MAYBE_SCORE}.",
    "Score": "Snow points minus weather, travel, and cost penalties. Higher is better.",
    "Why": "Where the score came from: snow points, weather penalty, travel and cost penalty.",
    "Fresh snow (in)": "Snow from Wednesday through Sunday of that weekend.",
    "Modeled base (in)": "Snow depth from weather models on Saturday. Often too high in "
                         "the mountains, so it only counts against thin bases.",
    "Max gust (mph)": f"The windiest gust Saturday or Sunday. Over {WINDY_GUST_MPH} mph, "
                      "upper lifts often close.",
    "Snow": "Powder: 6+ in fresh and below freezing. Packed: some new snow. "
            "Firm or icy: little new snow. Slush: rain or highs above 38°.",
    "Forecast": f"Reliable: {RELIABLE_FORECAST_DAYS} days out or less. Rough guess: further out.",
    "20 season history": "How this week of the season usually goes at this resort, "
                         "from the 2006 to 07 through 2025 to 26 seasons. Context only; "
                         "it doesn't change the score.",
}

SCORING_EXPLAINED = f"""
Every resort gets a score for every weekend. Higher is better.

- **Snow adds points:** each inch from Wednesday to Sunday, plus half credit for snow the week before.
- **Weather takes points away:** wind gusts over {WINDY_GUST_MPH} mph, any rain, and a base under {GOOD_BASE_IN} inches.
- **Travel takes points away:** each hour of one way travel and each $100 of trip cost.

Trip style sets how much each one counts. Powder hunter cares mostly about snow;
Cheap and close cares mostly about hours and dollars. The Advanced sliders in the
sidebar show the exact numbers.

**Go** means {GO_SCORE} points or more, **Maybe** means {MAYBE_SCORE} to {GO_SCORE}, **Skip** means below {MAYBE_SCORE}.
Forecasts more than {RELIABLE_FORECAST_DAYS} days out are marked as rough guesses.
"""


def verdict(score):
    if score >= GO_SCORE:
        return "🟢 Go"
    if score >= MAYBE_SCORE:
        return "🟡 Maybe"
    return "🔴 Skip"


def why(row):
    """One line showing where the score came from."""
    return (f"{row['snow_points']:+d} snow, {row['weather_points']:+d} weather, "
            f"{row['travel_points']:+d} travel and cost")


def snow_report_link(name, state):
    return "https://www.google.com/search?q=" + quote(f"{name} {state} snow report")


def travel_link(resort, saturday, home_airport, home_city):
    """Google Flights for fly trips, Google Maps directions for drives."""
    if resort["travel_mode"] == "fly" and resort["airport"]:
        friday, sunday = saturday - timedelta(days=1), saturday + timedelta(days=1)
        search = f"Flights from {home_airport} to {resort['airport']} on {friday} through {sunday}"
        return "✈️ Flights", "https://www.google.com/travel/flights?q=" + quote(search)
    destination = quote(f"{resort['name']} ski resort, {resort['state']}")
    return ("🚗 Directions", "https://www.google.com/maps/dir/?api=1"
            f"&origin={quote(home_city)}&destination={destination}")


def remembered(key, choices, default):
    """Read a saved choice from the page link, so it survives a reload or bookmark."""
    value = st.query_params.get(key, default)
    return choices.index(value) if value in choices else choices.index(default)


def weekend_phrase(saturday):
    """'This weekend' for the coming Saturday, otherwise 'The weekend of Nov 28'."""
    today = date.today()
    next_saturday = today + timedelta(days=(5 - today.weekday()) % 7)
    if saturday == next_saturday:
        return "This weekend"
    return f"The weekend of {saturday:%b %d}"


# Refresh the forecast at most every 3 hours, and say what's happening on the first load.
@st.cache_data(ttl=3 * 60 * 60, show_spinner="Getting snow forecasts for every resort...")
def get_weather(resorts):
    return fetch_weather(resorts), datetime.now()


@st.cache_data(ttl=3 * 60 * 60)  # same table in, same summary out: don't pay twice
def get_summary(top_trips_csv):
    return write_summary(top_trips_csv)


# ---------- Sidebar: home, advanced tuning, travel numbers ----------
with st.sidebar:
    st.header("Home")
    home_city = st.text_input("Drive from", st.query_params.get("home", DEFAULT_HOME))
    home_airport = st.text_input("Fly from (airport code)",
                                 st.query_params.get("airport", DEFAULT_AIRPORT)).upper().strip()
    if home_city != DEFAULT_HOME or home_airport != DEFAULT_AIRPORT:
        st.caption("Links now start from your home. Travel hours and costs are still "
                   "Raleigh estimates; edit them below.")

all_names = load_resorts()["name"].tolist()
with st.sidebar:
    saved_favs = [n for n in st.query_params.get("fav", "").split("|") if n in all_names]
    favorites = st.multiselect("⭐ Favorite resorts", all_names, default=saved_favs,
                               help="Favorites get their own section and a white ring on the map.")


def dismiss_tip():
    st.session_state["tip_done"] = True
    st.query_params["tip"] = "off"


st.title("🎿 Ski Trip Ranker")
st.caption(f"The best ski weekends from {home_city}, ranked by snow, weather, travel, and cost.")

col_pass, col_travel, col_style = st.columns(3)
pass_type = col_pass.selectbox("Your pass", PASSES,
                               index=remembered("pass", PASSES, "Any pass"))
mode = col_travel.selectbox("How you'll get there", TRAVEL_CHOICES,
                            index=remembered("travel", TRAVEL_CHOICES, "Drive or fly"))
preset_names = list(PRESETS)
style = col_style.selectbox("Trip style", preset_names,
                            index=remembered("style", preset_names, "Balanced"),
                            help="Powder hunter will travel far for snow. "
                                 "Cheap and close favors short, low cost trips.")

# Save the choices in the page link so a bookmark or reload keeps them.
st.query_params.update({"pass": pass_type, "travel": mode, "style": style,
                        "home": home_city, "airport": home_airport,
                        "fav": "|".join(favorites)})

# A one time tip for first visits. "Got it" hides it, and the page link remembers that.
if st.query_params.get("tip") != "off" and not st.session_state.get("tip_done"):
    with st.container(border=True):
        st.markdown("👋 **New here?** Pick your pass and how you'll travel above. The big "
                    "line below is the answer; the cards explain it. Star favorites in the "
                    "sidebar to track them.")
        st.button("Got it", on_click=dismiss_tip)

with st.sidebar:
    st.header("Advanced")
    st.caption(f"Fine tune the \"{style}\" scoring. Changing trip style resets these.")
    base = PRESETS[style]
    # A key per style makes each slider jump to the new style's value when you switch.
    weights = Weights(
        per_inch_fresh=st.slider("Points per inch of fresh snow", 0, 30,
                                 int(base.per_inch_fresh), key=f"{style}_fresh"),
        recent_share=st.slider("How much older snow counts", 0.0, 1.0,
                               base.recent_share, 0.1, key=f"{style}_recent"),
        per_travel_hour=st.slider("Penalty per hour of travel", 0.0, 15.0,
                                  float(base.per_travel_hour), 0.5, key=f"{style}_hours"),
        per_100_dollars=st.slider("Penalty per $100 of trip cost", 0.0, 10.0,
                                  float(base.per_100_dollars), 0.5, key=f"{style}_cost"),
        per_mph_wind=st.slider(f"Penalty per mph of gusts over {WINDY_GUST_MPH}", 0, 10,
                               int(base.per_mph_wind), key=f"{style}_wind"),
        per_inch_rain=st.slider("Penalty per inch of rain", 0, 100,
                                int(base.per_inch_rain), key=f"{style}_rain"),
        per_inch_thin=st.slider(f"Penalty per inch of base under {GOOD_BASE_IN}", 0.0, 5.0,
                                float(base.per_inch_thin), 0.5, key=f"{style}_thin"),
    )
    hide_closed = st.checkbox("Hide resorts not open yet", value=True)

    st.header("Your travel numbers")
    st.caption("Rough estimates. Edit any number; save to keep it next time.")
    resorts = load_resorts()
    edited = st.data_editor(
        resorts[["name", "travel_hours", "trip_cost_usd"]],
        disabled=["name"],
        column_config={
            "name": "Resort",
            "travel_hours": st.column_config.NumberColumn("Hours", min_value=0.5, step=0.5),
            "trip_cost_usd": st.column_config.NumberColumn("Cost", min_value=0, step=50,
                                                           format="$%d"),
        },
        hide_index=True,
    )
    resorts[["travel_hours", "trip_cost_usd"]] = edited[["travel_hours", "trip_cost_usd"]]
    if st.button("Save travel numbers"):
        saved = resorts.copy()
        saved["opening_date"] = saved["opening_date"].map(lambda d: d.isoformat())
        saved.to_csv(RESORTS_FILE, index=False)
        st.success("Saved.")

# Cache on the file's resorts so travel edits don't refetch the weather.
weather, fetched_at = get_weather(load_resorts())

# ---------- Dates and forecast freshness ----------
first_day = date.today()
last_day = weather["date"].max()
weekends = upcoming_weekends(weather)
WHEN_CHOICES = ["This weekend", "Next weekend", "Next 2 weekends", "All 16 days", "Pick dates"]
when = st.segmented_control(
    "When", WHEN_CHOICES,
    default=WHEN_CHOICES[remembered("when", WHEN_CHOICES, "All 16 days")],
) or "All 16 days"  # clicking the selected button again clears it; treat that as all
st.query_params["when"] = when
if when == "This weekend":
    start = end = weekends[0]
elif when == "Next weekend":
    start = end = weekends[min(1, len(weekends) - 1)]
elif when == "Next 2 weekends":
    start, end = weekends[0], weekends[min(1, len(weekends) - 1)]
elif when == "Pick dates":
    picked = st.date_input(
        "Trip dates (a weekend counts if its Saturday falls in this range)",
        value=(first_day, last_day),
        min_value=first_day,
        max_value=last_day,
        format="MM/DD/YYYY",
    )
    # While you're mid selection the calendar returns only the start date.
    start = picked[0] if picked else first_day
    end = picked[1] if len(picked) == 2 else last_day
else:
    start, end = first_day, last_day

col_fresh, col_refresh = st.columns([4, 1], vertical_alignment="center")
col_fresh.caption(f"Forecast updated {fetched_at:%a %I:%M %p}".replace(" 0", " "))
with col_refresh:
    if st.button("🔄 Refresh", help="Get the newest forecast now"):
        get_weather.clear()
        st.rerun()

# ---------- Rank, then filter ----------
ranked = rank_trips(resorts, weather, weights, pass_type, hide_closed)
if not ranked.empty and mode == "Drive only":
    ranked = ranked[ranked["travel"].str.startswith("drive")]
elif not ranked.empty and mode == "Fly only":
    ranked = ranked[ranked["travel"].str.startswith("fly")]
ranked_all_dates = ranked  # kept for "next good chance" when these dates look bad
if not ranked.empty:
    ranked = ranked[(ranked["weekend"] >= start) & (ranked["weekend"] <= end)]

# ---------- Say which resorts are hidden, and why ----------
saturdays = [s for s in upcoming_weekends(weather) if start <= s <= end]
hidden = []
# Narrow step by step, noting what each step hides, so nothing is counted twice.
pool = resorts
if pass_type in ("Ikon", "Ikon Base"):
    hidden.append(f"{(pool['pass'] == 'Epic').sum()} Epic resorts (not on your pass)")
    pool = pool[pool["pass"] == "Ikon"]
if pass_type == "Epic":
    hidden.append(f"{(pool['pass'] == 'Ikon').sum()} Ikon resorts (not on your pass)")
    pool = pool[pool["pass"] == "Epic"]
if mode != "Drive or fly":
    keep = "drive" if mode == "Drive only" else "fly"
    dropped = (pool["travel_mode"] != keep).sum()
    hidden.append(f"{dropped} {'fly' if keep == 'drive' else 'drive'} resorts")
    pool = pool[pool["travel_mode"] == keep]
if pass_type == "Ikon Base":
    left_out = pool[pool["ikon_base"] != "yes"]
    if len(left_out):
        hidden.append("Not on Ikon Base: " + ", ".join(left_out["name"]))
    blacked = [s for s in saturdays if in_blackout(s - timedelta(days=1), s + timedelta(days=1))]
    if blacked:
        hidden.append("Ikon Base blackout weekends: " + ", ".join(f"{s:%b %d}" for s in blacked))
if hide_closed and saturdays:
    not_open = pool[pool["opening_date"] > max(saturdays)]
    if len(not_open):
        hidden.append("Not open yet: " + ", ".join(
            f"{r.name} (opens {r.opening_date:%b %d})" for r in not_open.itertuples()))

if ranked.empty:
    st.info("No trips match these choices. Try another pass, travel option, or wider dates.")
    if hidden:
        st.caption("Hidden: " + " · ".join(hidden))
    st.stop()

# Columns every table and card uses.
ranked = ranked.copy()
ranked["verdict"] = ranked["score"].map(verdict)
ranked["why"] = ranked.apply(why, axis=1)
ranked["weekend_label"] = ranked["weekend"].map(lambda d: d.strftime("%a %b %d"))
resorts["resort"] = resorts["name"] + ", " + resorts["state"]
ranked = ranked.merge(
    resorts[["resort", "name", "state", "travel_mode", "airport", "latitude", "longitude"]],
    on="resort",
)
ranked["snow_report"] = [snow_report_link(n, s) for n, s in zip(ranked["name"], ranked["state"])]
ranked = add_history(ranked, load_history())

# Each resort's best weekend, best first.
best_per_resort = ranked.drop_duplicates("resort").reset_index(drop=True)
total_by_resort = weather.groupby("name")["snowfall_in"].sum().round(1)
best_per_resort["total_snow_in"] = best_per_resort["name"].map(total_by_resort)

# ---------- The one line answer ----------
top = best_per_resort.iloc[0]
if top["score"] >= MAYBE_SCORE:
    st.markdown(f"## {weekend_phrase(top['weekend'])}: {top['resort']}")
    st.markdown(f"{top['verdict']} · {top['quality']} · {top['travel']}")
else:
    phrase = weekend_phrase(top["weekend"])
    st.markdown("## Stay home this weekend" if phrase == "This weekend"
                else "## Nothing worth the trip in these dates")
    # Look past the chosen dates for the next weekend that is at least a Maybe.
    later = ranked_all_dates[(ranked_all_dates["score"] >= MAYBE_SCORE)
                             & (ranked_all_dates["weekend"] > end)]
    if len(later):
        nxt = later.sort_values(["weekend", "score"], ascending=[True, False]).iloc[0]
        st.markdown(f"Next good chance: **{nxt['resort']}**, weekend of {nxt['weekend']:%b %d} "
                    f"({verdict(nxt['score'])}, {nxt['fresh_snow_in']} in of fresh snow).")
    else:
        st.markdown("No good chance in the 16 day forecast yet. Check back after the next storm.")
if hidden:
    st.caption("Hidden: " + " · ".join(hidden))

with st.expander("📤 Share this trip"):
    share = (f"Ski trip idea: {top['resort']}, {top['weekend_label']} weekend. "
             f"{top['verdict'][2:]}: {top['fresh_snow_in']} in of fresh snow, "
             f"gusts to {top['max_gust_mph']:g} mph, {top['travel']} from {home_city}, "
             f"about ${top['trip_cost_usd']:,}. Snow report: {top['snow_report']}")
    st.caption("Copy with the button in the corner, then paste into a text or email.")
    st.code(share, language=None, wrap_lines=True)


def focus_on(resort_label, name):
    """Show this resort in Compare and Snow charts. Runs before the page redraws."""
    st.session_state["compare_first"] = resort_label
    st.session_state["daily_pick"] = name
    st.session_state["storm_anchor"] = name
    st.session_state["focus_note"] = f"Showing {resort_label} in Compare and Snow charts below."


st.subheader("⭐ Best bets")
for column, (_, trip) in zip(st.columns(3), best_per_resort.head(3).iterrows()):
    with column.container(border=True):
        st.markdown(f"**{trip['resort']}**  \n{trip['weekend_label']} weekend")
        st.markdown(f"### {trip['verdict']}",
                    help=f"Score {trip['score']:g}: {trip['why']}. Gusts to "
                         f"{trip['max_gust_mph']:g} mph, {trip['rain_in']:g} in of rain. "
                         f"Forecast {trip['forecast']}.")
        st.write(f"❄️ {trip['fresh_snow_in']} in fresh snow · {trip['quality']}")
        if trip["history"]:
            st.caption(f"📈 {trip['history']}")
        # Friday to Sunday at a glance: sky, high and low.
        days = weather[(weather["name"] == trip["name"])
                       & (weather["date"] >= trip["weekend"] - timedelta(days=1))
                       & (weather["date"] <= trip["weekend"] + timedelta(days=1))]
        # Two trailing spaces before \n make a line break in Markdown.
        st.caption("Sky, high / low")
        st.markdown("  \n".join(
            f"{d.date:%a} {sky_icon(d.weather_code)} {d.high_f:.0f}° / {d.low_f:.0f}°"
            for d in days.itertuples()))
        st.write(f"🧳 {trip['travel']} · about ${trip['trip_cost_usd']:,}")
        label, url = travel_link(trip, trip["weekend"], home_airport, home_city)
        st.markdown(f"[{label}]({url}) · [📋 Snow report]({trip['snow_report']})")
        st.button("🔍 Details", key=f"focus_{trip['resort']}", on_click=focus_on,
                  args=(trip["resort"], trip["name"]))
if "focus_note" in st.session_state:
    st.success(st.session_state.pop("focus_note"))

if favorites:
    st.markdown("**⭐ Your favorites**")
    best_by_name = best_per_resort.set_index("name")
    for name in favorites:
        if name in best_by_name.index:
            f = best_by_name.loc[name]
            st.markdown(f"**{name}**: {f['verdict']}, {f['weekend_label']} · "
                        f"{f['fresh_snow_in']} in fresh · {f['quality']} · {f['travel']}")
        else:
            st.markdown(f"**{name}**: hidden by your choices (see Hidden above)")

if has_api_key():
    top_csv = ranked.head(8)[["resort", "weekend_label", "score", "fresh_snow_in",
                              "recent_snow_in", "base_in", "max_gust_mph", "rain_in",
                              "travel", "trip_cost_usd", "forecast"]].to_csv(index=False)
    try:
        with st.spinner("Asking Claude for a plain English pick..."):
            st.info(f"**Claude's take:** {get_summary(top_csv)}")
    except RuntimeError as error:
        st.warning(str(error))
# Without a key the section stays hidden; the README explains how to turn it on.

with st.expander("How scoring works"):
    st.markdown(SCORING_EXPLAINED)

# ---------- Map ----------
st.subheader("🗺️ Map")
st.caption("Bigger circle = more fresh snow. Green = top 3, orange = drive, blue = fly, "
           "white ring = favorite. Hover a circle for details.")
MAP_VIEWS = {  # where to center the map, and how close to zoom
    "All": pdk.ViewState(latitude=40, longitude=-98, zoom=3),
    "East": pdk.ViewState(latitude=40, longitude=-76.5, zoom=4.1),  # Raleigh to Maine
    "West": pdk.ViewState(latitude=41, longitude=-113, zoom=4.2),
}
map_view = st.segmented_control("Map view", list(MAP_VIEWS), default="All",
                                label_visibility="collapsed") or "All"
map_data = best_per_resort.copy()
GREEN, ORANGE, BLUE = [29, 185, 84], [245, 155, 35], [80, 155, 245]  # theme colors
map_data["color"] = [
    GREEN if rank < 3 else ORANGE if travel.startswith("drive") else BLUE
    for rank, travel in zip(range(len(map_data)), map_data["travel"])
]
# Favorites get a white ring; everyone else none.
map_data["ring"] = [[255, 255, 255] if n in favorites else [0, 0, 0, 0] for n in map_data["name"]]
# Radius in meters: a floor so dry resorts still show, plus 4 km per inch.
map_data["radius"] = 20000 + map_data["fresh_snow_in"] * 4000
# Later rows draw on top, so reverse the order to put the top picks above their neighbors.
map_data = map_data.iloc[::-1]
layers = [pdk.Layer(
    "ScatterplotLayer",
    data=map_data.drop(columns=["weekend"]),
    get_position=["longitude", "latitude"],
    get_radius="radius",
    get_fill_color="color",
    get_line_color="ring",
    stroked=True,
    line_width_min_pixels=2,
    opacity=0.7,
    radius_min_pixels=5,  # stay visible when zoomed out
    pickable=True,
)]
if home_city == DEFAULT_HOME:  # we only know where Raleigh is on the map
    layers.append(pdk.Layer("ScatterplotLayer", data=[RALEIGH],
                            get_position=["longitude", "latitude"],
                            get_radius=25000, get_fill_color=[255, 255, 255]))
st.pydeck_chart(pdk.Deck(
    initial_view_state=MAP_VIEWS[map_view],
    layers=layers,
    tooltip={"text": "{resort}: {verdict}\n{weekend_label}\n"
                     "Fresh snow: {fresh_snow_in} in\nGusts: {max_gust_mph} mph\n{travel}"},
))

tab_rank, tab_compare, tab_snow = st.tabs(
    ["📋 Ranking", "⚖️ Compare", "❄️ Snow charts"])

# ---------- Ranking ----------
help_config = {name: st.column_config.Column(help=text) for name, text in COLUMN_HELP.items()}
help_config["Trip cost"] = st.column_config.NumberColumn(format="$%d")

with tab_rank:
    st.caption("Each resort at its best weekend for your choices. Hover a column name for "
               "help. Click a row's checkbox to see that resort in Compare and Snow charts.")
    ranking = best_per_resort.copy()
    ranking.insert(0, "rank", range(1, len(ranking) + 1))
    ranking["fav"] = ranking["name"].map(lambda n: "⭐" if n in favorites else "")
    ranking_columns = ["rank", "fav", "verdict", "quality", "resort", "pass", "weekend_label", "score", "why",
                       "fresh_snow_in", "total_snow_in", "base_in", "max_gust_mph", "rain_in",
                       "travel", "trip_cost_usd", "forecast", "history", "snow_report"]
    event = st.dataframe(
        ranking[ranking_columns].rename(columns=DISPLAY_NAMES),
        width="stretch",
        height=35 * (len(ranking) + 1) + 3,  # about 35 pixels per row, so every resort shows
        hide_index=True,
        column_config={**help_config,
                       "Snow report": st.column_config.LinkColumn(display_text="Open")},
        on_select="rerun",
        selection_mode="single-row",
    )
    rows_picked = event.selection.rows
    # Only act when the pick changes, so it doesn't override later choices in Compare.
    if rows_picked and rows_picked != st.session_state.get("last_row_pick"):
        row = ranking.iloc[rows_picked[0]]
        st.session_state["compare_first"] = row["resort"]
        st.session_state["daily_pick"] = row["name"]
        st.session_state["storm_anchor"] = row["name"]
        st.info(f"Showing {row['resort']} in Compare and Snow charts.")
    st.session_state["last_row_pick"] = rows_picked
    with st.expander("Every trip, every weekend"):
        trip_columns = ["verdict", "resort", "weekend_label", "score", "why", "fresh_snow_in",
                        "recent_snow_in", "base_in", "max_gust_mph", "rain_in", "travel",
                        "trip_cost_usd", "forecast"]
        st.dataframe(ranked[trip_columns].rename(columns=DISPLAY_NAMES), width="stretch",
                     hide_index=True, column_config=help_config)

# ---------- Compare two resorts ----------
with tab_compare:
    names = best_per_resort["resort"].tolist()
    if len(names) < 2:
        st.info("Only one resort matches your choices, so there's nothing to compare.")
    else:
        # Forget a remembered pick that your current filters no longer show.
        for key in ("compare_first", "compare_second"):
            if st.session_state.get(key) not in names:
                st.session_state.pop(key, None)
        pick_a, pick_b = st.columns(2)
        # Defaults go into Session State, not index=, so a focus pick can replace them.
        st.session_state.setdefault("compare_first", names[0])
        first = pick_a.selectbox("First resort", names, key="compare_first")
        others = [n for n in names if n != first]
        if st.session_state.get("compare_second") not in others:
            st.session_state["compare_second"] = others[0]
        second = pick_b.selectbox("Second resort", others, key="compare_second")
        a = best_per_resort.set_index("resort").loc[first]
        b = best_per_resort.set_index("resort").loc[second]
        rows = [
            ("Verdict", a["verdict"], b["verdict"]),
            ("Best weekend", a["weekend_label"], b["weekend_label"]),
            ("Score", f"{a['score']:g}", f"{b['score']:g}"),
            ("Snow", a["quality"], b["quality"]),
            ("Fresh snow", f"{a['fresh_snow_in']} in", f"{b['fresh_snow_in']} in"),
            ("Snow week before", f"{a['recent_snow_in']} in", f"{b['recent_snow_in']} in"),
            ("Modeled base", f"{a['base_in']:g} in", f"{b['base_in']:g} in"),
            ("Max gust", f"{a['max_gust_mph']:g} mph", f"{b['max_gust_mph']:g} mph"),
            ("Rain", f"{a['rain_in']:g} in", f"{b['rain_in']:g} in"),
            ("Travel", a["travel"], b["travel"]),
            ("Trip cost", f"${a['trip_cost_usd']:,}", f"${b['trip_cost_usd']:,}"),
            ("Forecast", a["forecast"], b["forecast"]),
        ]
        st.table({"": [r[0] for r in rows], first: [r[1] for r in rows],
                  second: [r[2] for r in rows]})
        winner = first if a["score"] >= b["score"] else second
        gap = abs(a["score"] - b["score"])
        st.markdown(f"**{winner}** wins by {gap:g} points.")

# ---------- Snow charts ----------
with tab_snow:
    st.markdown("**Running snow total**")
    st.caption(
        f"Snow added up day by day, from {weather['date'].min():%b %d} (7 days ago) "
        f"through {weather['date'].max():%b %d}. A steep climb means a storm."
    )
    # cumsum adds each day's snow to the total so far, separately for each resort.
    weather = weather.sort_values(["name", "date"])
    weather["running_total_in"] = weather.groupby("name")["snowfall_in"].cumsum().round(1)
    defaults = best_per_resort["name"].head(5).tolist()
    focus = st.session_state.get("daily_pick")
    if focus and focus not in defaults:
        defaults.append(focus)  # include the resort you clicked Details on

    # Storm area button: swap the chart to one resort and its neighbors, which
    # usually get the same storms, to see which one got the most snow.
    st.session_state.setdefault("storm_anchor", focus or defaults[0])
    near_col, show_col, reset_col = st.columns([3, 2, 1], vertical_alignment="bottom")
    near_col.selectbox("Storm area around", resorts["name"], key="storm_anchor")
    if show_col.button("🌨️ Show storm area", width="stretch",
                       help=f"This resort plus every resort within {STORM_AREA_KM} km. "
                            "Resorts that close usually get the same storms."):
        st.session_state["storm_list"] = storm_area(resorts, st.session_state["storm_anchor"])
    if reset_col.button("↩️ Top 5", width="stretch", help="Back to the top 5 trips."):
        st.session_state.pop("storm_list", None)

    storm_list = st.session_state.get("storm_list")
    if storm_list and len(storm_list) == 1:
        st.caption(f"No other resort within {STORM_AREA_KM} km of {storm_list[0]}.")
    elif storm_list:
        st.caption(f"Storm area: {', '.join(storm_list)}.")
    chosen = st.multiselect("Resorts", resorts["name"].tolist(), default=storm_list or defaults)
    if chosen:
        # One column per resort, one row per day: the shape line_chart wants.
        totals = weather.pivot(index="date", columns="name", values="running_total_in")
        st.line_chart(totals[chosen], y_label="inches")

    st.markdown("**Daily forecast**")
    st.session_state.setdefault("daily_pick", best_per_resort["name"].iloc[0])
    pick = st.selectbox("Resort", resorts["name"], key="daily_pick")
    daily = weather[weather["name"] == pick]
    left, right = st.columns(2)
    with left:
        st.caption("Snowfall (in)")
        st.bar_chart(daily, x="date", y="snowfall_in", y_label="")
    with right:
        st.caption("Max wind gust (mph)")
        st.bar_chart(daily, x="date", y="wind_gust_mph", y_label="")

st.caption("Weather: Open Meteo. Opening dates as of Nov 18, 2026; check the resort before you book.")
