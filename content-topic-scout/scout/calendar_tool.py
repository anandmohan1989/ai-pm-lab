"""The finance calendar: a plain Python function that the agent will call as a tool (Step 2).

It knows nothing about AI. It reads data/finance_calendar.json and returns the
events near a given date. Making it a tool happens in the next piece.

Try it on its own:  uv run python -m scout.calendar_tool
"""

import datetime as dt
import json
from pathlib import Path

CALENDAR_FILE = Path(__file__).parent.parent / "data" / "finance_calendar.json"


def get_finance_calendar(today: dt.date, days_ahead: int = 30, days_back: int = 7) -> list[dict]:
    """Return calendar events from `days_back` days ago to `days_ahead` days from now, soonest first.

    Recent past events are included on purpose: "you just missed X, here's what to do"
    is a good reel too.
    """
    events = json.loads(CALENDAR_FILE.read_text())
    start = today - dt.timedelta(days=days_back)
    end = today + dt.timedelta(days=days_ahead)

    nearby = []
    for event in events:
        date = dt.date.fromisoformat(event["date"])
        if start <= date <= end:
            # Tell the model how far away it is, so it doesn't have to work out dates itself.
            nearby.append({**event, "days_from_today": (date - today).days})

    return sorted(nearby, key=lambda e: e["date"])


if __name__ == "__main__":
    for e in get_finance_calendar(dt.date.today()):
        print(f"{e['date']}  ({e['days_from_today']:+d} days)  [{e['confidence']}]  {e['event']}")
