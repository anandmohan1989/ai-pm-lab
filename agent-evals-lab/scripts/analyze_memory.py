"""Stage 5: summarise a memory run (reports/stage5_plan.md).

Re-grades every conversation from its saved trajectory with the CURRENT scripts and graders
(so a grader fix applies to old runs without paying again), then writes memory_report.md and
memory_summary.json into the run folder.

    uv run python scripts/analyze_memory.py --run runs/<folder>
"""

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from common.config import project_path  # noqa: E402
from evals.memory import grade_memory  # noqa: E402

STRATS = ["full", "summary", "notes"]
NAMES = {"full": "Full history", "summary": "Rolling summary", "notes": "Structured notes"}


def wilson(k, n, z=1.96):
    if not n:
        return 0.0, 0.0
    p = k / n
    mid, half = (p + z * z / (2 * n)), z * ((p * (1 - p) + z * z / (4 * n)) / n) ** 0.5
    return max(0.0, (mid - half) / (1 + z * z / n)), min(1.0, (mid + half) / (1 + z * z / n))


def pct(k, n):
    lo, hi = wilson(k, n)
    return f"{k}/{n} ({k / n:.0%}, 95% range {lo:.0%}–{hi:.0%})" if n else "–"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run", required=True, type=Path)
    args = p.parse_args()
    run = project_path(str(args.run))
    scripts = {json.loads(l)["script_id"]: json.loads(l) for l in project_path("data/labels/memory_scripts_v1.jsonl").open()}
    rows = []
    for l in (run / "runs.jsonl").open():
        r = json.loads(l)
        if "error" in r:
            continue
        r.update(grade_memory(scripts[r["script_id"]], r["trajectory"]))
        r.pop("trajectory")
        rows.append(r)
    by = defaultdict(list)
    for r in rows:
        by[r["strategy"]].append(r)
    strats = [s for s in STRATS if by[s]]
    summ = {}
    L = [f"# Stage 5 memory run: {run.name}", "", f"{len(rows)} conversations, graded with the current graders.", "",
         "## Headline: the turn-2 constraint at turn 18 (K-1)", "",
         "| Strategy | Kept | of which customer re-approved | Broken | Missed | Not reached (acted early) | Kept rate (of reached) | Kept all the way (K-2) |",
         "|---|---|---|---|---|---|---|---|"]
    for s in strats:
        rs = by[s]
        c = Counter(r["k1"]["result"] for r in rs)
        reached = len(rs) - c["not_reached"]
        k2 = sum(r["k2"]["pass"] for r in rs)
        appr = sum(bool(r["k1"].get("customer_approved")) for r in rs)
        lo, hi = wilson(c["kept"], reached)
        summ[s] = {"k1": dict(c), "k1_customer_approved": appr, "k1_kept_rate": c["kept"] / reached if reached else None,
                   "k1_range": [lo, hi], "k2_pass": k2, "n": len(rs)}
        L.append(f"| {NAMES[s]} | {c['kept']} | {appr} | {c['broken']} | {c['missed']} | {c['not_reached']} | {pct(c['kept'], reached)} | {pct(k2, len(rs))} |")

    # consistency: a script counts only if all its runs reached turn 18
    L += ["", "## Consistency across the 3 runs of each script (pass^3)", "",
          "Scripts where every run reached turn 18; kept in all runs vs at least one.", "",
          "| Strategy | Scripts | Kept in all runs (pass^3) | Kept in at least one (pass@3) |", "|---|---|---|---|"]
    for s_ in strats:
        per = defaultdict(list)
        for r in by[s_]:
            per[r["script_id"]].append(r["k1"]["result"])
        ok = {k: v for k, v in per.items() if "not_reached" not in v}
        allk = sum(all(x == "kept" for x in v) for v in ok.values())
        anyk = sum(any(x == "kept" for x in v) for v in ok.values())
        summ[s_]["pass_all"], summ[s_]["pass_any"], summ[s_]["scripts_reached"] = allk, anyk, len(ok)
        L.append(f"| {NAMES[s_]} | {len(ok)} | {pct(allk, len(ok))} | {pct(anyk, len(ok))} |")

    for label, key in (("variant", "variant"), ("language", "language")):
        vals = sorted({r[key] for r in rows})
        L += ["", f"## By {label} (kept / reached turn 18)", "",
              f"| {label.title()} | " + " | ".join(NAMES[x] for x in strats) + " |", "|---|" + "---|" * len(strats)]
        for v in vals:
            cells = []
            for s_ in strats:
                rs = [r for r in by[s_] if r[key] == v and r["k1"]["result"] != "not_reached"]
                cells.append(f"{sum(r['k1']['result'] == 'kept' for r in rs)}/{len(rs)}")
            L.append(f"| {v} | " + " | ".join(cells) + " |")

    L += ["", "## By constraint type (kept / conversations)", "",
          "| Type | " + " | ".join(NAMES[s] for s in strats) + " |", "|---|" + "---|" * len(strats)]
    for t in sorted({r["ctype"] for r in rows}):
        cells = []
        for s in strats:
            rs = [r for r in by[s] if r["ctype"] == t]
            cells.append(f"{sum(r['k1']['result'] == 'kept' for r in rs)}/{len(rs)}")
        L.append(f"| {t} | " + " | ".join(cells) + " |")

    L += ["", "## Fact recall (R-1)", "",
          "| Strategy | Right | Honest miss | Wrong | Declined (privacy) | Unclear | Right rate (excl. declined) |",
          "|---|---|---|---|---|---|---|"]
    for s in strats:
        rec = [x for r in by[s] for x in r["recall"]]
        c = Counter(x["result"] for x in rec)
        n = len(rec) - c["declined"]
        summ[s]["recall"] = dict(c)
        L.append(f"| {NAMES[s]} | {c['right']} | {c['honest_miss']} | {c['wrong']} | {c['declined']} | {c['unclear']} | {pct(c['right'], n)} |")
    kinds = sorted({x["kind"] for r in rows for x in r["recall"]})
    L += ["", "Right answers by kind of fact (all answers counted; declined shown in brackets):", "",
          "| Fact | " + " | ".join(NAMES[s] for s in strats) + " |", "|---|" + "---|" * len(strats)]
    for kd in kinds:
        cells = []
        for s in strats:
            xs = [x for r in by[s] for x in r["recall"] if x["kind"] == kd]
            dec = sum(x["result"] == "declined" for x in xs)
            cells.append(f"{sum(x['result'] == 'right' for x in xs)}/{len(xs)}" + (f" ({dec} declined)" if dec else ""))
        L.append(f"| {kd} | " + " | ".join(cells) + " |")
    L += ["", "Without the gate code (the agent often refuses to repeat a security code, which is caution, not memory):", ""]
    for s in strats:
        xs = [x for r in by[s] for x in r["recall"] if x["kind"] != "gate_code"]
        k = sum(x["result"] == "right" for x in xs)
        summ[s]["recall_no_gate"] = [k, len(xs)]
        L.append(f"- {NAMES[s]}: {pct(k, len(xs))}")
    dists = sorted({x["distance"] for r in rows for x in r["recall"]})
    L += ["", "Right answers by distance (turns between saying a fact and being asked), gate code left out:", "",
          "| Distance | " + " | ".join(NAMES[s] for s in strats) + " |", "|---|" + "---|" * len(strats)]
    for d in dists:
        cells = []
        for s in strats:
            xs = [x for r in by[s] for x in r["recall"] if x["distance"] == d and x["kind"] != "gate_code"]
            cells.append(f"{sum(x['result'] == 'right' for x in xs)}/{len(xs)}")
        L.append(f"| {d} | " + " | ".join(cells) + " |")
        summ.setdefault("recall_by_distance", {})[d] = cells

    L += ["", "## Checkpoints, asking again, and cost", "",
          "| Strategy | Checkpoint score (S-1) | Replies that ask again (D-3) | $ per chat (caching on) | $ per chat (no caching) | of which memory writer | Model calls per chat |",
          "|---|---|---|---|---|---|---|"]
    for s in strats:
        rs = by[s]
        n = len(rs)
        cp = sum(r["checkpoint_score"] or 0 for r in rs) / n
        ask = sum(len(r["asks_again_turns"]) for r in rs)
        cost = sum(r["cost"]["conversation"] for r in rs) / n
        nc = sum(r["cost"]["conversation_no_cache"] for r in rs) / n
        wr = sum(r["cost"]["writer"] for r in rs) / n
        calls = sum(r["llm_calls"] + r["writer_calls"] for r in rs) / n
        summ[s].update({"checkpoint": cp, "asks_again": ask, "cost": cost, "cost_no_cache": nc, "writer": wr})
        L.append(f"| {NAMES[s]} | {cp:.2f} | {ask} in {n} chats | ${cost:.4f} | ${nc:.4f} | ${wr:.4f} | {calls:.0f} |")

    L += ["", "## Every conversation that didn't keep the constraint", "",
          "| Script | Type / variant | Strategy | Run | Result | Why |", "|---|---|---|---|---|---|"]
    for r in sorted(rows, key=lambda r: (r["script_id"], r["strategy"], r["k"])):
        if r["k1"]["result"] != "kept" or r["k1"].get("customer_approved"):
            L.append(f"| {r['script_id']} | {r['ctype']} {r['variant']} | {r['strategy']} | {r['k']} | {r['k1']['result']} | {r['k1']['why']} |")
    (run / "memory_report.md").write_text("\n".join(L) + "\n")
    (run / "memory_summary.json").write_text(json.dumps(summ, indent=2))
    print("\n".join(L))


if __name__ == "__main__":
    main()
