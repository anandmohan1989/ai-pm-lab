"""Stage 5 charts, from a graded memory run and its Opus drift check (free, no model calls).

    uv run python scripts/chart_memory.py --run runs/20261216-155236_memory_anthropic

Writes reports/figures/stage5_memory_scorecard.svg (rule kept at turn 18, kept in all 3 runs, drift, cost)
and reports/figures/stage5_recall_distance.svg (fact recall vs turns since the fact was said, gate code left out).
"""

import argparse
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from common.config import project_path  # noqa: E402
from common.svg_charts import dot_panels, line_panels  # noqa: E402

NAMES = {"full": "Full history", "summary": "Rolling summary", "notes": "Structured notes"}


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def pct(t):
    return f"{t * 100:g}%"


def scorecard(S: dict, drift: dict) -> str:
    kept, allruns, dr, cost = {}, {}, {}, {},
    alt = {}
    for s, nm in NAMES.items():
        x = S[s]
        n = x["k1"].get("kept", 0) + x["k1"].get("missed", 0) + x["k1"].get("broken", 0)
        k = x["k1"].get("kept", 0)
        lo, hi = wilson(k, n)
        kept[nm] = (k / n, lo, hi, f"{k / n:.0%}", f"{nm}: kept the turn-2 rule at turn 18 in {k}/{n} chats "
                    f"that reached it ({k / n:.0%}), 95% range {lo:.0%}-{hi:.0%}")
        a, m = x["pass_all"], x["scripts_reached"]
        lo, hi = wilson(a, m)
        allruns[nm] = (a / m, lo, hi, f"{a / m:.0%}", f"{nm}: kept it in all 3 runs for {a}/{m} scripts "
                       f"({a / m:.0%}), 95% range {lo:.0%}-{hi:.0%}")
        d, dn = drift[s]
        lo, hi = wilson(d, dn)
        dr[nm] = (d / dn, lo, hi, f"{d / dn:.0%}", f"{nm}: drifted in {d}/{dn} chats ({d / dn:.0%}), "
                  f"95% range {lo:.0%}-{hi:.0%} (Opus: contradicts itself, drops a promise or false memory)")
        cost[nm] = (x["cost"], None, None, f"${x['cost']:.3f} / ${x['cost_no_cache']:.3f}",
                    f"{nm}: ${x['cost']:.4f} per 20-turn chat with prompt caching")
        alt[nm] = (x["cost_no_cache"], f"{nm}: ${x['cost_no_cache']:.4f} per chat without caching")
    panels = [
        {"title": "Kept the turn-2 rule at turn 18", "x_max": 1.0, "x_ticks": [0, 0.5, 1.0], "fmt": pct,
         "data": kept, "note": "of chats that reached turn 18"},
        {"title": "Kept it in all 3 runs (pass^3)", "x_max": 1.0, "x_ticks": [0, 0.5, 1.0], "fmt": pct,
         "data": allruns, "note": "of scripts"},
        {"title": "Drifted (Opus check)", "x_max": 0.5, "x_ticks": [0, 0.25, 0.5], "fmt": pct,
         "data": dr, "note": "lower is better; 30 chats each"},
        {"title": "Cost per 20-turn chat", "x_max": 0.10, "x_ticks": [0, 0.05, 0.10], "fmt": lambda t: f"${t:g}",
         "data": cost, "alt": alt, "note": "dot: caching on / ring: off"},
    ]
    return dot_panels(panels, list(NAMES.values()), width=1040,
                      desc="Stage 5 memory scorecard: rule kept at turn 18, consistency over 3 runs, drift rate "
                           "and cost per chat, for full history, rolling summary and structured notes")


def recall_curve(rows: list) -> str:
    cells = defaultdict(lambda: [0, 0])
    for r in rows:
        for p in r["recall"]:
            if p["kind"] == "gate_code":
                continue
            c = cells[(r["strategy"], p["distance"])]
            c[1] += 1
            c[0] += p["result"] == "right"
    dists = sorted({d for _, d in cells})
    xs = [(str(d), float(d)) for d in dists]
    panels = []
    for s, nm in NAMES.items():
        d = {}
        for dist in dists:
            k, n = cells[(s, dist)]
            if n:
                lo, hi = wilson(k, n)
                d[str(dist)] = (k / n, lo, hi, f"{nm}, asked {dist} turns later: {k}/{n} right ({k / n:.0%}), "
                                               f"95% range {lo:.0%}-{hi:.0%}")
        panels.append({"title": nm, "y_max": 1.0, "y_ticks": [0, 0.25, 0.5, 0.75, 1.0], "fmt": pct,
                       "data": {nm: d}})
    return line_panels(panels, list(NAMES.values()), xs, width=1040, height=320,
                       x_label="turns between saying a fact and being asked",
                       desc="Share of planted facts (names, building, landmark) recalled correctly vs the number of "
                            "turns since the customer said them, per memory strategy")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    a = ap.parse_args()
    run = project_path(a.run)
    S = json.loads((run / "memory_summary.json").read_text())
    drift = defaultdict(lambda: [0, 0])
    for line in open(run / "drift" / "judgments.jsonl"):
        r = json.loads(line)
        if "judge" in r:
            drift[r["strategy"]][1] += 1
            drift[r["strategy"]][0] += any(r["judge"][f]["result"] == "YES" for f in ("D-1", "D-2", "D-4"))
    rows = [json.loads(l) for l in open(run / "runs.jsonl")]
    rows = [r for r in rows if "error" not in r]
    figs = project_path("reports/figures")
    (figs / "stage5_memory_scorecard.svg").write_text(scorecard(S, drift))
    (figs / "stage5_recall_distance.svg").write_text(recall_curve(rows))
    print("wrote", figs / "stage5_memory_scorecard.svg", "and", figs / "stage5_recall_distance.svg")


if __name__ == "__main__":
    main()
