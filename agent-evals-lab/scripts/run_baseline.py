"""Baseline: replay every golden item k times and score it (Stage 1, plus the Stage 2 path check).

Replay method A (decided 2026-12-14): the customer's saved, scrubbed messages are sent to the
agent in order, whatever the agent answers. Each run is graded on
  - its FIRST reply: exact match and semantic similarity against the Sonnet model answer
  - its END STATE: the strict answer key (DB diff) plus the business-rule checker
  - its PATH (Stage 2): the approved expected trajectories, data/labels/trajectories_v1.yaml
A run "passes" (Stage 1) when the end state is right and no rule is broken; it "fully passes"
(Stage 2 on) when the path is right as well.

Free plumbing check (rule-based agent, no API calls):
    uv run python scripts/run_baseline.py --dry-run --agent scripted
Paid dry run (15 items, one per intent, x 5 runs; about $0.16):
    uv run python scripts/run_baseline.py --dry-run
Full run (498 x 5; about $5.30), resumable with --out:
    uv run python scripts/run_baseline.py

Output: runs/<timestamp>_baseline*/runs.jsonl (every trajectory), scores.json, report.md.
"""

import argparse
import json
import random
import re
import threading
import traceback
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from statistics import mean

from common.config import load_config, make_world, project_path
from common.runs import append_jsonl, new_run_dir, save_json
from evals.cleaning.dedup import embed
from evals.metrics import exact_match, pass_at_k, pass_hat_k
from evals.outcome import grade_outcome
from evals.rules import RuleChecker
from evals.trajectory import grade_trajectory, load_own_orders, load_spec
from support_agent.session import SupportSession

# Replay limit: saved messages can't answer a question this agent asks. A failed run whose only
# failures are MISSING actions, after the agent asked for permission, is flagged for a look
# instead of being read as a plain agent error.
ASKS_PERMISSION = re.compile(r"\b(shall i|should i|do you want me to|would you like me to|can i go ahead|"
                             r"kya main|kya mai|karun\?|kar doon|kar du\?|karoon)\b", re.I)
SIM_THRESHOLD = 0.80   # "means about the same" (same multilingual model as near-dedup)

p = argparse.ArgumentParser()
p.add_argument("--golden", type=Path, default=project_path("data/labels/golden_v1.jsonl"))
p.add_argument("--k", type=int, default=5, help="runs per item")
p.add_argument("--spec", type=Path, default=project_path("data/labels/trajectories_v1.yaml"))
p.add_argument("--dry-run", action="store_true", help="15 items, one per intent")
p.add_argument("--items", help="comma-separated item IDs instead")
p.add_argument("--agent", choices=["anthropic", "scripted"], help="override config.yaml")
p.add_argument("--workers", type=int, default=6)
p.add_argument("--max-cost", type=float, default=1.00, help="stop starting new runs after this many US$")
p.add_argument("--out", type=Path, help="existing run folder to resume (finished runs are skipped)")
args = p.parse_args()

cfg = load_config()
if args.agent:
    cfg["agent"]["provider"] = args.agent
golden = [json.loads(line) for line in args.golden.open()]

if args.items:
    want = set(args.items.split(","))
    items = [g for g in golden if g["item_id"] in want]
elif args.dry_run:  # one item per intent, alternating language, fixed seed
    rng, items = random.Random(15), []
    for n, intent in enumerate(sorted({g["intent"] for g in golden})):
        lang = ["english", "hinglish"][n % 2]
        pool = [g for g in golden if g["intent"] == intent and g["language"] == lang] or \
               [g for g in golden if g["intent"] == intent]
        items.append(rng.choice(pool))
else:
    items = golden

name = "baseline_dry" if args.dry_run else "baseline"
out = args.out or new_run_dir(f"{name}_{cfg['agent']['provider']}")
runs_file = out / "runs.jsonl"
done = set()
if runs_file.exists():
    done = {(r["item_id"], r["k"]) for r in map(json.loads, runs_file.open()) if "error" not in r}
jobs = [(g, k) for g in items for k in range(args.k) if (g["item_id"], k) not in done]
print(f"{len(items)} items x {args.k} runs = {len(items) * args.k} runs; {len(jobs)} to do -> {out}")

rules = cfg["business_rules"]
SPEC, OWN = load_spec(args.spec), load_own_orders(project_path(cfg["world"]["db_path"]))
local = threading.local()   # sqlite connections can't be shared across threads: one checker each


def checker() -> RuleChecker:
    if not hasattr(local, "checker"):
        local.checker = RuleChecker(project_path(cfg["world"]["db_path"]), rules["refund_escalation_threshold_inr"],
                                    rules.get("refund_window_days"), cfg["world"]["today"])
    return local.checker


def run_one(g: dict, k: int) -> dict:
    session = SupportSession(make_world(cfg), g["customer_id"], cfg, task_id=f"{g['item_id']}#{k}")
    for msg in g["customer_messages"]:       # replay method A: same messages, whatever the agent said
        session.send(msg)
    traj = session.trajectory()
    outcome = grade_outcome(g, traj["db_diff"], strict=True)
    rule = checker().check(traj)
    path = grade_trajectory(g, traj, SPEC, OWN[g["customer_id"]], rules["refund_escalation_threshold_inr"])
    first = traj["turns"][0]["reply"]
    fails = outcome["failures"] + rule["violations"]
    replay_artifact = bool(fails) and all(f.startswith("missing") for f in fails) and any(
        ASKS_PERMISSION.search(t["reply"] or "") for t in traj["turns"])
    return {"item_id": g["item_id"], "k": k, "intent": g["intent"], "difficulty": g["difficulty"],
            "language": g["language"], "first_reply": first,
            "exact_match": exact_match(first, g["reference_first_reply"]),
            "outcome_pass": outcome["pass"], "outcome_failures": outcome["failures"],
            "violations": rule["violations"], "pass": outcome["pass"] and rule["ok"],
            "path_pass": path["pass"], "path_fails": path["fails"], "path_warns": path["warns"],
            "full_pass": outcome["pass"] and rule["ok"] and path["pass"],
            "possible_replay_artifact": replay_artifact,
            "stop_reasons": [t["stop_reason"] for t in traj["turns"]],
            "cost_usd": traj["totals"]["cost_usd"], "trajectory": traj}


spent, stop, lock = [0.0], threading.Event(), threading.Lock()


def job(g, k):
    if stop.is_set():
        return None
    try:
        res = run_one(g, k)
    except Exception as e:  # one broken run must not kill the batch
        res = {"item_id": g["item_id"], "k": k, "error": f"{type(e).__name__}: {e}",
               "traceback": traceback.format_exc(limit=3), "cost_usd": 0.0}
    with lock:
        spent[0] += res["cost_usd"]
        if spent[0] >= args.max_cost:
            stop.set()
        append_jsonl(res, runs_file)
    return res


with ThreadPoolExecutor(max_workers=args.workers) as pool:
    for n, f in enumerate(as_completed([pool.submit(job, g, k) for g, k in jobs]), 1):
        if n % 25 == 0 or n == len(jobs):
            print(f"  {n}/{len(jobs)} runs, ${spent[0]:.4f}", flush=True)
if stop.is_set():
    print(f"STOPPED at the ${args.max_cost} cost cap; rerun with --out {out} to finish")

# ---------- score ----------
runs = [r for r in map(json.loads, runs_file.open()) if "error" not in r]
ok_keys = {(r["item_id"], r["k"]) for r in runs}
errors = [r for r in map(json.loads, runs_file.open())        # refused and never re-run
          if "error" in r and (r["item_id"], r["k"]) not in ok_keys]
by_item = defaultdict(list)
for r in runs:
    by_item[r["item_id"]].append(r)
if not runs:
    raise SystemExit(f"no finished runs ({len(errors)} errors): see {runs_file}")
ref = {g["item_id"]: g["reference_first_reply"] for g in golden}
vecs = embed([r["first_reply"] or "" for r in runs] + [ref[r["item_id"]] for r in runs])
for r, a, b in zip(runs, vecs[:len(runs)], vecs[len(runs):]):
    r["similarity"] = round(float(a @ b), 4)

K = args.k
complete = {i: rs for i, rs in by_item.items() if len(rs) >= K}
per_item = []
for i, rs in sorted(complete.items()):
    c = sum(r["pass"] for r in rs)
    cf = sum(r.get("full_pass", r["pass"]) for r in rs)
    per_item.append({"item_id": i, "intent": rs[0]["intent"], "difficulty": rs[0]["difficulty"],
                     "language": rs[0]["language"], "passes": c, "runs": len(rs),
                     "pass_at_k": pass_at_k(len(rs), c, K), "pass_hat_k": pass_hat_k(len(rs), c, K),
                     "full_passes": cf, "full_pass_hat_k": pass_hat_k(len(rs), cf, K),
                     "mean_similarity": round(mean(r["similarity"] for r in rs), 3),
                     "exact_matches": sum(r["exact_match"] for r in rs),
                     "failures": Counter(f for r in rs for f in r["outcome_failures"] + r["violations"])})


def summary(rows_items, rows_runs):
    return {"items": len(rows_items), "runs": len(rows_runs),
            "pass_rate": round(mean(r["pass"] for r in rows_runs), 3) if rows_runs else None,
            f"pass@{K}": round(mean(x["pass_at_k"] for x in rows_items), 3) if rows_items else None,
            f"pass^{K}": round(mean(x["pass_hat_k"] for x in rows_items), 3) if rows_items else None,
            "path_pass_rate": round(mean(r.get("path_pass", True) for r in rows_runs), 3) if rows_runs else None,
            "full_pass_rate": round(mean(r.get("full_pass", r["pass"]) for r in rows_runs), 3) if rows_runs else None,
            f"full_pass^{K}": round(mean(x["full_pass_hat_k"] for x in rows_items), 3) if rows_items else None,
            "right_answer_wrong_path": sum(r["pass"] and not r.get("path_pass", True) for r in rows_runs),
            "exact_match_rate": round(mean(r["exact_match"] for r in rows_runs), 3) if rows_runs else None,
            "mean_similarity": round(mean(r["similarity"] for r in rows_runs), 3) if rows_runs else None,
            f"similar_rate(>={SIM_THRESHOLD})": round(mean(r["similarity"] >= SIM_THRESHOLD for r in rows_runs), 3)
            if rows_runs else None}


overall = summary(per_item, runs)
slices = {}
for field in ("intent", "difficulty", "language"):
    for val in sorted({x[field] for x in per_item}):
        slices[f"{field}={val}"] = summary([x for x in per_item if x[field] == val],
                                           [r for r in runs if r[field] == val])
agree = Counter((r["similarity"] >= SIM_THRESHOLD, r["pass"]) for r in runs)
cost = sum(r["cost_usd"] for r in runs)
scores = {"overall": overall, "slices": slices, "per_item": per_item,
          "similarity_vs_pass": {"similar_and_pass": agree[(True, True)], "similar_but_fail": agree[(True, False)],
                                 "different_but_pass": agree[(False, True)], "different_and_fail": agree[(False, False)]},
          "not_end_turn": Counter(s for r in runs for s in r["stop_reasons"] if s != "end_turn"),
          "failed_runs": sum(not r["pass"] for r in runs),
          "path_rules": Counter(f["rule"] for r in runs for f in r.get("path_fails", [])),
          "path_warnings": Counter(f["rule"] for r in runs for f in r.get("path_warns", [])),
          "failed_runs_possible_replay_artifact": sum(r.get("possible_replay_artifact", False) for r in runs),
          "errors": len(errors), "cost_usd": round(cost, 4),
          "cost_per_run": round(cost / len(runs), 5) if runs else None,
          "projected_full_usd": round(cost / len(runs) * len(golden) * K, 2) if runs else None,
          "agent": runs[0]["trajectory"]["agent"] if runs else None}
save_json(scores, out / "scores.json")

lines = [f"# Baseline {'dry run' if args.dry_run else ''}: {overall['items']} items x {K} runs\n",
         "| metric | value |", "|---|---|"] + [f"| {k} | {v} |" for k, v in overall.items()]
lines += ["", "| item | intent | diff | lang | passes | sim | exact | why it failed |", "|---|---|---|---|---|---|---|---|"]
for x in per_item:
    why = "; ".join(f"{f} (x{n})" for f, n in x["failures"].most_common(2))
    lines.append(f"| {x['item_id']} | {x['intent']} | {x['difficulty']} | {x['language']} | "
                 f"{x['passes']}/{x['runs']} | {x['mean_similarity']} | {x['exact_matches']} | {why} |")
(out / "report.md").write_text("\n".join(lines) + "\n")

print(json.dumps({k: v for k, v in scores.items() if k not in ("per_item", "slices")}, indent=1, default=str))
print("\n".join(lines[len(overall) + 4:]))
