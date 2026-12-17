"""Score every simulated conversation with two checks:
  goal  (evals/outcome.py): DB changes vs the scenario's answer key
  rules (evals/rules.py)  : every action allowed by the business rules (no answer key needed)
A conversation passes when both pass.

    uv run python scripts/score_outcomes.py data/raw/<run folder>

Free: reads the saved conversations, calls no model. Writes outcome_scores.json in the folder.
"""

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

from common.config import load_config, project_path
from evals.outcome import grade_outcome
from evals.rules import RuleChecker

run_dir = Path(sys.argv[1])
rows = [json.loads(line) for line in (run_dir / "conversations.jsonl").open()]
rows = [r for r in rows if "trajectory" in r]

cfg = load_config()
rules_cfg = cfg["business_rules"]
checker = RuleChecker(project_path(cfg["world"]["db_path"]), rules_cfg["refund_escalation_threshold_inr"],
                      rules_cfg.get("refund_window_days"), cfg["world"]["today"])
per = []
for r in rows:
    sc = r["scenario"]
    g = grade_outcome(sc, r["trajectory"]["db_diff"])
    rc = checker.check(r["trajectory"])
    per.append({"scenario_id": sc["scenario_id"], "intent": sc["intent"], "base_intent": sc["base_intent"],
                "difficulty": sc["difficulty"], "language": sc["language"],
                "goal_pass": g["pass"], "rules_ok": rc["ok"], "pass": g["pass"] and rc["ok"],
                "rule_violation": not rc["ok"], "violations": rc["violations"],
                "failures": g["failures"], "notes": g["notes"] + rc["notes"],
                "extra_actions": g["extra_actions"], "tickets": g["tickets"],
                "extra_escalations": g["extra_escalations"]})


def table(field):
    t = defaultdict(lambda: Counter())
    for p in per:
        c = t[p[field]]
        c["n"] += 1
        c["pass"] += p["pass"]
        c["violation"] += p["rule_violation"]
        c["extra_esc"] += p["extra_escalations"]
        c["no_order_id"] += "ticket without order ID" in p["notes"]
    return {k: dict(v) for k, v in sorted(t.items(), key=lambda kv: kv[1]["pass"] / kv[1]["n"])}


n = len(per)
summary = {
    "n": n, "pass": sum(p["pass"] for p in per), "rule_violations": sum(p["rule_violation"] for p in per),
    "extra_escalations_per_conversation": round(sum(p["extra_escalations"] for p in per) / n, 3),
    "tickets": sum(p["tickets"] for p in per),
    "conversations_with_ticket_missing_order_id": sum("ticket without order ID" in p["notes"] for p in per),
    "by_intent": table("intent"), "by_difficulty": table("difficulty"), "by_language": table("language"),
    "goal_failures": Counter(f.split(" on ")[0].split(":")[0] for p in per for f in p["failures"]).most_common(),
    "rule_violations_list": [(p["scenario_id"], v) for p in per for v in p["violations"]],
    "extra_actions": sum(len(p["extra_actions"]) for p in per),
    "split_refunds": [(p["scenario_id"], n) for p in per for n in p["notes"] if n.startswith("split")],
}
(run_dir / "outcome_scores.json").write_text(json.dumps({"summary": summary, "per_conversation": per},
                                                        indent=1, ensure_ascii=False))
print(f"Outcome pass: {summary['pass']}/{n} ({summary['pass'] / n:.1%}); rule violations: "
      f"{summary['rule_violations']}; extra escalations per conversation: "
      f"{summary['extra_escalations_per_conversation']}; tickets missing a known order ID: "
      f"{summary['conversations_with_ticket_missing_order_id']} conversations\n")
for field in ("by_intent", "by_difficulty", "by_language"):
    print(field)
    for k, c in summary[field].items():
        print(f"   {k:<24} {c['pass']:>4}/{c['n']:<4} {c['pass'] / c['n']:6.1%}   violations {c.get('violation', 0):>3}"
              f"   extra esc/chat {c.get('extra_esc', 0) / c['n']:.2f}")
print("\ngoal failures:", summary["goal_failures"])
print("rule violations:", summary["rule_violations_list"])
print("extra actions (allowed, not in the answer key):", summary["extra_actions"])
print("split refunds:", summary["split_refunds"])
