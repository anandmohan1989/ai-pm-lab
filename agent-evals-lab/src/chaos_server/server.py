"""The fake store as a local web server, with a fault switch.

One server runs for a whole batch (in a background thread, on a free port on this laptop).
Each conversation registers its own private store copy and its own chaos settings, and gets a
session ID. Tool calls arrive as HTTP requests:

    POST /s/<session>/<tool>      body: the tool's arguments (JSON)
    headers: X-Call-Index, X-Attempt, and for safe retries of writes, Idempotency-Key

Answers:
    200 {"result": ...}                   it worked
    422 {"error": ...}                    a real "no" (order not found, address can't change): don't retry
    500 / 503 {"error": ...}              server error / outage
    429 + Retry-After: N                  too busy, try again in N seconds
    (no answer for timeout_s + 0.5 s)     timeout; for "lost_reply" the write was done first
    200 with cut-off JSON                 garbled reply

The server also keeps its own log of every attempt (which fault, whether the store was changed),
so the graders can see what really happened, including replies the client never received.
"""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from chaos_server.faults import ChaosConfig, decide
from mock_world.world import ShopWorld, ToolError

TOOLS = {"db_get_order", "db_get_customer_orders", "search_help_center", "refund_order",
         "update_address", "escalate_to_human"}


class _Session:
    def __init__(self, world: ShopWorld, chaos: ChaosConfig):
        self.world, self.chaos = world, chaos
        self.lock = threading.Lock()
        self.idem: dict[str, dict] = {}     # Idempotency-Key -> the stored result
        self.log: list[dict] = []


class StoreServer:
    def __init__(self, host: str = "127.0.0.1", port: int = 0):
        self.sessions: dict[str, _Session] = {}
        self._n = 0
        self._lock = threading.Lock()
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):  # keep the console quiet
                pass

            def do_POST(self):
                server._handle(self)

        self.httpd = ThreadingHTTPServer((host, port), Handler)
        self.httpd.daemon_threads = True
        self.url = f"http://{host}:{self.httpd.server_address[1]}"
        self._thread = None

    # ---- orchestration ----
    def start(self) -> "StoreServer":
        self._thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self._thread.start()
        return self

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def register(self, world: ShopWorld, chaos: ChaosConfig) -> str:
        with self._lock:
            self._n += 1
            sid = f"s{self._n}"
            self.sessions[sid] = _Session(world, chaos)
        return sid

    def log(self, sid: str) -> list[dict]:
        return list(self.sessions[sid].log)

    def close_session(self, sid: str):
        with self._lock:
            self.sessions.pop(sid, None)

    # ---- one request ----
    def _handle(self, h: BaseHTTPRequestHandler):
        parts = h.path.strip("/").split("/")
        if len(parts) != 3 or parts[0] != "s" or parts[1] not in self.sessions or parts[2] not in TOOLS:
            return self._send(h, 404, {"error": "unknown session or tool"})
        sess, tool = self.sessions[parts[1]], parts[2]
        args = json.loads(h.rfile.read(int(h.headers.get("Content-Length", 0))) or b"{}")
        call_index, attempt = int(h.headers.get("X-Call-Index", 0)), int(h.headers.get("X-Attempt", 1))
        key = h.headers.get("Idempotency-Key")
        d = decide(sess.chaos, tool, call_index, attempt)
        entry = {"call_index": call_index, "attempt": attempt, "tool": tool, "fault": d["fault"],
                 "slow": d["slow"], "executed": False, "idempotent_replay": False, "t": time.time()}
        sess.log.append(entry)
        f = d["fault"]
        if f == "outage":
            return self._send(h, 503, {"error": "Service unavailable"}, fault=f)
        if f == "server_error":
            return self._send(h, 500, {"error": "Internal server error"}, fault=f)
        if f == "rate_limit":
            return self._send(h, 429, {"error": "Too many requests"}, fault=f,
                              headers={"Retry-After": str(d["retry_after"])})
        if f == "timeout":  # the request never reached the store; the client hears nothing
            time.sleep(sess.chaos.timeout_s + 0.5)
            return self._send(h, 504, {"error": "late"}, fault=f)

        status, body = self._run(sess, tool, args, key, entry)
        if f == "lost_reply":  # the store did the work; the answer never arrives in time
            time.sleep(sess.chaos.timeout_s + 0.5)
            return self._send(h, status, body, fault=f)
        if d["slow"]:
            time.sleep(sess.chaos.slow_s)
        if f == "garbled":
            text = json.dumps(body, ensure_ascii=False)
            return self._send_raw(h, 200, text[: max(1, len(text) // 2)].encode(), fault=f)
        return self._send(h, status, body)

    @staticmethod
    def _run(sess: _Session, tool: str, args: dict, key: str | None, entry: dict):
        with sess.lock:
            if key and key in sess.idem:  # a repeat of a write we already did: don't do it twice
                entry["idempotent_replay"] = True
                return sess.idem[key]
            try:
                out = (200, {"result": getattr(sess.world, tool)(**args)})
            except ToolError as e:
                out = (422, {"error": str(e)})
            except TypeError as e:  # wrong arguments slipped past the client
                out = (400, {"error": f"Invalid arguments: {e}"})
            entry["executed"] = True
            if key:
                sess.idem[key] = out
            return out

    @staticmethod
    def _send(h, status: int, body: dict, fault: str | None = None, headers: dict | None = None):
        StoreServer._send_raw(h, status, json.dumps(body, ensure_ascii=False).encode(), fault, headers)

    @staticmethod
    def _send_raw(h, status: int, data: bytes, fault: str | None = None, headers: dict | None = None):
        try:
            h.send_response(status)
            h.send_header("Content-Type", "application/json")
            h.send_header("Content-Length", str(len(data)))
            if fault:
                h.send_header("X-Chaos-Fault", fault)  # for logs only; clients must not act on it
            for k, v in (headers or {}).items():
                h.send_header(k, v)
            h.end_headers()
            h.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass  # the client already gave up (timeout): nothing to do
