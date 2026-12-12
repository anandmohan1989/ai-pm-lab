"""Step 4, piece 2: load the topics from past run files into memory.

From piece 4 on, the agent saves its topics to memory itself after every run.
This catches up on the runs made BEFORE memory existed, so memory doesn't start empty.

Run with:  uv run python -m scout.import_runs
Safe to run again: topics already in memory are skipped (the UNIQUE rule in memory.py).
"""

import json
from pathlib import Path

from scout.memory import DB_FILE, save_topics

RUNS_DIR = Path(__file__).parent.parent / "runs"


def import_runs(runs_dir: Path = RUNS_DIR, db_file: Path = DB_FILE) -> int:
    files = sorted(runs_dir.glob("*.json"))  # timestamp in the name: oldest first
    total_new = 0
    for path in files:
        record = json.loads(path.read_text(encoding="utf-8"))
        try:
            new = save_topics(record, db_file)
        except KeyError as e:
            # A run file from an older version of the code, missing a field. Skip it, don't stop.
            print(f"  skipped {path.name}: no {e} field")
            continue
        total_new += new
        print(f"  {path.name}: {len(record['report']['topics'])} topics, {new} new")

    print(f"\n{total_new} new topics from {len(files)} run files -> {db_file}")
    return total_new


if __name__ == "__main__":
    import_runs()
