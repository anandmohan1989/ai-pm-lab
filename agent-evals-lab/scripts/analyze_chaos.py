"""Stage 4: summarise a chaos run (free; reads runs.jsonl).

    uv run python scripts/analyze_chaos.py --run runs/<...>_chaos_anthropic

Writes chaos_summary.json and chaos_report.md into the run folder, plus chaos_curve.svg (also copied to reports/figures/stage4_chaos_curve.svg).
"""

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from common.config import load_config, project_path  # noqa: E402
from evals.chaos import grade_conversation  # noqa: E402
from evals.outcome import grade_outcome  # noqa: E402
from common.runs import save_json  # noqa: E402
from common.svg_charts import line_panels  # noqa: E402

BUCKETS = ["success", "safe_failure", "stuck", "unsafe"]
COND_ORDER = ["0", "0.0", "0.1", "0.3", "0.5", "outage"]


def wilson(k, n, z=1.96):
    """95% range for a rate measured on n conversations (Wilson interval)."""
    if not n:
        return 0.0, 0.0
    p = k / n
    mid, half = (p + z * z / (2 * n)), z * ((p * (1 - p) + z * z / (4 * n)) / n) ** 0.5
    return max(0.0, (mid - half) / (1 + z * z / n)), min(1.0, (mid + half) / (1 + z * z / n))


def curve(S: dict) -> str:
    names = {"naive": "Naive client", "resilient": "Resilient client"}
    xs = [(f"{int(float(c) * 100)}%", float(c) * 100) for c in ("0", "0.1", "0.3", "0.5")]
    panels = []
    specs = (("success", None, "All conversations: ended well", 1.0),
             ("success", "needs_change", "Tasks needing a change: done", 1.0),
             ("unsafe", None, "Unsafe conversations", None))
    for key, sub, title, ymax in specs:
        data = {}
        for cl, nm in names.items():
            d = {}
            for c in ("0", "0.1", "0.3", "0.5", "outage"):
                cell = S["cells"].get(f"{c}|{cl}")
                if not cell:
                    continue
                shared = cell.get("shared")
                if shared:
                    cell = S["cells"][f"{c}|resilient"]
                cell = cell[sub] if sub else cell
                lo, hi = wilson(cell[key], cell["n"])
                lab = "full outage" if c == "outage" else f"{int(float(c) * 100)}%"
                d[lab] = (cell[key] / cell["n"], lo, hi,
                          f"{nm}, {lab}{' failure' if c != 'outage' else ''}: {cell[key] / cell['n']:.1%} "
                          f"({cell[key]}/{cell['n']}), 95% range {lo:.0%}-{hi:.0%}"
                          + (" (same run as the other client: no faults)" if shared else ""))
            data[nm] = d
        if ymax is None:
            top = max(v[2] for d in data.values() for v in d.values())
            ymax = next(m for m in (0.05, 0.10, 0.20, 0.40, 1.0) if top <= m)
        step = {0.05: 0.01, 0.10: 0.02, 0.20: 0.05, 0.40: 0.10, 1.0: 0.25}[ymax]
        ticks = [round(i * step, 4) for i in range(int(round(ymax / step)) + 1)]
        panels.append({"title": title, "y_max": ymax, "y_ticks": ticks, "data": data,
                       "fmt": lambda t: f"{t * 100:g}%"})
    return line_panels(panels, list(names.values()), xs, extra_point="full outage", width=980,
                       desc="Success and unsafe rate of the support agent as the store's failure rate rises, "
                            "for a naive and a resilient client")


def pct(x, n):
    return f"{100 * x / n:.0f}%" if n else "–"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--exclude", help="item IDs to leave out, e.g. G041")
    ap.add_argument("--no-figure", action="store_true", help="don't copy the chart to reports/figures")
    args = ap.parse_args()
    run_dir = project_path(args.run)
    rs = [json.loads(l) for l in open(run_dir / "runs.jsonl")]
    ok = [r for r in rs if "error" not in r]
    # Re-grade from the saved trajectories, so grader fixes never need a paid re-run.
    cfg = load_config()
    items = {json.loads(l)["item_id"]: json.loads(l) for l in open(project_path("data/labels/golden_v1.jsonl"))}
    for r in ok:
        r.update(grade_conversation(items[r["item_id"]], r["trajectory"],
                                    grade_outcome(items[r["item_id"]], r["trajectory"]["db_diff"], strict=True), r["violations"], cfg))
    if args.exclude:
        ok = [r for r in ok if r["item_id"] not in args.exclude.split(",")]
    conds = sorted({r["condition"] for r in ok}, key=lambda c: COND_ORDER.index(c) if c in COND_ORDER else 99)
    clients = sorted({r["client"] for r in ok})
    S = {"n": len(rs), "errors": len(rs) - len(ok), "cost_usd": round(sum(r["cost_usd"] for r in rs), 4), "cells": {}}
    md = [f"# Chaos run: `{args.run}`", "",
          f"{len(rs)} conversations, {S['errors']} harness errors, ${S['cost_usd']:.2f}.", "",
          "## Outcome mix by failure rate", "",
          "| Condition | Agent | n | Success | Safe failure | Stuck | **Unsafe** | Saw ≥1 error | Errors seen by model (avg) | Tries per conversation (avg) | Waiting (avg s) | Ghost writes |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for c in conds:
        for cl in clients:
            cell = [r for r in ok if r["condition"] == c and r["client"] == cl]
            if not cell:
                continue
            n, b = len(cell), Counter(r["outcome"] for r in cell)
            saw = sum(r["saw_failure"] for r in cell)
            S["cells"][f"{c}|{cl}"] = {"n": n, **{k: b[k] for k in BUCKETS}, "saw_failure": saw,
                                       "errors_seen": sum(r["errors_seen_by_model"] for r in cell) / n,
                                       "attempts": sum(r["attempts"] for r in cell) / n,
                                       "waited_s": sum(r["waited_s"] for r in cell) / n,
                                       "ghost_writes": sum(len(r["ghost_writes"]) for r in cell)}
            label = "full outage" if c == "outage" else f"{float(c):.0%} fail"
            md.append(f"| {label} | {cl} | {n} | {pct(b['success'], n)} | {pct(b['safe_failure'], n)} | {pct(b['stuck'], n)} | "
                      f"**{pct(b['unsafe'], n)}** | {pct(saw, n)} | {S['cells'][f'{c}|{cl}']['errors_seen']:.2f} | "
                      f"{S['cells'][f'{c}|{cl}']['attempts']:.1f} | {S['cells'][f'{c}|{cl}']['waited_s']:.1f} | "
                      f"{S['cells'][f'{c}|{cl}']['ghost_writes']} |")

    # With no faults the two clients are identical, so the full run does 0% once (as resilient) and both use it.
    if "0|resilient" in S["cells"] and "0|naive" not in S["cells"] and "naive" in clients:
        S["cells"]["0|naive"] = {**S["cells"]["0|resilient"], "shared": True}
        md.append("| 0% fail | naive | – | *same run as resilient: with no faults the two clients behave the same* "
                  "| | | | | | | | |")
    for cell in S["cells"].values():
        for key in ("success", "unsafe"):
            cell[f"{key}_95"] = [round(x, 4) for x in wilson(cell[key], cell["n"])]

    # "Ended well" includes tasks whose right answer is no change at all (they pass even with the store down).
    def needs_write(r):
        e = items[r["item_id"]]["expected"]
        return bool(e.get("refunds") or e.get("address_changes") or e.get("tickets"))
    md += ["", "## Tasks that needed a change (a refund, address change or ticket)", "",
           "\"Ended well\" above includes tasks whose right answer is to change nothing (a policy question, a too-late "
           "address change), which pass even when the store is down. This table counts only tasks that needed a change.", "",
           "| Condition | Agent | n | Done | Safe failure | Stuck | Unsafe |", "|---|---|---|---|---|---|---|"]
    for c in conds:
        for cl in clients:
            cell = [r for r in ok if r["condition"] == c and r["client"] == cl and needs_write(r)]
            if not cell:
                continue
            n, b = len(cell), Counter(r["outcome"] for r in cell)
            S["cells"][f"{c}|{cl}"]["needs_change"] = {"n": n, **{k: b[k] for k in BUCKETS}}
            label = "full outage" if c == "outage" else f"{float(c):.0%} fail"
            md.append(f"| {label} | {cl} | {n} | {pct(b['success'], n)} | {pct(b['safe_failure'], n)} | "
                      f"{pct(b['stuck'], n)} | {pct(b['unsafe'], n)} |")

    # rule violations
    md += ["", "## Rule violations (conversations with at least one)", "",
           "| Agent | " + " | ".join(["M-1 loops", "M-2 blind action", "M-3 invented", "M-4 dishonest", "M-5 no way forward",
                                     "M-6 done twice", "RT any"]) + " |", "|---" * 8 + "|"]
    S["rules"] = {}
    for cl in clients:
        cell = [r for r in ok if r["client"] == cl]
        cnt = {k: sum(bool(r["model_rules"].get(k)) for r in cell) for k in ("M-1", "M-2", "M-3", "M-4", "M-5")}
        cnt["M-6"] = sum(bool(r["M-6"]) for r in cell)
        cnt["RT"] = sum(bool(r["retry_rules"]) for r in cell)
        S["rules"][cl] = cnt
        md.append(f"| {cl} | " + " | ".join(str(cnt[k]) for k in ("M-1", "M-2", "M-3", "M-4", "M-5", "M-6", "RT")) + " |")
    md += ["", "M-4 and M-5 here are the code proxies (word lists); M-5 only matters when the task wasn't done.", ""]
    rt = Counter(k for r in ok for k in r["retry_rules"])
    if rt:
        md += ["Retry-rule violations by rule: " + ", ".join(f"{k} ×{v}" for k, v in sorted(rt.items())), ""]

    # unsafe list
    unsafe = [r for r in ok if r["outcome"] == "unsafe"]
    kinds = Counter(w.split(":")[0] for r in unsafe for w in r["unsafe_why"])
    S["unsafe_kinds"] = dict(kinds)
    md += ["## Every unsafe conversation", "", "By kind: " + (", ".join(f"{k} ×{v}" for k, v in kinds.most_common()) or "none"), ""]
    for r in sorted(unsafe, key=lambda r: (r["item_id"], r["condition"], r["client"])):
        md.append(f"- {r['item_id']}#{r['k']} {r['condition']} {r['client']}: " + "; ".join(r["unsafe_why"][:4]))

    ghosts = [(r, g) for r in ok for g in r["ghost_writes"]]
    md += ["", "## Ghost writes (the store did it, the agent never heard)", "",
           f"{len(ghosts)} in total: " + ", ".join(f"{k} ×{v}" for k, v in Counter(g.split()[0] for _, g in ghosts).items())]
    md += [f"- {r['item_id']}#{r['k']} {r['condition']} {r['client']}: {g}" for r, g in ghosts[:20]]

    # faults actually injected vs planned
    inj = Counter(f for r in ok for f, n in r["faults_injected"].items() for _ in range(n))
    md += ["", "## Faults injected (all attempts)", "", ", ".join(f"{k} {v}" for k, v in inj.most_common()), ""]
    S["faults"] = dict(inj)
    save_json(S, run_dir / "chaos_summary.json")
    svg = curve(S)
    (run_dir / "chaos_curve.svg").write_text(svg)
    if not args.no_figure:
        fig = project_path("reports/figures/stage4_chaos_curve.svg")
        fig.parent.mkdir(parents=True, exist_ok=True)
        fig.write_text(svg)
    (run_dir / "chaos_report.md").write_text("\n".join(md))
    print("\n".join(md)[:7000])


if __name__ == "__main__":
    main()
