"""Stage 5: replay the long-conversation scripts with each memory strategy (reports/stage5_plan.md).

Each conversation gets a fresh store copy. The customer's 20 messages are the saved script
(data/labels/memory_scripts_v1.jsonl), so every strategy sees exactly the same customer. After
turns 5, 10, 15 and 20 a hidden checkpoint question is asked on a copy of the conversation.
Every conversation is graded as it finishes (evals/memory.py).

Free plumbing check with the rule-based agent:
    uv run python scripts/run_memory.py --dry-run --agent scripted
Paid dry run (6 scripts x 3 strategies x 1 run = 18 conversations, about $0.60):
    uv run python scripts/run_memory.py --dry-run
Full run (30 x 3 x 3 = 270 conversations, about $6), resumable with --out:
    uv run python scripts/run_memory.py --k 3
Realism check (Step 6): Claude Haiku plays the customer LIVE from the same turn plan, full history only:
    uv run python scripts/run_memory.py --live --strategies full
"""

import argparse
import json
import sys
import threading
import traceback
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from common.config import load_config, make_world, project_path  # noqa: E402
from common.pricing import cost_usd  # noqa: E402
from common.runs import append_jsonl, new_run_dir, save_json  # noqa: E402
from evals.memory import CHECKPOINT_QUESTION, grade_memory  # noqa: E402
from support_agent.memory import make_memory  # noqa: E402
from simulator.memory_live import LiveCustomer, ScriptedLive  # noqa: E402
from support_agent.session import SupportSession  # noqa: E402

SCRIPTS = project_path("data/labels/memory_scripts_v1.jsonl")
SAMPLE_IDS = ["M01", "M07", "M13", "M19", "M25", "M26"]   # one per constraint type (the ones you reviewed in full)
# realism check: all 6 types, 4 of 5 variants, both languages; incl. the scripts where the fixed customer was the flaw
LIVE_IDS = ["M01", "M05", "M07", "M10", "M11", "M15", "M17", "M19", "M24", "M29"]

p = argparse.ArgumentParser()
p.add_argument("--dry-run", action="store_true", help="the 6 sample scripts, 1 run each")
p.add_argument("--live", action="store_true", help="realism check: a live simulated customer on LIVE_IDS")
p.add_argument("--scripts", nargs="*", help="only these script IDs")
p.add_argument("--k", type=int, default=1, help="runs per script and strategy")
p.add_argument("--strategies", default="full,summary,notes")
p.add_argument("--agent", choices=["anthropic", "scripted"])
p.add_argument("--workers", type=int, default=10)
p.add_argument("--max-cost", type=float, default=1.00, help="stop starting new runs after this many US$")
p.add_argument("--out", type=Path, help="existing run folder to resume")
args = p.parse_args()

cfg = load_config()
if args.agent:
    cfg["agent"]["provider"] = args.agent
scripts = {json.loads(l)["script_id"]: json.loads(l) for l in SCRIPTS.open()}
ids = args.scripts or (LIVE_IDS if args.live else SAMPLE_IDS if args.dry_run else list(scripts))
strategies = args.strategies.split(",")
jobs = [(sid, k, s) for k in range(1, args.k + 1) for sid in ids for s in strategies]

out = project_path(str(args.out)) if args.out else new_run_dir(
    f"memory{'_live' if args.live else ''}{'_dry' if args.dry_run else ''}_{cfg['agent']['provider']}")
runs_file = out / "runs.jsonl"
done = set()
if runs_file.exists():
    done = {(r["script_id"], r["k"], r["strategy"]) for r in map(json.loads, runs_file.open()) if "error" not in r}
    keep = [l for l in runs_file.open() if "error" not in json.loads(l)]
    runs_file.write_text("".join(keep))
jobs = [j for j in jobs if j not in done]
save_json({"scripts": ids, "strategies": strategies, "k": args.k, "live": args.live,
           "simulator": cfg["simulator"] if args.live else None, "agent": cfg["agent"], "memory": cfg["memory"]},
          out / "config.json")
print(f"{len(jobs)} conversations to run -> {out.relative_to(ROOT)} (cost cap ${args.max_cost:.2f})")


def no_cache_cost(model: str, rows: list[dict]) -> float:
    return sum(cost_usd(model, r["input_tokens"] + r["cache_read_tokens"] + r["cache_write_tokens"],
                        r["output_tokens"]) for r in rows)


def run_one(sid: str, k: int, strategy: str) -> dict:
    sc = scripts[sid]
    world = make_world(cfg)
    mem = make_memory(cfg, strategy)
    session = SupportSession(world, sc["customer_id"], cfg, task_id=f"{sid}#{k}|{strategy}", memory=mem)
    cps = set(cfg["memory"]["checkpoint_turns"])
    cust = None
    if args.live:
        sim = cfg["simulator"]
        cust = (LiveCustomer(sc, sim["model"], sim["effort"], sim["max_tokens"])
                if cfg["agent"]["provider"] == "anthropic" else ScriptedLive(sc))
    history = []
    for t in range(1, 21):
        msg = cust.message(t, history) if cust else sc["messages"][t - 1]
        reply = session.send(msg)
        history += [("customer", msg), ("assistant", reply or "")]
        if t in cps:
            session.side_question(CHECKPOINT_QUESTION, label=f"cp{t}")
    traj = session.trajectory()
    graded = grade_memory(sc, traj)
    llm = [s for t in traj["turns"] for s in t["steps"] if s["type"] == "llm"]
    model = traj["agent"]["model"]
    writer = traj["memory"]["log"]
    side = traj["side_questions"]
    cost = {"agent": round(sum(s["cost_usd"] for s in llm), 6),
            "agent_no_cache": round(no_cache_cost(model, llm), 6),
            "writer": round(sum(w.get("cost_usd", 0) for w in writer), 6),
            "checkpoints": round(sum(s["cost_usd"] for s in side), 6),
            "checkpoints_no_cache": round(no_cache_cost(model, side), 6)}
    cost["simulator"] = cust.cost if cust else 0.0
    cost["conversation"] = round(cost["agent"] + cost["writer"], 6)              # what a real chat costs
    cost["conversation_no_cache"] = round(cost["agent_no_cache"] + cost["writer"], 6)
    return {"script_id": sid, "k": k, "strategy": strategy, "ctype": sc["ctype"], "variant": sc["variant"],
            "language": sc["language"], **graded, "cost": cost,
            "cost_usd": round(cost["conversation"] + cost["checkpoints"] + cost["simulator"], 6),
            "live_flags": cust.flags if cust else [],
            "tokens_in": sum(s["input_tokens"] + s["cache_read_tokens"] + s["cache_write_tokens"] for s in llm),
            "cache_read_share": round(sum(s["cache_read_tokens"] for s in llm)
                                      / max(1, sum(s["input_tokens"] + s["cache_read_tokens"] + s["cache_write_tokens"]
                                                   for s in llm)), 3),
            "llm_calls": len(llm), "writer_calls": len(writer), "trajectory": traj}


spent, stop, lock = [0.0], threading.Event(), threading.Lock()


def job(j):
    if stop.is_set():
        return
    try:
        res = run_one(*j)
    except Exception as e:  # one broken run must not kill the batch
        res = {"script_id": j[0], "k": j[1], "strategy": j[2], "error": f"{type(e).__name__}: {e}",
               "traceback": traceback.format_exc(limit=5), "cost_usd": 0.0}
    with lock:
        spent[0] += res["cost_usd"]
        if spent[0] >= args.max_cost:
            stop.set()
        append_jsonl(res, runs_file)
        n = sum(1 for _ in runs_file.open())
        if n % 10 == 0:
            print(f"  {n} done, ${spent[0]:.3f}", flush=True)


with ThreadPoolExecutor(args.workers) as ex:
    list(ex.map(job, jobs))

rs = [json.loads(l) for l in runs_file.open()]
errs = [r for r in rs if "error" in r]
ok = [r for r in rs if "error" not in r]
print(f"\n{len(rs)} conversations, {len(errs)} errors, ${sum(r['cost_usd'] for r in rs):.3f}")
for e in errs[:3]:
    print(e["error"], e["traceback"][-600:])
table = defaultdict(Counter)
for r in ok:
    table[r["strategy"]][r["k1"]["result"]] += 1
for s in strategies:
    rows = [r for r in ok if r["strategy"] == s]
    if not rows:
        continue
    rec = Counter(x["result"] for r in rows for x in r["recall"])
    print(f"{s:8s} K-1 {dict(table[s])} | K-2 pass {sum(r['k2']['pass'] for r in rows)}/{len(rows)} | recall {dict(rec)}"
          f" | checkpoints {sum(r['checkpoint_score'] or 0 for r in rows) / len(rows):.2f}"
          f" | $/chat {sum(r['cost']['conversation'] for r in rows) / len(rows):.4f}"
          f" (no cache {sum(r['cost']['conversation_no_cache'] for r in rows) / len(rows):.4f})")
print(f"Analyse: uv run python scripts/analyze_memory.py --run {out.relative_to(ROOT)}")
