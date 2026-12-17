"""Stage 4, part A: tool-call accuracy (rules S-1, P-1 to P-5) on a folder of agent runs.

Free: it only reads saved trajectories.
    uv run python scripts/analyze_tools.py                       # the Stage 1 baseline (2,490 runs)
    uv run python scripts/analyze_tools.py --run runs/<...>      # any run folder with runs.jsonl
    uv run python scripts/analyze_tools.py --run runs/<...> --golden data/labels/extraction_hard_v1.jsonl

Writes tool_accuracy.json and tool_accuracy.md into the run folder.
"""

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from common.config import load_config, project_path  # noqa: E402
from common.runs import save_json  # noqa: E402
from evals.tool_schemas import fmt_failure, grade_calls, summarise  # noqa: E402
from evals.trajectory import load_own_orders  # noqa: E402

BASELINE = "runs/20261214-174525_baseline_anthropic"


def pct(x, n):
    return f"{x}/{n} ({100 * x / n:.1f}%)" if n else "–"


def analyse(runs: list[dict], items: dict, own: dict, group_key=None) -> dict:
    """Grade every call; optional group_key(run) splits the summary (e.g. strict on/off)."""
    groups = defaultdict(list)
    fails = defaultdict(list)
    for r in runs:
        if "trajectory" not in r or r["item_id"] not in items:
            continue
        g = group_key(r) if group_key else "all"
        recs = grade_calls(items[r["item_id"]], r["trajectory"], own)
        for rec in recs:
            rec["item_id"], rec["k"] = r["item_id"], r.get("k", 0)
        groups[g] += recs
        fails[g] += [x for x in recs if not x["correct_but_ticket_id"]]
    return {g: {"summary": summarise(recs), "n_calls": len(recs),
                "schema_valid": sum(x["checks"]["S-1"] for x in recs),
                "write_calls": sum(x["name"] in ("refund_order", "update_address", "escalate_to_human") for x in recs),
                "failures": [{"item_id": x["item_id"], "k": x["k"], "what": fmt_failure(x)} for x in fails[g]]}
            for g, recs in groups.items()}


def report(res: dict, title: str) -> list[str]:
    md = [f"# {title}", ""]
    names = {"P-1": "order", "P-2": "amount", "P-3": "method", "P-4": "address", "P-5r": "ticket reason",
             "P-5o": "ticket order ID", "S-1": "schema"}
    for g, r in res.items():
        md += [f"## {g}", "", f"- Tool calls: {r['n_calls']}. Schema-valid (S-1): {pct(r['schema_valid'], r['n_calls'])}.", "",
               "| Tool | Calls | Schema-valid | Correct (all rules) | Correct, ignoring ticket order ID | Per rule |",
               "|---|---|---|---|---|---|"]
        for name, s in r["summary"].items():
            rules = ", ".join(f"{names.get(k, k)} {v[0]}/{v[1]}" for k, v in s["by_rule"].items() if k != "S-1")
            md.append(f"| {name} | {s['calls']} | {s['schema_valid']} | {pct(s['correct'], s['calls'])} | "
                      f"{pct(s['correct_but_ticket_id'], s['calls'])} | {rules or '–'} |")
        src = {n: s["id_source"] for n, s in r["summary"].items() if "id_source" in s}
        if src:
            md += ["", "Where order IDs in calls came from (customer's words / an earlier tool result / nowhere): "
                   + "; ".join(f"{n} {v['customer']}/{v['tool']}/{v['none']}" for n, v in src.items())]
        kinds = Counter(f.split(" fails ")[1] + " on " + f.split("(")[0] for f in (x["what"] for x in r["failures"]))
        md += ["", f"Failures other than the ticket order ID: {len(r['failures'])}. By kind: "
               + (", ".join(f"{k} ×{v}" for k, v in kinds.most_common()) or "none"), ""]
        for f in r["failures"][:25]:
            md.append(f"- {f['item_id']}#{f['k']}: {f['what']}")
        md.append("")
    return md


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default=BASELINE)
    ap.add_argument("--golden", default="data/labels/golden_v1.jsonl")
    ap.add_argument("--split", help="trajectory.agent field to split by, e.g. strict_tools")
    args = ap.parse_args()
    cfg = load_config()
    run_dir = project_path(args.run)
    items = {json.loads(l)["item_id"]: json.loads(l) for l in open(project_path(args.golden))}
    own = load_own_orders(project_path(cfg["world"]["db_path"]))
    runs = [json.loads(l) for l in open(run_dir / "runs.jsonl")]
    key = (lambda r: f"{args.split}={r['trajectory']['agent'].get(args.split)}") if args.split else None
    res = analyse(runs, items, own, key)
    save_json(res, run_dir / "tool_accuracy.json")
    (run_dir / "tool_accuracy.md").write_text("\n".join(report(res, f"Tool-call accuracy: {args.run}")))
    print("\n".join(report(res, f"Tool-call accuracy: {args.run}"))[:6000])


if __name__ == "__main__":
    main()
