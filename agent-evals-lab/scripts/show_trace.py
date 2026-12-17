"""Print one run as a timeline, with its outcome, rule and path verdicts (free).

uv run python scripts/show_trace.py runs/<run>/runs.jsonl G121 0 [--markdown]
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from evals.trajectory import grade_trajectory, load_own_orders, load_spec  # noqa: E402
from src.common.config import load_config, project_path  # noqa: E402
from src.common.timeline import format_timeline  # noqa: E402


def trace(runs_file, item_id, k, spec_path="data/labels/trajectories_v1.yaml", golden="data/labels/golden_v1.jsonl"):
    cfg = load_config()
    g = next(x for x in map(json.loads, open(golden)) if x["item_id"] == item_id)
    r = next(x for x in map(json.loads, open(runs_file))
             if x["item_id"] == item_id and x["k"] == k and "trajectory" in x)
    path = grade_trajectory(g, r["trajectory"], load_spec(spec_path),
                            load_own_orders(project_path(cfg["world"]["db_path"]))[g["customer_id"]])
    verdict = [f"Item {item_id} run {k}: intent {g['intent']} ({g['difficulty']}, {g['language']})",
               f"Outcome (end state): {'PASS' if r['outcome_pass'] else 'FAIL ' + str(r['outcome_failures'])}",
               f"Business rules:      {'PASS' if not r['violations'] else 'FAIL ' + str(r['violations'])}",
               f"Path (Stage 2):      {'PASS' if path['pass'] else 'FAIL'}"]
    verdict += [f"   x {f['rule']}: {f['detail']}" for f in path["fails"]]
    verdict += [f"   ! {f['rule']}: {f['detail']}" for f in path["warns"]]
    return "\n".join(verdict) + "\n\n" + format_timeline(r["trajectory"], width=150)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("runs")
    ap.add_argument("item_id")
    ap.add_argument("k", type=int)
    a = ap.parse_args()
    print(trace(a.runs, a.item_id, a.k))
