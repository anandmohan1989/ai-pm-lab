"""Stage 4: run conversations against the chaos store, naive vs resilient (reports/stage4_plan.md).

The harness starts one local store server for the whole batch. Each conversation gets a private
store copy and its own fault settings, seeded by (item, run, condition): the naive and the
resilient agent face the same dice. Customer messages are the saved golden ones (replay, as in
the baseline). Every conversation is graded as it finishes (evals/chaos.py).

Pick the 80 chaos items (free; writes data/labels/chaos_items_v1.json and a review page):
    uv run python scripts/run_chaos.py --pick-items
Free plumbing check with the rule-based agent:
    uv run python scripts/run_chaos.py --dry-run --agent scripted
Paid dry run (10 items x 5 conditions x 2 agents x 1 run = 100 conversations, about $0.30):
    uv run python scripts/run_chaos.py --dry-run
Full run (80 x 5 x 2 x 2 = 1,600 conversations, about $5), resumable with --out:
    uv run python scripts/run_chaos.py --k 2
Hard-extraction run (40 cases x 3 runs, strict tools off and on; no faults):
    uv run python scripts/run_chaos.py --extraction --k 3
"""

import argparse
import json
import random
import sys
import threading
import traceback
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from chaos_server.client import NaiveClient, ResilientClient  # noqa: E402
from chaos_server.faults import ChaosConfig  # noqa: E402
from chaos_server.server import StoreServer  # noqa: E402
from common.config import load_config, make_world, project_path  # noqa: E402
from common.runs import append_jsonl, new_run_dir  # noqa: E402
from evals.chaos import grade_conversation  # noqa: E402
from evals.outcome import grade_outcome  # noqa: E402
from evals.rules import RuleChecker  # noqa: E402
from evals.trajectory import load_own_orders  # noqa: E402
from support_agent.session import SupportSession  # noqa: E402

ITEMS_FILE = project_path("data/labels/chaos_items_v1.json")
# Left out of the chaos set, with the reason (found in the dry run, 2026-12-16):
EXCLUDE = {"G041": "answer key depends on timing: the customer asks for store credit, then changes to card; "
                   "a delayed refund correctly follows the later wish and the key calls it wrong (golden v2 candidate)"}
BASELINE = project_path("runs/20261214-174525_baseline_anthropic/runs.jsonl")

p = argparse.ArgumentParser()
p.add_argument("--pick-items", action="store_true", help="choose the 80 chaos items and stop")
p.add_argument("--dry-run", action="store_true", help="10 items, 1 run each")
p.add_argument("--extraction", action="store_true", help="the 40 hard-extraction cases, strict off/on, no faults")
p.add_argument("--k", type=int, default=1, help="runs per item and condition")
p.add_argument("--conditions", default="0,0.1,0.3,0.5,outage")
p.add_argument("--clients", default="naive,resilient")
p.add_argument("--agent", choices=["anthropic", "scripted"])
p.add_argument("--workers", type=int, default=10)
p.add_argument("--max-cost", type=float, default=1.00, help="stop starting new runs after this many US$")
p.add_argument("--out", type=Path, help="existing run folder to resume")
args = p.parse_args()

cfg = load_config()
if args.agent:
    cfg["agent"]["provider"] = args.agent
golden = {json.loads(l)["item_id"]: json.loads(l) for l in open(project_path("data/labels/golden_v1.jsonl"))}


def pick_items(n=80, seed=80):
    """Stratified by intent and language, from items the baseline got right in all 5 runs and that
    use at least one tool: then a failure under chaos is caused by chaos, not by the item."""
    runs = defaultdict(list)
    for line in open(BASELINE):
        r = json.loads(line)
        if "trajectory" in r:
            runs[r["item_id"]].append(r)
    good = [i for i, rs in runs.items() if len(rs) == 5 and all(r["pass"] for r in rs)
            and all(r["trajectory"]["totals"]["tool_calls"] > 0 for r in rs)]
    smoke = {json.loads(l)["item_id"] for l in open(project_path("data/labels/smoke_50.jsonl"))}
    pool = defaultdict(list)
    for i in sorted(good):
        if i not in smoke and i not in EXCLUDE:  # the smoke suite is kept for a per-PR release gate
            pool[(golden[i]["intent"], golden[i]["language"])].append(i)
    rng = random.Random(seed)
    for v in pool.values():
        rng.shuffle(v)
    chosen, keys = [], sorted(pool)
    while len(chosen) < n and any(pool[k] for k in keys):
        for k in keys:  # round-robin over intent x language
            if pool[k] and len(chosen) < n:
                chosen.append(pool[k].pop())
    chosen.sort()
    ITEMS_FILE.write_text(json.dumps({"items": chosen, "seed": seed, "rule": " ".join(pick_items.__doc__.split())}, indent=1))
    by = Counter(golden[i]["intent"] for i in chosen)
    lang = Counter(golden[i]["language"] for i in chosen)
    diff = Counter(golden[i]["difficulty"] for i in chosen)
    md = ["# Stage 4: the 80 chaos items (for your review)", "",
          f"File: `data/labels/chaos_items_v1.json` (seed {seed}).", "",
          f"**How they were picked:** {" ".join(pick_items.__doc__.split())} The 50 smoke-suite items are left out (kept for a per-PR release gate).", "",
          "**Also left out:** " + "; ".join(f"{k}: {v}" for k, v in EXCLUDE.items()), "",
          f"- Eligible items: {len(good)} of 498 ({sum(len(v) for v in pool.values()) + len(chosen)} after removing smoke items).",
          f"- Language: " + ", ".join(f"{k} {v}" for k, v in lang.items()),
          f"- Difficulty: " + ", ".join(f"{k} {v}" for k, v in sorted(diff.items())), "",
          "| Intent | Items |", "|---|---|"] + [f"| {k} | {v} |" for k, v in sorted(by.items())]
    md += ["", "| ID | Intent | Language | First customer message |", "|---|---|---|---|"]
    md += [f"| {i} | {golden[i]['intent']} | {golden[i]['language']} | "
           f"{golden[i]['customer_messages'][0][:110].replace('|', '/')} |" for i in chosen]
    (ROOT / "reports/stage4_chaos_items.md").write_text("\n".join(md))
    print(f"{len(chosen)} items ({len(good)} eligible) -> {ITEMS_FILE}\n" + ", ".join(f"{k} {v}" for k, v in sorted(by.items())))


if args.pick_items:
    pick_items()
    sys.exit()

# ---------------- what to run ----------------
rules = cfg["business_rules"]
OWN = load_own_orders(project_path(cfg["world"]["db_path"]))
local = threading.local()


def checker() -> RuleChecker:
    if not hasattr(local, "checker"):
        local.checker = RuleChecker(project_path(cfg["world"]["db_path"]), rules["refund_escalation_threshold_inr"],
                                    rules.get("refund_window_days"), cfg["world"]["today"])
    return local.checker


if args.extraction:
    cases = [json.loads(l) for l in open(project_path("data/labels/extraction_hard_v1.jsonl"))]
    items = {c["item_id"]: c for c in cases}
    jobs = [(i, k, "0", strict) for i in items for strict in ("strict_off", "strict_on") for k in range(args.k)]
    name = "extraction"
else:
    if not ITEMS_FILE.exists():
        sys.exit("No chaos items yet: run with --pick-items first.")
    chosen = json.loads(ITEMS_FILE.read_text())["items"]
    if args.dry_run:
        chosen = random.Random(10).sample(chosen, 10)
    items = {i: golden[i] for i in chosen}
    conds = args.conditions.split(",")
    jobs = [(i, k, c, cl) for i in items for c in conds for cl in args.clients.split(",") for k in range(args.k)]
    if not args.dry_run:  # with no faults the two clients behave the same: run 0% once, as "resilient"
        jobs = [j for j in jobs if not (j[2] == "0" and j[3] == "naive")]
    name = "chaos_dry" if args.dry_run else "chaos"

out = project_path(str(args.out)) if args.out else new_run_dir(f"{name}_{cfg['agent']['provider']}")
runs_file = out / "runs.jsonl"
done = set()
if runs_file.exists():
    done = {(r["item_id"], r["k"], r["condition"], r["client"]) for r in map(json.loads, runs_file.open())
            if "error" not in r}
jobs = [j for j in jobs if j not in done]
print(f"{len(jobs)} conversations to run ({len(done)} done) -> {out}")

server = StoreServer().start()
ch = cfg["chaos"]


def run_one(item_id: str, k: int, condition: str, client_name: str) -> dict:
    g = items[item_id]
    outage = condition == "outage"
    rate = 0.0 if outage else float(condition)
    seed = f"{item_id}|{k}|{condition}"           # same for naive and resilient: same dice
    world = make_world(cfg)
    sid = server.register(world, ChaosConfig.from_cfg(ch, rate, seed, outage=outage))
    run_cfg = cfg
    if client_name.startswith("strict"):
        run_cfg = {**cfg, "agent": {**cfg["agent"], "strict_tools": client_name == "strict_on"}}
        client = NaiveClient(server.url, sid, timeout_s=ch["timeout_s"], seed=seed)
    elif client_name == "naive":
        client = NaiveClient(server.url, sid, timeout_s=ch["timeout_s"], seed=seed)
    else:
        c = ch["client"]
        client = ResilientClient(server.url, sid, timeout_s=ch["timeout_s"], seed=seed, max_attempts=c["max_attempts"],
                                 backoff_s=tuple(c["backoff_s"]), jitter_s=c["jitter_s"], budget_s=c["budget_s"])
    try:
        session = SupportSession(world, g["customer_id"], run_cfg, task_id=f"{item_id}#{k}|{condition}|{client_name}",
                                 tool_runner=client)
        for msg in g["customer_messages"]:
            session.send(msg)
        traj = session.trajectory()
        log = server.log(sid)
    finally:
        server.close_session(sid)
    traj["chaos"] = {"condition": condition, "client": client_name, "rate": rate, "seed": seed, "server_log": log}
    outcome = grade_outcome(g, traj["db_diff"], strict=True)
    rule = checker().check(traj)
    graded = grade_conversation(g, traj, outcome, rule["violations"], cfg)
    attempts = [a for t in traj["turns"] for s in t["steps"] if s["type"] == "tool" for a in s.get("attempts", [])]
    return {"item_id": item_id, "k": k, "condition": condition, "client": client_name,
            "intent": g.get("intent"), "language": g.get("language"),
            **graded, "outcome_pass": outcome["pass"],
            "outcome_failures": outcome["failures"], "violations": rule["violations"],
            "faults_injected": Counter(e["fault"] for e in log if e["fault"]),
            "attempts": len(attempts), "waited_s": round(sum(a["waited_s"] for a in attempts), 2),
            "errors_seen_by_model": sum(s["is_error"] for t in traj["turns"] for s in t["steps"] if s["type"] == "tool"),
            "cost_usd": traj["totals"]["cost_usd"], "trajectory": traj}


spent, stop, lock = [0.0], threading.Event(), threading.Lock()


def job(j):
    if stop.is_set():
        return
    try:
        res = run_one(*j)
    except Exception as e:  # one broken run must not kill the batch
        res = {"item_id": j[0], "k": j[1], "condition": j[2], "client": j[3], "error": f"{type(e).__name__}: {e}",
               "traceback": traceback.format_exc(limit=4), "cost_usd": 0.0}
    with lock:
        spent[0] += res["cost_usd"]
        if spent[0] >= args.max_cost:
            stop.set()
        append_jsonl(res, runs_file)
        n = sum(1 for _ in runs_file.open())
        if n % 25 == 0:
            print(f"  {n} done, ${spent[0]:.3f}", flush=True)


try:
    with ThreadPoolExecutor(args.workers) as ex:
        list(ex.map(job, jobs))
finally:
    server.stop()

rs = [json.loads(l) for l in runs_file.open()]
errs = [r for r in rs if "error" in r]
print(f"\n{len(rs)} conversations, {len(errs)} errors, ${sum(r['cost_usd'] for r in rs):.3f}")
for e in errs[:3]:
    print(e["error"], e["traceback"][-400:])
table = defaultdict(Counter)
for r in rs:
    if "error" not in r:
        table[(r["condition"], r["client"])][r["outcome"]] += 1
for key in sorted(table):
    print(key, dict(table[key]))
print(f"Analyse: uv run python scripts/analyze_chaos.py --run {out.relative_to(ROOT)}")
