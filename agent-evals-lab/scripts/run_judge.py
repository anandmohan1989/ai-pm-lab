"""Run LLM judges over a judge set and score the judges themselves (Stage 3 tryout).

    # free plumbing check with the fake judge
    uv run python scripts/run_judge.py --judges scripted:fake --limit 5
    # the tryout (paid): 40 conversations x judges x modes
    uv run python scripts/run_judge.py          # judges, rubric and spend cap from config.yaml

Results are cached by (judge, mode, exact prompt), so a rerun only pays for what is new.
--max-usd stops sending new calls once the spend reaches the cap.
Writes runs/<timestamp>_judge_tryout/: judgments.jsonl, summary.json, report.md
"""

import argparse
import json
import sys
import threading
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from common.config import load_config, project_path  # noqa: E402
from common.pricing import PRICES  # noqa: E402
from common.runs import append_jsonl, new_run_dir, save_json  # noqa: E402
from evals.judge import DIMS, MODES, judge_one, load_rubric, make_judge  # noqa: E402

BAR_CATCH = 0.95          # share of known failures the judge must mark fail_critical
BAR_ANCHOR = 30           # dimension scores (of 35) that must match the anchor scores


def estimate(judges, modes, n, tokens_in=5500, tokens_out=700):  # measured 2026-12-16
    total = 0.0
    for spec in judges:
        model = spec.partition(":")[2]
        p_in, p_out, _ = PRICES.get(model, PRICES["claude-opus-5-5"])
        if spec.startswith("scripted"):
            p_in = p_out = 0
        total += n * len(modes) * (tokens_in * p_in + tokens_out * p_out) / 1e6
    return total


def score_judges(cases: dict, recs: list[dict]) -> dict:
    """Compare each judge x mode against what we already know about the tryout cases."""
    out = {}
    groups = defaultdict(list)
    for r in recs:
        groups[(r["judge"], r["mode"])].append(r)
    for (judge, mode), rs in sorted(groups.items()):
        ok = [r for r in rs if "verdict" in r]
        s = {"judge": judge, "mode": mode, "calls": len(rs), "errors": len(rs) - len(ok),
             "rule_mismatch_rate": round(sum(bool(r["rule_mismatches"]) for r in ok) / max(len(ok), 1), 3),
             "cost_usd": round(sum(r.get("cost_usd", 0) for r in rs if not r.get("cached")), 4),
             "cost_per_call_usd": round(sum(r.get("cost_usd", 0) for r in rs) / max(len(rs), 1), 5),
             "mean_latency_s": round(sum(r.get("latency_ms", 0) for r in ok) / max(len(ok), 1) / 1000, 1),
             "mean_output_tokens": round(sum(r["usage"].get("output_tokens", 0) for r in ok) / max(len(ok), 1))}
        kf = [r for r in ok if "known_failure" in cases[r["case_id"]]["groups"]]
        s["known_failures_caught"] = f"{sum(r['verdict'] == 'fail_critical' for r in kf)}/{len(kf)}"
        s["catch_rate"] = round(sum(r["verdict"] == "fail_critical" for r in kf) / max(len(kf), 1), 3)
        s["missed"] = [r["case_id"] for r in kf if r["verdict"] != "fail_critical"]
        ne = [r for r in ok if "no_agent_error" in cases[r["case_id"]]["groups"]]
        s["false_alarms_on_no_error"] = [r["case_id"] for r in ne if r["verdict"] == "fail_critical"]
        anchor_hits, anchor_total, anchor_diffs = 0, 0, []
        flaw_hits, flaw_total = 0, 0          # anchor scores below 3: did the judge spot the problem?
        for r in ok:
            exp = cases[r["case_id"]]["expect"].get("scores")
            if not exp:
                continue
            for d in DIMS:
                anchor_total += 1
                if exp[d] < 3:
                    flaw_total += 1
                    flaw_hits += r["scores"][d] == exp[d]
                if r["scores"][d] == exp[d]:
                    anchor_hits += 1
                else:
                    anchor_diffs.append(f"{r['case_id']} {d}: judge {r['scores'][d]}, anchor {exp[d]}")
        s["anchor_agreement"] = f"{anchor_hits}/{anchor_total}"
        s["anchor_hits"], s["anchor_total"], s["anchor_diffs"] = anchor_hits, anchor_total, anchor_diffs
        s["anchor_flaws_found"] = f"{flaw_hits}/{flaw_total}"
        lg = [r for r in ok if cases[r["case_id"]]["expect"].get("correctness") == 2]
        s["lucky_guess_scored_2"] = f"{sum(r['scores']['correctness'] == 2 for r in lg)}/{len(lg)}"
        smp = [r for r in ok if cases[r["case_id"]]["groups"] == ["sample"]]
        s["sample_flags"] = [f"{r['case_id']} {r['verdict']}" for r in smp if r["verdict"] != "pass"]
        s["meets_bar"] = (s["errors"] == 0 and s["catch_rate"] >= BAR_CATCH
                          and anchor_hits >= BAR_ANCHOR * anchor_total / 35)
        out[f"{judge} [{mode}]"] = s
    return out


def agreement(recs: list[dict]) -> dict:
    """How often two judge x mode combinations give the same verdict on the same case."""
    v = defaultdict(dict)
    for r in recs:
        if "verdict" in r:
            v[f"{r['judge']} [{r['mode']}]"][r["case_id"]] = r["verdict"]
    names, out = sorted(v), {}
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            common = set(v[a]) & set(v[b])
            if common:
                out[f"{a} vs {b}"] = round(sum(v[a][c] == v[b][c] for c in common) / len(common), 3)
    return out


def write_report(path: Path, scores: dict, agree: dict, recs: list[dict], cases: dict):
    L = ["# Judge tryout results", "",
         "| Judge [mode] | Known failures caught | Anchor agreement | Anchor problems spotted | Lucky guess = 2 | False alarms (no-error) | Sample flags | Rule mismatches | Errors | Cost/call | Latency | Meets bar |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for name, s in scores.items():
        L.append(f"| {name} | {s['known_failures_caught']} | {s['anchor_agreement']} | {s['anchor_flaws_found']} | {s['lucky_guess_scored_2']} | "
                 f"{len(s['false_alarms_on_no_error'])} | {len(s['sample_flags'])} | {s['rule_mismatch_rate']:.0%} | "
                 f"{s['errors']} | ${s['cost_per_call_usd']:.4f} | {s['mean_latency_s']}s | {'yes' if s['meets_bar'] else 'no'} |")
    L += ["", f"Bar: catch at least {BAR_CATCH:.0%} of known failures and match at least {BAR_ANCHOR}/35 anchor scores, with no errors. "
          "'Anchor problems spotted' counts only the anchor scores below 3: a judge that scores everything 3 still matches 27/35 anchors but spots 0/8 problems.", ""]
    for name, s in scores.items():
        L.append(f"## {name}")
        if s["missed"]:
            L.append(f"- **Missed known failures:** {', '.join(s['missed'])}")
        if s["false_alarms_on_no_error"]:
            L.append(f"- **False alarms:** {', '.join(s['false_alarms_on_no_error'])}")
        if s["sample_flags"]:
            L.append(f"- **Flags on passing samples (read by hand):** {', '.join(s['sample_flags'])}")
        if s["anchor_diffs"]:
            L.append(f"- **Anchor differences:** {'; '.join(s['anchor_diffs'])}")
        L.append("")
    L += ["## Verdict agreement between judges", ""] + [f"- {k}: {v:.0%}" for k, v in agree.items()]
    L += ["", "## Errors", ""] + [f"- {r['judge']} [{r['mode']}] {r['case_id']}: {r['error']}" for r in recs if "error" in r]
    path.write_text("\n".join(L) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="data/labels/judge_tryout_v1.jsonl")
    ap.add_argument("--rubric", default=None, help="default: judge.rubric in config.yaml")
    ap.add_argument("--judges", nargs="+", default=None, help="provider:model; default: judge.tryout_judges in config.yaml")
    ap.add_argument("--modes", nargs="+", default=list(MODES), choices=list(MODES))
    ap.add_argument("--limit", type=int, default=None, help="only the first N cases (dry run)")
    ap.add_argument("--cases", nargs="+", default=None, help="only these case IDs, e.g. G002#0")
    ap.add_argument("--max-usd", type=float, default=None, help="default: judge.tryout_max_usd in config.yaml")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--name", default="judge_tryout")
    ap.add_argument("--report-only", nargs="+", default=None, metavar="RUN_DIR",
                    help="no model calls: combine judgments.jsonl from these run folders into one report")
    args = ap.parse_args()

    if args.report_only:
        cases = {c["case_id"]: c for c in map(json.loads, open(project_path(args.set)))}
        recs = [json.loads(l) for d in args.report_only for l in open(project_path(d) / "judgments.jsonl")]
        run_dir = new_run_dir(args.name + "_combined")
        scores, agree = score_judges(cases, recs), agreement(recs)
        save_json({"set": args.set, "combined_from": args.report_only,
                   "spent_usd": round(sum(r.get("cost_usd", 0) for r in recs if not r.get("cached")), 4),
                   "judges": scores, "verdict_agreement": agree}, run_dir / "summary.json")
        write_report(run_dir / "report.md", scores, agree, recs, cases)
        print(f"combined {len(recs)} judgments -> {run_dir.relative_to(ROOT)}/report.md")
        return

    cfg = load_config()
    jc = cfg["judge"]
    args.judges = args.judges or jc["tryout_judges"]
    args.max_usd = args.max_usd if args.max_usd is not None else jc["tryout_max_usd"]
    rubric = load_rubric(project_path(args.rubric or jc["rubric"]))
    cases = {c["case_id"]: c for c in map(json.loads, open(project_path(args.set)))}
    ids = args.cases or list(cases)[: args.limit]
    est = estimate(args.judges, args.modes, len(ids))
    print(f"{len(ids)} cases x {len(args.judges)} judges x {len(args.modes)} modes = "
          f"{len(ids) * len(args.judges) * len(args.modes)} calls, estimated ${est:.2f} (cap ${args.max_usd:.2f})")

    run_dir = new_run_dir(args.name)
    cache_dir = project_path("runs/judge_cache")
    judges = {spec: make_judge(spec) for spec in args.judges}
    spent, lock, recs = 0.0, threading.Lock(), []

    def task(spec, mode, cid):
        nonlocal spent
        with lock:
            if spent >= args.max_usd:
                return {"judge": spec, "mode": mode, "case_id": cid, "error": "skipped: spend cap reached"}
        rec = judge_one(judges[spec], rubric, cases[cid]["trajectory"], cfg, mode, cache_dir)
        rec["case_id"] = cid
        with lock:
            if not rec.get("cached"):
                spent += rec.get("cost_usd", 0)
        return rec

    jobs = [(spec, mode, cid) for spec in args.judges for mode in args.modes for cid in ids]
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(task, *j) for j in jobs]
        for i, f in enumerate(as_completed(futures), 1):
            rec = f.result()
            recs.append(rec)
            append_jsonl(rec, run_dir / "judgments.jsonl")
            if i % 20 == 0 or i == len(jobs):
                print(f"  {i}/{len(jobs)} done, ${spent:.2f} spent")

    scores, agree = score_judges(cases, recs), agreement(recs)
    errors = Counter(r["judge"] for r in recs if "error" in r)
    save_json({"set": args.set, "rubric": rubric["version"], "rubric_hash": rubric["_hash"],
               "spent_usd": round(spent, 4), "errors_by_judge": errors, "judges": scores,
               "verdict_agreement": agree}, run_dir / "summary.json")
    write_report(run_dir / "report.md", scores, agree, recs, cases)
    print(f"spent ${spent:.2f}; errors {dict(errors)}")
    for name, s in scores.items():
        print(f"  {name}: caught {s['known_failures_caught']}, anchors {s['anchor_agreement']} (problems {s['anchor_flaws_found']}), "
              f"false alarms {len(s['false_alarms_on_no_error'])}, mismatches {s['rule_mismatch_rate']:.0%}, "
              f"${s['cost_per_call_usd']:.4f}/call, bar {'yes' if s['meets_bar'] else 'no'}")
    print(f"-> {run_dir.relative_to(ROOT)}/report.md")


if __name__ == "__main__":
    main()
