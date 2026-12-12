"""Step 3, piece 1: the tracer.

A trace is a step-by-step record of one agent run. This class writes it as a
JSONL file (one JSON object per line) in traces/, one line per event, at the
moment the event happens. If the agent crashes halfway, everything up to the
crash is already on disk.

The tracer knows nothing about Claude or tools. It just records whatever
you give it. Piece 2 decides WHAT to record from agent.py.

Try it on its own:  uv run python -m scout.tracer
"""

import datetime as dt
import json
import time
from pathlib import Path

TRACES_DIR = Path(__file__).parent.parent / "traces"


def _to_jsonable(obj):
    """Convert things json.dumps can't handle on its own.

    The SDK's response blocks are Pydantic objects, not dicts. Without this,
    logging `response.content` would crash with "not JSON serializable".
    """
    if hasattr(obj, "model_dump"):  # Pydantic objects: SDK blocks, usage, our ScoutReport
        return obj.model_dump(mode="json")
    if isinstance(obj, (dt.date, dt.datetime)):
        return obj.isoformat()
    return str(obj)  # last resort: record *something* rather than lose the event


class Tracer:
    def __init__(self, run_id: str):
        self.run_id = run_id
        TRACES_DIR.mkdir(exist_ok=True)
        # Timestamp first, so `ls traces/` lists runs in order. Same idea as runs/.
        self.path = TRACES_DIR / f"{dt.datetime.now():%Y-%m-%dT%H%M%S}_{run_id}.jsonl"
        self._start = time.perf_counter()  # a stopwatch, for "how far into the run"
        self._seq = 0

    def log(self, event: str, **data) -> None:
        """Append one event as one line. `event` is its type, e.g. "model_call"."""
        self._seq += 1
        record = {
            "seq": self._seq,  # event order, even if two share a timestamp
            "ts": dt.datetime.now().isoformat(timespec="milliseconds"),
            "elapsed_s": round(time.perf_counter() - self._start, 3),
            "run_id": self.run_id,
            "event": event,
            **data,  # whatever the caller passed: turn=2, cost_usd=0.03, ...
        }
        line = json.dumps(record, ensure_ascii=False, default=_to_jsonable)
        # Open, write, close on every event. Slightly slower than keeping the file open,
        # but the line is on disk immediately: a crash can't lose it.
        with self.path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")


if __name__ == "__main__":
    # A fake run, to see what a trace file looks like.
    tracer = Tracer("demo")
    tracer.log("run_start", prompt_version="demo", model="claude-opus-5-5", today=dt.date.today())
    tracer.log("tool_call", turn=1, tool="get_finance_calendar",
               input={"days_ahead": 30, "days_back": 7}, n_events=5, duration_ms=2)
    time.sleep(0.2)
    tracer.log("run_end", turns=1, cost_usd=0.03)
    print(f"wrote {tracer.path}\n")
    print(tracer.path.read_text())
