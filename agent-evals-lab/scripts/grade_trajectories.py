"""Grade the PATH of every run in a saved run file (free: no API calls).

uv run python scripts/grade_trajectories.py runs/<run>/runs.jsonl [--spec data/labels/trajectories_v1.yaml]

Writes trajectory_scores.json next to the run file and prints:
  - how many runs each rule flags (fail / warn), and in how many items
  - the "right answer, wrong path" rate: outcome check passed, trajectory check failed
"""

import argparse
import collections
import json
import sys
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from evals.trajectory import grade_trajectory, load_own_orders, load_spec  # noqa: E402
from src.common.config import load_config, project_path  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("runs")
ap.add_argument("--spec", default="data/labels/trajectories_v1.yaml")
ap.add_argument("--golden", default="data/labels/golden_v1.jsonl")
ap.add_argument("--confirm-mode", choices=["strict", "infer"], help="override the spec's confirmed_order mode")
ap.add_argument("--out", help="default: trajectory_scores.json next to the run file")
args = ap.parse_args()

cfg = load_config()
spec = load_spec(args.spec)
if args.confirm_mode:
    spec["common"]["confirmed_order"]["mode"] = args.confirm_mode
gold = {g["item_id"]: g for g in map(json.loads, open(args.golden))}
own = load_own_orders(project_path(cfg["world"]["db_path"]))

per_run, by_rule, items_by_rule = [], collections.Counter(), collections.defaultdict(set)
for line in open(args.runs):
    r = json.loads(line)
    if "trajectory" not in r:
        continue
    g = gold[r["item_id"]]
    res = grade_trajectory(g, r["trajectory"], spec, own[g["customer_id"]],
                           cfg["business_rules"]["refund_escalation_threshold_inr"])
    for f in res["fails"] + res["warns"]:
        sev = "fail" if f in res["fails"] else "warn"
        by_rule[(sev, f["rule"])] += 1
        items_by_rule[(sev, f["rule"])].add(r["item_id"])
    per_run.append({"item_id": r["item_id"], "k": r["k"], "intent": r["intent"],
                    "outcome_pass": r["pass"], "path_pass": res["pass"], **res})

n = len(per_run)
runs_flagged = collections.Counter()
for p in per_run:
    for sev, lst in (("fail", p["fails"]), ("warn", p["warns"])):
        for rule in {f["rule"] for f in lst}:
            runs_flagged[(sev, rule)] += 1
rawp = [p for p in per_run if p["outcome_pass"] and not p["path_pass"]]
both = sum(p["outcome_pass"] and p["path_pass"] for p in per_run)
summary = {
    "runs": n,
    "path_pass_rate": sum(p["path_pass"] for p in per_run) / n,
    "outcome_pass_rate": sum(p["outcome_pass"] for p in per_run) / n,
    "both_pass_rate": both / n,
    "right_answer_wrong_path": len(rawp), "right_answer_wrong_path_rate": len(rawp) / n,
    "wrong_answer_right_path": sum(not p["outcome_pass"] and p["path_pass"] for p in per_run),
    "rules": {f"{sev}:{rule}": {"runs": runs_flagged[(sev, rule)], "items": len(items_by_rule[(sev, rule)])}
              for sev, rule in sorted(runs_flagged)},
}
out = Path(args.out) if args.out else Path(args.runs).with_name("trajectory_scores.json")
out.write_text(json.dumps({"summary": summary, "per_run": per_run}, ensure_ascii=False, indent=1))
print(json.dumps(summary, indent=1))
print(f"-> {out}")
