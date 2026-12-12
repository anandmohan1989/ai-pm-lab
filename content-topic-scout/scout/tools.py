"""Step 2, piece 2: describing tools to the model.

The model never sees your Python code. It only sees these definitions:
a name, a description, and the inputs it is allowed to send.
When it decides to use a tool, it replies with the tool's name and inputs,
and YOUR code (run_tool below) does the actual work.
"""

import datetime as dt
import json

from scout.calendar_tool import get_finance_calendar
from scout.memory import DB_FILE, get_past_topics

# ---------------------------------------------------------------------------
# Tool 1: web search. Anthropic runs this one on its side.
# You only switch it on and set limits. No Python function is needed.
# ---------------------------------------------------------------------------
WEB_SEARCH_TOOL = {
    "type": "web_search_20260209",  # a built-in tool type, not one you define
    "name": "web_search",
    "max_uses": 10,  # cap on searches per request, to keep cost under control
    "user_location": {"type": "approximate", "country": "IN", "timezone": "Asia/Kolkata"},  # results for India
}

# ---------------------------------------------------------------------------
# Tool 2: the finance calendar. YOUR code runs this one.
# ---------------------------------------------------------------------------
CALENDAR_TOOL = {
    "name": "get_finance_calendar",
    # The description is the most important part: it tells the model WHEN to call the tool,
    # not just what it does.
    "description": (
        "Look up upcoming and recent Indian personal-finance dates from the creator's own calendar: "
        "tax deadlines, budget dates, small-savings rate announcements, pension and retiree deadlines. "
        "Call this FIRST, before searching the web, whenever you are planning topics for a given week. "
        "Each event has a 'confidence' field: 'fixed' dates can be stated as fact, 'typical' dates are usual "
        "but can shift, and 'check' dates must be verified with a web search before you rely on them."
    ),
    "strict": True,  # guarantees the inputs match the schema below
    "input_schema": {
        "type": "object",
        "properties": {
            "days_ahead": {
                "type": "integer",
                "description": "How many days into the future to look. Use 30 for this week's ideas, up to 90 to plan further ahead.",
            },
            "days_back": {
                "type": "integer",
                "description": "How many days into the past to look, for deadlines that just passed. Usually 7.",
            },
        },
        "required": ["days_ahead", "days_back"],
        "additionalProperties": False,
    },
    # Note what is NOT here: `today`. The model doesn't choose the date; your code supplies it.
}

# ---------------------------------------------------------------------------
# Tool 3 (Step 4): memory. YOUR code runs this one too, reading data/memory.db.
# ---------------------------------------------------------------------------
MEMORY_TOOL = {
    "name": "get_past_topics",
    "description": (
        "Look up the reel topics you suggested to this creator in earlier runs, newest first, "
        "with the creator's latest rating of each: 'up' (liked), 'down' (disliked, with a reason), "
        "'made' (they recorded the reel), or null (not rated yet). "
        "Call this before you choose your final topics. Use it to avoid repeating an idea, even "
        "one worded differently, and to learn from the ratings and reasons what this creator wants."
    ),
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "days_back": {
                "type": "integer",
                "description": "How many days of history to look at. Usually 60.",
            },
        },
        "required": ["days_back"],
        "additionalProperties": False,
    },
}

TOOLS = [WEB_SEARCH_TOOL, CALENDAR_TOOL, MEMORY_TOOL]


def run_tool(name: str, tool_input: dict, today: dt.date, db_file=DB_FILE) -> str:
    """Run the tool the model asked for and return the result as text.

    The agent loop (piece 3) calls this. Only tools YOUR code runs go through here;
    web search never does, because Anthropic runs it.
    db_file (Step 5): which memory to read. Evals pass a test copy; normal runs use the real one.
    """
    if name == "get_finance_calendar":
        # Clamp the inputs. Even with strict schemas, never trust tool inputs blindly.
        days_ahead = max(0, min(int(tool_input["days_ahead"]), 120))
        days_back = max(0, min(int(tool_input["days_back"]), 30))
        events = get_finance_calendar(today, days_ahead=days_ahead, days_back=days_back)
        return json.dumps({"today": today.isoformat(), "events": events}, ensure_ascii=False)

    if name == "get_past_topics":
        days_back = max(1, min(int(tool_input["days_back"]), 365))
        topics = get_past_topics(today, days_back=days_back, db_file=db_file)
        return json.dumps({"today": today.isoformat(), "days_back": days_back, "topics": topics},
                          ensure_ascii=False)

    # The model asked for a tool we don't have. Say so instead of crashing; the loop marks it as an error.
    raise ValueError(f"Unknown tool: {name}")
