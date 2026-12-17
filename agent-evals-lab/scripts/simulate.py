"""Stage 1: simulate "production" conversations between fake customers and the support agent.

Free plumbing check (template customer + rule-based agent, no API calls):
    uv run python scripts/simulate.py --n 15 --dry-run --user scripted --agent scripted

Paid dry run (Haiku plays both sides; about $0.05 for 15):
    uv run python scripts/simulate.py --n 15 --dry-run

--dry-run makes a small batch cover every intent, difficulty and language at least once.
Output: data/raw/<timestamp>_<name>/conversations.jsonl + summary.json (git-ignored).
"""

import argparse
import datetime as dt
import json
from collections import Counter
from pathlib import Path

import yaml

from common.config import load_config, make_world, project_path
from simulator.run import simulate_many
from simulator.scenarios import ScenarioSampler

p = argparse.ArgumentParser()
p.add_argument("--n", type=int, default=15)
p.add_argument("--dry-run", action="store_true", help="cover every intent at least once")
p.add_argument("--user", choices=["llm", "scripted"], default="llm")
p.add_argument("--agent", choices=["anthropic", "scripted"], help="override config.yaml")
p.add_argument("--seed", type=int, default=7)
p.add_argument("--workers", type=int, default=4)
p.add_argument("--max-cost", type=float, default=1.00, help="stop starting new conversations after this many US$")
p.add_argument("--name", default=None)
p.add_argument("--scenarios", type=Path, help="run planned scenarios from a JSONL file (e.g. a golden top-up)")
p.add_argument("--start", type=int, default=0, help="with --scenarios: skip this many (dry run first, then the rest)")
args = p.parse_args()

cfg = load_config()
if args.agent:
    cfg["agent"]["provider"] = args.agent
taxonomy = yaml.safe_load(project_path("data/labels/intent_taxonomy.yaml").read_text())
threshold = cfg["business_rules"]["refund_escalation_threshold_inr"]
window = cfg["business_rules"].get("refund_window_days")
if args.scenarios:
    planned = [json.loads(line) for line in args.scenarios.open()]
    scenarios = planned[args.start:args.start + args.n]
else:
    scenarios = ScenarioSampler(make_world(cfg), taxonomy, threshold, seed=args.seed,
                                refund_window_days=window).sample(
        args.n, cover_all=args.dry_run)

name = args.name or ("dryrun" if args.dry_run else "sim") + f"_{args.n}"
out_dir = project_path("data/raw") / f"{dt.datetime.now():%Y%m%d-%H%M%S}_{name}"
out_dir.mkdir(parents=True)
agent_label = "scripted (free)" if cfg["agent"]["provider"] == "scripted" else cfg["agent"]["model"]
user_label = "scripted (free)" if args.user == "scripted" else cfg["simulator"]["model"]
print(f"{len(scenarios)} conversations | agent: {agent_label} | customer: {user_label} | "
      f"cost cap ${args.max_cost:.2f}\n")


def progress(res, spent):
    sc = res["scenario"]
    status = (f"ERROR {res['error']}" if "error" in res else res.get("skipped") or
              f"{len(res['transcript']) // 2} turns, {res['trajectory']['totals']['tool_calls']} tools, "
              f"{res['trajectory']['db_diff']['n_changes']} DB changes, ${res['cost_usd']:.4f}")
    print(f"  {sc['scenario_id']} {sc['intent']:<24} {sc['difficulty']:<6} {sc['language']:<8} "
          f"{status}   (spent ${spent:.4f})", flush=True)


results = simulate_many(cfg, scenarios, args.user, workers=args.workers, max_cost_usd=args.max_cost,
                        on_done=progress)

with (out_dir / "conversations.jsonl").open("w") as f:
    for r in results:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")

ok = [r for r in results if "trajectory" in r]
agent_cost = sum(r["trajectory"]["totals"]["cost_usd"] for r in ok)
sim_cost = sum(r["simulator"]["cost_usd"] for r in ok)
tok = lambda key: sum(r["trajectory"]["totals"][key] for r in ok)  # noqa: E731
summary = {
    "n_requested": len(scenarios), "n_ok": len(ok),
    "n_error": sum("error" in r for r in results), "n_skipped": sum("skipped" in r for r in results),
    "agent": {"provider": cfg["agent"]["provider"], "model": cfg["agent"]["model"],
              "input_tokens": tok("input_tokens"), "output_tokens": tok("output_tokens"),
              "llm_calls": tok("llm_calls"), "cost_usd": round(agent_cost, 5)},
    "simulator": {"kind": args.user, "model": cfg["simulator"]["model"],
                  "input_tokens": sum(r["simulator"]["input_tokens"] for r in ok),
                  "output_tokens": sum(r["simulator"]["output_tokens"] for r in ok),
                  "calls": sum(len(r["simulator"]["calls"]) for r in ok), "cost_usd": round(sim_cost, 5)},
    "total_cost_usd": round(agent_cost + sim_cost, 5),
    "cost_per_conversation_usd": round((agent_cost + sim_cost) / max(len(ok), 1), 6),
    "avg_customer_turns": round(sum(len(r["transcript"]) // 2 for r in ok) / max(len(ok), 1), 2),
    "ended_by": dict(Counter(r["ended_by"] for r in ok)),
    "with_db_changes": sum(r["trajectory"]["db_diff"]["n_changes"] > 0 for r in ok),
}
summary["projected_cost_2000_usd"] = round(summary["cost_per_conversation_usd"] * 2000, 2)
(out_dir / "summary.json").write_text(json.dumps(summary, indent=2))
print("\n" + json.dumps(summary, indent=2))
print(f"\nSaved: {out_dir.relative_to(Path.cwd()) if out_dir.is_relative_to(Path.cwd()) else out_dir}")
