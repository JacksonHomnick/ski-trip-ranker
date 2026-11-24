"""Ask Claude for a short plain English pick from the top of the ranking.

Needs an Anthropic API key. Put ANTHROPIC_API_KEY=... in a file named .env in
this folder (it is ignored by git), or set it in your shell.
"""

import os
from pathlib import Path

import anthropic

MODEL = "claude-opus-5-5"
ENV_FILE = Path(__file__).parent / ".env"

INSTRUCTIONS = (
    "You help a skier in Raleigh, NC pick a ski weekend. You get the top trips from a "
    "ranking table. Write exactly two sentences in plain English: the pick and why "
    "(snow, weather, travel), then the best backup or a warning worth knowing, such as "
    "high wind, rain, a thin base, or a rough long range forecast. Use only the numbers "
    "in the table. No bullet points, no headings."
)


def load_env_file():
    """Copy KEY=value lines from .env into the environment, without overwriting."""
    if not ENV_FILE.exists():
        return
    for line in ENV_FILE.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"'))


def has_api_key():
    load_env_file()
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def write_summary(top_trips_csv):
    """Return Claude's two sentence pick, or raise a friendly error message."""
    load_env_file()
    client = anthropic.Anthropic()
    try:
        response = client.beta.messages.create(
            model=MODEL,
            max_tokens=16000,
            system=INSTRUCTIONS,
            # A short summary needs little thinking; low effort keeps it quick and cheap.
            output_config={"effort": "low"},
            # If Claude declines, the API retries on a fallback model in the same call.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": f"Top trips:\n{top_trips_csv}"}],
        )
    except anthropic.AuthenticationError:
        raise RuntimeError("Claude rejected the API key. Check ANTHROPIC_API_KEY in .env.")
    except anthropic.RateLimitError:
        raise RuntimeError("Claude is rate limiting requests. Try again in a minute.")
    except anthropic.APIStatusError as error:
        raise RuntimeError(f"Claude returned an error ({error.status_code}): {error.message}")
    except anthropic.APIConnectionError:
        raise RuntimeError("Could not reach Claude. Check your internet connection.")

    if response.stop_reason == "refusal":
        raise RuntimeError("Claude declined to write a summary for this table.")
    return next((block.text for block in response.content if block.type == "text"), "")
