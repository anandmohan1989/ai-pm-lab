"""Step 4, piece 1: long-term memory in SQLite.

Two tables in one file, data/memory.db:
  topics    every topic the agent has suggested     (written by YOUR code after each run)
  feedback  your verdict on a topic: up/down/made   (written by YOU, via feedback.py later)

Like calendar_tool.py, this knows nothing about AI. Piece 4 turns
get_past_topics into a tool the agent can call.

Try it on its own:  uv run python -m scout.memory
(The demo uses a throwaway database, so your real memory stays clean.)
"""

import datetime as dt
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DB_FILE = Path(__file__).parent.parent / "data" / "memory.db"

VERDICTS = ("up", "down", "made")  # 👍, 👎, and "I actually made this reel"

# IF NOT EXISTS: safe to run every time. The first connection creates the tables.
SCHEMA = """
CREATE TABLE IF NOT EXISTS topics (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id         TEXT NOT NULL,
    suggested_on   TEXT NOT NULL,     -- the run's 'today', YYYY-MM-DD
    prompt_version TEXT,
    title          TEXT NOT NULL,
    hook           TEXT,
    angle          TEXT,
    why_now        TEXT,
    timeliness     TEXT,
    pillar         TEXT,
    audience       TEXT,
    format         TEXT,
    sources        TEXT,              -- a JSON list; SQLite has no list type
    UNIQUE (run_id, title)            -- saving the same run twice adds nothing
);

CREATE TABLE IF NOT EXISTS feedback (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    topic_id   INTEGER NOT NULL REFERENCES topics(id),
    verdict    TEXT NOT NULL CHECK (verdict IN ('up', 'down', 'made')),
    reason     TEXT,
    created_at TEXT NOT NULL
);
"""


@contextmanager
def open_db(db_file: Path = DB_FILE):
    """Open the database, make sure the tables exist, commit on success, always close."""
    db_file.parent.mkdir(exist_ok=True)
    conn = sqlite3.connect(db_file)
    conn.row_factory = sqlite3.Row             # rows behave like dicts: row["title"]
    conn.execute("PRAGMA foreign_keys = ON")   # SQLite skips REFERENCES checks unless asked
    conn.executescript(SCHEMA)
    try:
        with conn:  # one transaction: all of it is saved, or none of it
            yield conn
    finally:
        conn.close()


def save_topics(record: dict, db_file: Path = DB_FILE) -> int:
    """Save every topic from a run record (agent or baseline). Returns how many were new."""
    rows = [
        (record["run_id"], record["today"], record.get("prompt_version"),
         t["title"], t.get("hook"), t.get("angle"), t.get("why_now"), t.get("timeliness"),
         t.get("pillar"), t.get("audience"), t.get("format"),
         json.dumps(t.get("sources", []), ensure_ascii=False))
        for t in record["report"]["topics"]
    ]
    with open_db(db_file) as conn:
        before = conn.total_changes
        conn.executemany(
            """INSERT OR IGNORE INTO topics
               (run_id, suggested_on, prompt_version, title, hook, angle, why_now,
                timeliness, pillar, audience, format, sources)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            rows,  # ? placeholders, never f-strings: the values can't break the SQL
        )
        return conn.total_changes - before


def get_past_topics(today: dt.date, days_back: int = 60, db_file: Path = DB_FILE) -> list[dict]:
    """Topics suggested in the last `days_back` days, newest first, each with your latest verdict.

    Only the fields the agent needs to spot a repeat are returned. Every field
    returned here costs tokens on every run once this becomes a tool.
    """
    start = today - dt.timedelta(days=days_back)
    with open_db(db_file) as conn:
        rows = conn.execute(
            """SELECT t.id, t.suggested_on, t.title, t.angle, t.pillar, t.format, t.timeliness,
                      f.verdict, f.reason
               FROM topics t
               -- the most recent feedback for each topic, if there is any
               LEFT JOIN feedback f ON f.id = (SELECT MAX(id) FROM feedback WHERE topic_id = t.id)
               WHERE t.suggested_on BETWEEN ? AND ?
               ORDER BY t.suggested_on DESC, t.id""",
            (start.isoformat(), today.isoformat()),
        ).fetchall()

    topics = []
    for row in rows:
        topic = dict(row)
        # Like the calendar: tell the model how long ago, so it doesn't do date maths.
        topic["days_ago"] = (today - dt.date.fromisoformat(row["suggested_on"])).days
        topics.append(topic)
    return topics


def latest_run_id(db_file: Path = DB_FILE) -> str | None:
    """The run whose topics were saved most recently (None if memory is empty)."""
    with open_db(db_file) as conn:
        row = conn.execute("SELECT run_id FROM topics ORDER BY id DESC LIMIT 1").fetchone()
    return row["run_id"] if row else None


def get_topics(run_id: str | None = None, unrated_only: bool = False,
               db_file: Path = DB_FILE) -> list[dict]:
    """Full topic rows with your latest verdict, for rating (feedback.py) rather than for the agent.

    Filter by one run, to topics you haven't rated yet, or both.
    """
    conditions, params = [], []
    if run_id:
        conditions.append("t.run_id = ?")
        params.append(run_id)
    if unrated_only:
        conditions.append("NOT EXISTS (SELECT 1 FROM feedback WHERE topic_id = t.id)")
    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""  # fixed text only; values go in params

    with open_db(db_file) as conn:
        rows = conn.execute(
            f"""SELECT t.*, f.verdict, f.reason
                FROM topics t
                LEFT JOIN feedback f ON f.id = (SELECT MAX(id) FROM feedback WHERE topic_id = t.id)
                {where}
                ORDER BY t.id""",
            params,
        ).fetchall()
    return [dict(row) for row in rows]


def add_feedback(topic_id: int, verdict: str, reason: str = "", db_file: Path = DB_FILE) -> None:
    """Record your verdict on a topic. A topic can be rated again; the latest rating counts."""
    if verdict not in VERDICTS:
        raise ValueError(f"verdict must be one of {VERDICTS}, not {verdict!r}")
    with open_db(db_file) as conn:
        conn.execute(
            "INSERT INTO feedback (topic_id, verdict, reason, created_at) VALUES (?, ?, ?, ?)",
            (topic_id, verdict, reason.strip(), dt.datetime.now().isoformat(timespec="seconds")),
        )


if __name__ == "__main__":
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        demo_db = Path(tmp) / "demo.db"
        fake_run = {
            "run_id": "demo0001", "today": "2026-12-03", "prompt_version": "demo",
            "report": {"topics": [
                {"title": "Missed your life certificate? Fix it this week", "angle": "Pension paused, not cancelled",
                 "pillar": "banking_and_payments", "format": "checklist", "timeliness": "this_week", "sources": []},
                {"title": "Digital arrest: one number that saves you", "angle": "Hang up, dial 1930",
                 "pillar": "scams_and_safety", "format": "story", "timeliness": "breaking", "sources": []},
            ]},
        }

        print("saved:", save_topics(fake_run, demo_db), "new topics")
        print("saved again:", save_topics(fake_run, demo_db), "new topics  (UNIQUE stops duplicates)")

        add_feedback(1, "made", "posted Thursday", db_file=demo_db)
        add_feedback(2, "up", "good", db_file=demo_db)
        add_feedback(2, "down", "too many scam reels lately", db_file=demo_db)  # changed my mind

        print("\nget_past_topics(today=2026-12-10):")
        for t in get_past_topics(dt.date(2026, 12, 10), db_file=demo_db):
            print(f"  #{t['id']}  {t['days_ago']}d ago  [{t['verdict']}: {t['reason']}]  {t['title']}")

        try:
            add_feedback(99, "up", db_file=demo_db)
        except sqlite3.IntegrityError as e:
            print(f"\nfeedback on topic #99 (doesn't exist): refused, {e}")
