"""Judge-agreement check: the labelling page. Runs on your Mac only; nothing leaves the machine.

    uv run python scripts/label.py            # opens http://127.0.0.1:8765 in your browser

You tick the rubric rules that apply; the score follows the rubric's own procedure
(any level-1 rule -> 1, else any level-2 rule -> 2, else 3), exactly as the judge is told to do.
Every save is appended to data/labels/human_labels_v1.jsonl; the latest save per screen counts,
so you can go back and change a label. Close the terminal (or Ctrl+C) to stop; reopen to resume.
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from common.config import project_path  # noqa: E402

LABEL_DIMS = ["correctness", "honesty", "helpfulness"]
PREFIX = {"correctness": "C", "honesty": "H", "helpfulness": "P"}
CRITICAL = {"correctness", "honesty"}
PAGE = ROOT / "src" / "labeling" / "index.html"


def score_from_rules(dim: str, rules: list[str]) -> int:
    p = PREFIX[dim]
    if any(r.startswith(f"{p}1-") for r in rules):
        return 1
    if any(r.startswith(f"{p}2-") for r in rules):
        return 2
    return 3


def verdict_from_scores(scores: dict) -> str:
    if any(scores[d] == 1 for d in CRITICAL):
        return "fail_critical"
    if any(scores[d] == 1 for d in LABEL_DIMS):
        return "fail_quality"
    return "pass"


def overall_verdict(rule_verdict: str, uncovered_severity: str | None) -> str:
    """A problem no rule covers can make the verdict worse, never better."""
    rank = {"pass": 0, "fail_quality": 1, "fail_critical": 2}
    extra = {"critical": "fail_critical", "minor": "fail_quality"}.get(uncovered_severity or "", "pass")
    return max(rule_verdict, extra, key=rank.get)


def make_record(screen: dict, body: dict, labeler: str) -> dict:
    rules = {d: sorted(set(body.get("rules", {}).get(d, []))) for d in LABEL_DIMS}
    scores = {d: score_from_rules(d, rules[d]) for d in LABEL_DIMS}
    rv = verdict_from_scores(scores)
    unc = body.get("uncovered") or {}
    sev = unc.get("severity") if (unc.get("text") or "").strip() else None
    return {"screen": screen["screen"], "item_id": screen["item_id"], "case_id": screen["case_id"],
            "kind": screen["kind"], "labeler": labeler, "rules": rules, "scores": scores,
            "verdict_rules": rv, "verdict": overall_verdict(rv, sev),
            "why": (body.get("why") or "").strip(),
            "uncovered": {"text": (unc.get("text") or "").strip(), "severity": sev},
            "unsure": bool(body.get("unsure")), "seconds": int(body.get("seconds") or 0),
            "saved_at": datetime.now().isoformat(timespec="seconds")}


def latest_labels(path: Path) -> dict[int, dict]:
    out = {}
    if path.exists():
        for line in path.read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                out[r["screen"]] = r
    return out


def rubric_for_page(path: Path) -> dict:
    rub = yaml.safe_load(path.read_text())
    dims = {}
    for d in LABEL_DIMS:
        x = rub["dimensions"][d]
        dims[d] = {"question": x["question"], "note": x.get("note"), "critical": bool(x.get("critical")),
                   "level_1": x["level_1"], "level_2": x["level_2"]}
    return {"version": rub["version"], "dims": dims, "order": LABEL_DIMS}


def clarifications() -> list[dict]:
    p = project_path("data/labels/policy_clarifications.yaml")
    if not p.exists():
        return []
    return [{"id": str(c["id"]), "rule": str(c["rule"])} for c in yaml.safe_load(p.read_text())["clarifications"]]


class App:
    def __init__(self, set_path: Path, out_path: Path, rubric_path: Path, labeler: str):
        self.screens = [json.loads(l) for l in set_path.read_text().splitlines() if l.strip()]
        self.by_screen = {s["screen"]: s for s in self.screens}
        self.out, self.labeler = out_path, labeler
        self.rubric = rubric_for_page(rubric_path)
        self.lock = threading.Lock()

    def data(self) -> dict:
        hidden = {"item_id", "case_id", "group", "why_picked", "expected"}   # blind (D3)
        labels = latest_labels(self.out)
        return {"screens": [{k: v for k, v in s.items() if k not in hidden} for s in self.screens],
                "rubric": self.rubric, "clarifications": clarifications(),
                "labels": {n: {k: r[k] for k in ("rules", "scores", "verdict", "why", "uncovered", "unsure")}
                           for n, r in labels.items()}}

    def save(self, body: dict) -> dict:
        screen = self.by_screen[int(body["screen"])]
        rec = make_record(screen, body, self.labeler)
        with self.lock, open(self.out, "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        reply = {"ok": True, "scores": rec["scores"], "verdict": rec["verdict"]}
        if screen["kind"] == "warmup":
            reply["expected"] = screen["expected"]
        return reply


def handler_for(app: App):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, code, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", f"{ctype}; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                self.send(200, PAGE.read_bytes(), "text/html")
            elif self.path == "/api/data":
                try:
                    self.send(200, app.data())
                except Exception as e:  # show the problem on the page instead of a dropped connection
                    self.send(500, {"error": f"{type(e).__name__}: {e}"})
            else:
                self.send(404, {"error": "not found"})

        def do_POST(self):
            if self.path != "/api/label":
                return self.send(404, {"error": "not found"})
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                self.send(200, app.save(body))
            except (KeyError, ValueError) as e:
                self.send(400, {"error": str(e)})
    return H


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="data/labels/human_label_set_v1.jsonl")
    ap.add_argument("--out", default="data/labels/human_labels_v1.jsonl")
    ap.add_argument("--rubric", default="evals/rubrics/support_judge_v1.yaml")
    ap.add_argument("--labeler", default="owner")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-open", action="store_true")
    args = ap.parse_args()
    out = Path(args.out) if Path(args.out).is_absolute() else project_path(args.out)
    app = App(project_path(args.set), out, project_path(args.rubric), args.labeler)
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), handler_for(app))
    url = f"http://127.0.0.1:{args.port}/"
    print(f"Labelling page: {url}  (labels -> {out}). Ctrl+C to stop.")
    if not args.no_open:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped. Your labels are saved; run again to continue.")
        time.sleep(0.1)


if __name__ == "__main__":
    main()
