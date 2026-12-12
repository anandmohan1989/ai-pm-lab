"""Timestamped event log shared by every system under test.

Every line in events.jsonl is {"t": seconds since session start, "type": ..., ...}.
All systems use one clock, so the analysis can line up input and output audio.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path


class EventLog:
    def __init__(self, path: Path | None = None, echo: bool = False):
        self.t0 = time.monotonic()
        self.path = path
        self.echo = echo
        self.events: list[dict] = []
        self._lock = threading.Lock()
        self._fh = open(path, "w") if path else None

    def now(self) -> float:
        return time.monotonic() - self.t0

    def log(self, type_: str, t: float | None = None, **fields) -> dict:
        ev = {"t": round(self.now() if t is None else t, 4), "type": type_, **fields}
        with self._lock:
            self.events.append(ev)
            if self._fh:
                self._fh.write(json.dumps(ev, ensure_ascii=False) + "\n")
                self._fh.flush()
        if self.echo:
            extra = " ".join(f"{k}={v}" for k, v in fields.items() if k != "text")
            text = fields.get("text")
            print(f"[{ev['t']:7.2f}] {type_:<16} {extra}" + (f"  “{text}”" if text else ""), flush=True)
        return ev

    def close(self):
        if self._fh:
            self._fh.close()
            self._fh = None
