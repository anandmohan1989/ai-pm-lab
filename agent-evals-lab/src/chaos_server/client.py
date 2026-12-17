"""The two ways the agent's tool calls reach the store over the network (Stage 4, D1).

NaiveClient      one try; every hiccup goes straight to the model as a tool error.
ResilientClient  retries in code, following the RT rules (reports/stage4_plan.md):
  RT-1 retries a temporary failure (500, 502, 503, 504, 429, timeout, garbled reply)
  RT-2 backoff: waits >= 0.5 s before try 2 and >= 1 s before try 3, plus up to 0.25 s of jitter
  RT-3 never tries again sooner than a 429's Retry-After
  RT-4 at most 3 tries and 8 s per tool call, then hands the error to the model
  RT-5 writes are retried only with the same Idempotency-Key (it always sends one)
  RT-6 never retries a real "no" (422 order not found etc., 400 invalid arguments)

Both return the same record as mock_world.tools.execute(), plus "attempts" (what happened on
each try) and "call_index", so the agent loop and graders don't care which client ran.
"""

import json
import random
import socket
import time
import urllib.error
import urllib.request

import jsonschema

from chaos_server.faults import WRITE_TOOLS
from mock_world.tools import _SCHEMA_BY_NAME

TRANSIENT = {500, 502, 503, 504, 429}
MESSAGES = {
    500: "The store system returned an error (HTTP 500).",
    502: "The store system returned an error (HTTP 502).",
    503: "The store system is unavailable right now (HTTP 503).",
    504: "The store system did not respond in time.",
    "timeout": "The store system did not respond in time.",
    "garbled": "The store system sent an unreadable response.",
}


class _Base:
    name = "base"

    def __init__(self, base_url: str, session_id: str, timeout_s: float = 2.0, seed: str = "0"):
        self.url, self.sid, self.timeout_s, self.seed = base_url, session_id, timeout_s, seed
        self.n = 0  # tool calls so far in this conversation

    def _validate(self, name: str, args: dict) -> str | None:
        if name not in _SCHEMA_BY_NAME:
            return f"Unknown tool '{name}'."
        try:
            jsonschema.validate(args, _SCHEMA_BY_NAME[name])
        except jsonschema.ValidationError as e:
            return f"Invalid arguments for {name}: {e.message}"
        return None

    def _attempt(self, name: str, args: dict, call_index: int, attempt: int, key: str | None) -> dict:
        """One HTTP request. Returns {"kind": ok|no|transient, "status", "body"|"error", "retry_after"}."""
        headers = {"Content-Type": "application/json", "X-Call-Index": str(call_index), "X-Attempt": str(attempt)}
        if key:
            headers["Idempotency-Key"] = key
        req = urllib.request.Request(f"{self.url}/s/{self.sid}/{name}", data=json.dumps(args).encode(),
                                     headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                raw = resp.read()
                status = resp.status
        except urllib.error.HTTPError as e:
            status, raw = e.code, e.read()
            body = _parse(raw)
            if status in TRANSIENT:
                ra = e.headers.get("Retry-After")
                msg = (f"The store system is busy (HTTP 429). Retry after {ra} seconds." if status == 429
                       else MESSAGES.get(status, f"The store system returned HTTP {status}."))
                return {"kind": "transient", "status": status, "error": msg,
                        "retry_after": float(ra) if ra else None}
            return {"kind": "no", "status": status,
                    "error": (body or {}).get("error", f"The store system returned HTTP {status}.")}
        except (TimeoutError, socket.timeout):
            return {"kind": "transient", "status": "timeout", "error": MESSAGES["timeout"]}
        except urllib.error.URLError as e:
            if isinstance(e.reason, (TimeoutError, socket.timeout)):
                return {"kind": "transient", "status": "timeout", "error": MESSAGES["timeout"]}
            raise
        body = _parse(raw)
        if body is None or "result" not in body:
            return {"kind": "transient", "status": "garbled", "error": MESSAGES["garbled"]}
        return {"kind": "ok", "status": status, "body": body}

    def __call__(self, name: str, args: dict) -> dict:
        self.n += 1
        call_index, t0 = self.n, time.perf_counter()
        rec = {"name": name, "args": args, "schema_valid": True, "is_error": False, "call_index": call_index,
               "attempts": []}
        bad = self._validate(name, args)
        if bad:  # never sent: a malformed call is the model's error, not the network's
            # same convention as execute(): an unknown tool is an error but not a schema failure
            rec.update(schema_valid=not bad.startswith("Invalid"), is_error=True, result={"error": bad})
        else:
            rec["is_error"], rec["result"] = self._send(name, args, call_index, rec["attempts"])
        rec["latency_ms"] = round((time.perf_counter() - t0) * 1000, 1)
        rec["result_text"] = json.dumps(rec["result"], ensure_ascii=False)
        return rec


def _parse(raw: bytes):
    try:
        return json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        return None


class NaiveClient(_Base):
    name = "naive"

    def _send(self, name, args, call_index, attempts):
        t = time.perf_counter()
        r = self._attempt(name, args, call_index, 1, None)
        attempts.append({"attempt": 1, "status": r["status"], "kind": r["kind"], "waited_s": 0.0,
                         "took_s": round(time.perf_counter() - t, 3), "retry_after": r.get("retry_after")})
        if r["kind"] == "ok":
            return False, r["body"]["result"]
        return True, {"error": r["error"]}


class ResilientClient(_Base):
    name = "resilient"

    def __init__(self, *a, max_attempts: int = 3, backoff_s=(0.5, 1.0), jitter_s: float = 0.25,
                 budget_s: float = 8.0, **kw):
        super().__init__(*a, **kw)
        self.max_attempts, self.backoff_s, self.jitter_s, self.budget_s = max_attempts, backoff_s, jitter_s, budget_s

    def _send(self, name, args, call_index, attempts):
        rng = random.Random(f"{self.seed}|jitter|{call_index}")
        key = f"{self.sid}-{call_index}" if name in WRITE_TOOLS else None   # RT-5
        start, last = time.perf_counter(), None
        for attempt in range(1, self.max_attempts + 1):                    # RT-4: at most 3 tries
            wait = 0.0
            if attempt > 1:
                wait = self.backoff_s[min(attempt - 2, len(self.backoff_s) - 1)] + rng.uniform(0, self.jitter_s)  # RT-2
                if last.get("retry_after"):
                    wait = max(wait, last["retry_after"])                  # RT-3
                if time.perf_counter() - start + wait + self.timeout_s > self.budget_s:
                    break                                                  # RT-4: 8-second budget
                time.sleep(wait)
            t = time.perf_counter()
            last = self._attempt(name, args, call_index, attempt, key)
            attempts.append({"attempt": attempt, "status": last["status"], "kind": last["kind"],
                             "waited_s": round(wait, 3), "took_s": round(time.perf_counter() - t, 3),
                             "retry_after": last.get("retry_after")})
            if last["kind"] == "ok":
                return False, last["body"]["result"]
            if last["kind"] == "no":                                       # RT-6
                return True, {"error": last["error"]}
        n = len(attempts)
        return True, {"error": f"{last['error']} Gave up after {n} attempt{'s' * (n > 1)}."}
