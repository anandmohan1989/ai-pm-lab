"""Step 4, piece 3: rate topics 👍 / 👎 / made, from the terminal.

Your ratings go into the feedback table in data/memory.db. The agent reads them
(piece 4) to learn what you like, and in Step 6 they become the answer key
for the LLM judge. So the REASON matters as much as the verdict.

Run with:  uv run python -m scout.feedback                  # the latest run's topics
           uv run python -m scout.feedback --unrated        # every topic you haven't rated yet
           uv run python -m scout.feedback --run fec8b237   # one specific run
"""

import argparse
import json
import textwrap
from pathlib import Path

from scout.memory import DB_FILE, add_feedback, get_topics, latest_run_id

CHOICES = {"u": "up", "d": "down", "m": "made"}
ICONS = {"up": "👍", "down": "👎", "made": "🎬"}


def wrap(label: str, text: str | None) -> str:
    return textwrap.fill(text or "-", width=100, initial_indent=f"   {label:<8} ", subsequent_indent=" " * 12)


def show_topic(topic: dict, i: int, n: int) -> None:
    sources = json.loads(topic["sources"] or "[]")
    print(f"\n[{i}/{n}]  #{topic['id']}  {topic['title']}")
    print(f"   {topic['suggested_on']} · {topic['prompt_version']} · {topic['timeliness']} · "
          f"{topic['pillar']} · {topic['format']} · {len(sources)} sources")
    print(wrap("hook:", topic["hook"]))
    print(wrap("angle:", topic["angle"]))
    print(wrap("why now:", topic["why_now"]))
    if topic["verdict"]:
        print(f"   already rated: {ICONS[topic['verdict']]} {topic['reason'] or ''}  (a new rating replaces it)")


def ask_verdict() -> str | None:
    """Returns 'up' / 'down' / 'made', None to skip, or 'quit'."""
    while True:
        answer = input("   [u]p 👍  [d]own 👎  [m]ade 🎬  [s]kip  [q]uit > ").strip().lower()[:1]
        if answer in CHOICES:
            return CHOICES[answer]
        if answer == "s":
            return None
        if answer == "q":
            return "quit"
        print("   type u, d, m, s or q")


def ask_reason(verdict: str) -> str:
    reason = input("   why? > ").strip()
    # A 👎 without a reason teaches nothing: "bad" could mean wrong audience, done before, or boring.
    while verdict == "down" and not reason:
        reason = input("   a 👎 needs a reason (e.g. 'done to death', 'not for retirees') > ").strip()
    return reason


def main():
    parser = argparse.ArgumentParser(description="Rate suggested topics.")
    parser.add_argument("--run", help="rate this run's topics (default: the latest run)")
    parser.add_argument("--unrated", action="store_true", help="rate every topic you haven't rated yet")
    parser.add_argument("--db", type=Path, default=DB_FILE, help=argparse.SUPPRESS)  # for testing
    args = parser.parse_args()

    if args.unrated:
        topics = get_topics(run_id=args.run, unrated_only=True, db_file=args.db)
    else:
        run_id = args.run or latest_run_id(args.db)
        topics = get_topics(run_id=run_id, db_file=args.db) if run_id else []
    if not topics:
        print("Nothing to rate.")
        return

    rated = 0
    try:
        for i, topic in enumerate(topics, 1):
            show_topic(topic, i, len(topics))
            verdict = ask_verdict()
            if verdict == "quit":
                break
            if verdict is None:
                continue
            # Saved straight away, one rating at a time: quitting halfway loses nothing.
            add_feedback(topic["id"], verdict, ask_reason(verdict), db_file=args.db)
            rated += 1
    except (KeyboardInterrupt, EOFError):  # Ctrl+C or Ctrl+D: stop quietly, keep what's saved
        print()
    print(f"\nsaved {rated} rating(s)")


if __name__ == "__main__":
    main()
