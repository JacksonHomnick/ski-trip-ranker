"""Storm alerts: tell me when a ski weekend scores high enough to go.

Run it by hand:
    python alerts.py
or on a schedule (see README). Each trip alerts once, tracked in alerts_sent.json.

Always shows a Mac notification. Also sends an email if these are set in .env:
    SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, ALERT_TO
To get a text instead, set ALERT_TO to your carrier's email to text address
(for example 9195551234@vtext.com on Verizon).
"""

import argparse
import json
import os
import smtplib
import subprocess
from email.message import EmailMessage
from pathlib import Path

from forecast import fetch_weather, load_resorts
from ranker import PASSES, rank_trips
from summary import load_env_file

SENT_FILE = Path(__file__).parent / "alerts_sent.json"


def already_sent():
    if SENT_FILE.exists():
        return set(json.loads(SENT_FILE.read_text()))
    return set()


def remember(keys):
    SENT_FILE.write_text(json.dumps(sorted(keys), indent=2))


def notify_mac(title, body):
    """Show a macOS notification. Does nothing on other systems."""
    script = f"display notification {json.dumps(body)} with title {json.dumps(title)}"
    subprocess.run(["osascript", "-e", script], check=False)


def send_email(subject, body):
    """Send an email if SMTP settings exist in .env. Returns True if sent."""
    needed = ["SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "ALERT_TO"]
    if not all(os.environ.get(key) for key in needed):
        return False
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = os.environ["SMTP_USER"]
    message["To"] = os.environ["ALERT_TO"]
    message.set_content(body)
    port = int(os.environ.get("SMTP_PORT", "587"))
    with smtplib.SMTP(os.environ["SMTP_HOST"], port, timeout=30) as server:
        server.starttls()
        server.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        server.send_message(message)
    return True


def main():
    parser = argparse.ArgumentParser(description="Alert on great ski weekends.")
    parser.add_argument("--threshold", type=float, default=100,
                        help="alert when a trip scores at least this (default 100)")
    parser.add_argument("--pass", dest="pass_type", default="Ikon", choices=PASSES)
    parser.add_argument("--drive-only", action="store_true")
    args = parser.parse_args()

    load_env_file()
    resorts = load_resorts()
    ranked = rank_trips(resorts, fetch_weather(resorts), pass_type=args.pass_type)
    if ranked.empty:
        print("No trips in the forecast window.")
        return
    if args.drive_only:
        ranked = ranked[ranked["travel"].str.startswith("drive")]

    # Only alert on reliable forecasts, so a 2 week guess doesn't send you packing.
    hits = ranked[(ranked["score"] >= args.threshold) & (ranked["forecast"] == "reliable")]

    sent = already_sent()
    new_hits = [row for row in hits.itertuples()
                if f"{row.resort}|{row.weekend}" not in sent]
    if not new_hits:
        print(f"No new trips at or above {args.threshold:g}.")
        return

    lines = [
        f"{row.resort}, weekend of {row.weekend:%b %d}: {row.fresh_snow_in} in fresh, "
        f"gusts {row.max_gust_mph:g} mph, {row.travel}, score {row.score:g}"
        for row in new_hits
    ]
    body = "\n".join(lines)
    title = f"Ski alert: {new_hits[0].resort} looks great"

    notify_mac(title, lines[0])
    emailed = send_email(title, body)
    print(body)
    print("Email sent." if emailed else "No email settings, so Mac notification only.")

    remember(sent | {f"{row.resort}|{row.weekend}" for row in new_hits})


if __name__ == "__main__":
    main()
