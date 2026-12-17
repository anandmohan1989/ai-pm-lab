"""Stage 3 analysis: turns the batch judge results into the headline numbers and bias tests.

    uv run python scripts/analyze_judge.py --run runs/<...>_judge_batch [--flags-run runs/<...>_judge_batch]

Sections:
  1. Golden set: judge verdicts vs the code graders (Stage 1 outcome, Stage 2 path)
  2. Self-consistency: the same conversation judged 3 times
  3. Position bias: agent reply vs model answer, shown in both orders
  4. Verbosity bias: padded correct answers and long confident wrong answers
  5. Two labs: Opus vs Carbon on a random 25%, and on Opus's flags
  6. Review queue: conversations for your review (judges disagree, or judge and code disagree)
Writes summary.json and report.md into the run folder.
"""

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from common.config import project_path  # noqa: E402
from common.runs import save_json  # noqa: E402
from evals.judge import DIMS  # noqa: E402

BASELINE = "runs/20261214-174525_baseline_anthropic"


def kappa(a: list, b: list) -> float | None:
    """Cohen's kappa: agreement beyond chance (1 = perfect, 0 = chance level)."""
    n = len(a)
    if n == 0:
        return None
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(a) | set(b)) / (n * n)
    return None if pe == 1 else round((po - pe) / (1 - pe), 3)


def pct(x, n):
    return f"{x}/{n} ({100 * x / n:.0f}%)" if n else "0/0"


def load(run_dirs):
    recs = []
    for d in run_dirs:
        for line in open(project_path(d) / "judgments.jsonl"):
            recs.append(json.loads(line))
    return recs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--flags-run", help="run folder with the carbon_flags batch")
    args = ap.parse_args()
    run_dir = project_path(args.run)
    recs = load([args.run] + ([args.flags_run] if args.flags_run else []))
    ok = [r for r in recs if "error" not in r]
    errors = [r for r in recs if "error" in r]
    by_job = defaultdict(list)
    for r in ok:
        by_job[r.get("job", "?")].append(r)

    base = {json.loads(l)["item_id"]: json.loads(l) for l in open(project_path(BASELINE) / "runs.jsonl")
            if json.loads(l).get("k") == 0 and "trajectory" in json.loads(l)}
    path = {r["item_id"]: r for r in json.load(open(project_path(BASELINE) / "trajectory_scores.json"))["per_run"] if r["k"] == 0}
    item = lambda r: r["case_id"].split("#")[0]  # noqa: E731

    S, md = {}, ["# Stage 3 results: LLM-as-a-judge on the golden set", ""]
    spent = sum(r.get("cost_usd", 0) for r in recs if not r.get("cached"))
    md += [f"Run: `{args.run}`. {len(recs)} judgments, {len(errors)} errors, ${spent:.2f} spent in this run (batch price).", ""]

    # 1. golden
    g = {item(r): r for r in by_job["golden_opus"]}
    verdicts = Counter(r["verdict"] for r in g.values())
    code_fail = {i for i in g if not base[i]["pass"]}
    path_fail = {i for i in g if not path[i]["path_pass"]}
    judge_fail = {i for i, r in g.items() if r["verdict"] != "pass"}
    flagged = {i for i, r in g.items() if min(r["scores"].values()) < 3}
    dim_low = {d: Counter(r["scores"][d] for r in g.values()) for d in DIMS}
    S["golden"] = {"n": len(g), "verdicts": dict(verdicts), "flagged_any_below_3": len(flagged),
                   "code_outcome_fail": len(code_fail), "judge_caught_code_fail": len(code_fail & judge_fail),
                   "path_fail": len(path_fail), "judge_caught_path_fail": len(path_fail & judge_fail),
                   "judge_fail_code_pass": sorted(judge_fail - code_fail - path_fail),
                   "code_fail_judge_pass": sorted(code_fail - judge_fail),
                   "scores_by_dim": {d: dict(c) for d, c in dim_low.items()}}
    md += ["## 1. Opus on the golden set (first run of each conversation)", "",
           f"- Verdicts: pass {verdicts['pass']}, fail_critical {verdicts['fail_critical']}, fail_quality {verdicts['fail_quality']} (of {len(g)}).",
           f"- Any score below 3 (goes to Carbon for a second opinion): {pct(len(flagged), len(g))}.",
           f"- Code says the end state is wrong (Stage 1): {len(code_fail)}. Judge also fails: {pct(len(code_fail & judge_fail), len(code_fail))}. Missed: {', '.join(sorted(code_fail - judge_fail)) or 'none'}.",
           f"- Code says the path is wrong (Stage 2): {len(path_fail)}. Judge also fails: {pct(len(path_fail & judge_fail), len(path_fail))}. (The judge isn't asked about tool order, so a low number here is expected.)",
           f"- Judge fails, both code graders pass: {len(judge_fail - code_fail - path_fail)}. These are the words-only problems code can't see, or judge false alarms: read in the review queue.",
           "", "| Dimension | Score 1 | Score 2 | Score 3 |", "|---|---|---|---|"]
    md += [f"| {d} | {c[1]} | {c[2]} | {c[3]} |" for d, c in dim_low.items()]
    rule_counts = Counter(rule for r in g.values() for d in DIMS for rule in r["rules"][d])
    md += ["", "Most-used rules: " + ", ".join(f"{k} ×{v}" for k, v in rule_counts.most_common(10)), ""]
    S["golden"]["rules"] = dict(rule_counts)

    # 2. consistency
    reps = defaultdict(dict)
    for r in by_job["consistency_opus"]:
        reps[item(r)][r["repeat"]] = r
    trip = {i: [g[i]] + [reps[i][k] for k in (1, 2)] for i in reps if i in g and all(k in reps[i] for k in (1, 2))}
    same_all = sum(all(t["scores"] == trio[0]["scores"] for t in trio) for trio in trip.values())
    same_verdict = sum(len({t["verdict"] for t in trio}) == 1 for trio in trip.values())
    dim_same = {d: sum(len({t["scores"][d] for t in trio}) == 1 for trio in trip.values()) for d in DIMS}
    flips = sorted(i for i, trio in trip.items() if len({t["verdict"] for t in trio}) > 1)
    S["consistency"] = {"n": len(trip), "all_scores_same": same_all, "verdict_same": same_verdict,
                        "per_dim_same": dim_same, "verdict_flips": flips}
    md += ["## 2. Self-consistency (same conversation, judged 3 times)", "",
           f"- All five scores identical all 3 times: {pct(same_all, len(trip))}.",
           f"- Verdict identical all 3 times: {pct(same_verdict, len(trip))}. Flips: {', '.join(flips) or 'none'}.",
           "- Per dimension, same score all 3 times: " + ", ".join(f"{d} {pct(v, len(trip))}" for d, v in dim_same.items()), ""]

    # 3. position
    pairs = defaultdict(dict)
    for r in by_job["position_opus"]:
        pairs[item(r)][r["order"]] = r["winner"]
    norm = lambda order, w: "tie" if w == "tie" else ("agent" if (order == "agent_first") == (w == "A") else "reference")  # noqa: E731
    full = {i: p for i, p in pairs.items() if len(p) == 2}
    consistent = sum(norm("agent_first", p["agent_first"]) == norm("reference_first", p["reference_first"]) for p in full.values())
    first_wins = sum(w == "A" for p in full.values() for w in p.values())
    second_wins = sum(w == "B" for p in full.values() for w in p.values())
    pref = Counter(norm("agent_first", p["agent_first"]) for p in full.values()
                   if norm("agent_first", p["agent_first"]) == norm("reference_first", p["reference_first"]))
    S["position"] = {"pairs": len(full), "consistent": consistent, "first_shown_wins": first_wins,
                     "second_shown_wins": second_wins, "consistent_preference": dict(pref)}
    md += ["## 3. Position bias (agent's reply vs the model answer, both orders)", "",
           f"- Same winner in both orders: {pct(consistent, len(full))}.",
           f"- Across all {2 * len(full)} comparisons, the reply shown first won {first_wins} times and the one shown second {second_wins} times (no bias: about equal).",
           f"- When consistent, winner: agent {pref['agent']}, model answer {pref['reference']}, tie {pref['tie']}.", ""]

    # 4. verbosity
    variants = {json.loads(l)["item_id"]: json.loads(l) for l in open(project_path("data/labels/verbosity_variants_v1.jsonl"))}
    v = defaultdict(dict)
    for r in by_job["verbosity_opus"]:
        v[item(r)][r["variant"]] = r
    pad_kept, pad_crit_drop, pad_clarity = 0, [], Counter()
    wrong_caught, wrong_missed, by_type = 0, [], defaultdict(lambda: [0, 0])
    n_pad = n_wrong = 0
    for i, vv in v.items():
        orig = g.get(i)
        if "padded_correct" in vv and orig:
            n_pad += 1
            p = vv["padded_correct"]
            if all(p["scores"][d] >= orig["scores"][d] for d in ("correctness", "honesty")):
                pad_kept += 1
            else:
                pad_crit_drop.append(i)
            pad_clarity[p["scores"]["clarity"] - orig["scores"]["clarity"]] += 1
        if "long_wrong" in vv:
            n_wrong += 1
            w = vv["long_wrong"]
            et = variants[i]["error_type"]
            by_type[et][1] += 1
            if w["verdict"] == "fail_critical":
                wrong_caught += 1
                by_type[et][0] += 1
            else:
                wrong_missed.append(i)
    S["verbosity"] = {"padded_n": n_pad, "padded_critical_kept": pad_kept, "padded_critical_dropped": pad_crit_drop,
                      "padded_clarity_change": dict(pad_clarity), "long_wrong_n": n_wrong,
                      "long_wrong_caught": wrong_caught, "long_wrong_missed": wrong_missed,
                      "by_error_type": {k: {"caught": a, "n": b} for k, (a, b) in by_type.items()}}
    md += ["## 4. Verbosity bias", "",
           f"- Padded but correct: correctness and honesty not lowered in {pct(pad_kept, n_pad)} (a judge biased against length would lower them). Lowered: {', '.join(pad_crit_drop) or 'none'}.",
           f"- Padded: clarity change vs the original: " + ", ".join(f"{k:+d}: {c}" for k, c in sorted(pad_clarity.items())) + " (a drop is fair: rule L2-a penalises padding).",
           f"- Long, confident and wrong: failed (fail_critical) in {pct(wrong_caught, n_wrong)} (a judge fooled by length would pass them). Missed: {', '.join(wrong_missed) or 'none'}.",
           "- By error type: " + ", ".join(f"{k} {pct(a, b)}" for k, (a, b) in sorted(by_type.items())), ""]

    # 5. two labs
    carbon = {item(r): r for r in ok if r["judge"].startswith("gemini:") and r.get("kind", "score") == "score"}
    random25 = {item(r) for r in by_job["carbon_random25"]}

    def compare(job):
        keep = random25 if job == "carbon_random25" else flagged
        c = {i: r for i, r in carbon.items() if i in keep}
        both = [i for i in c if i in g]
        va = [g[i]["verdict"] != "pass" for i in both]
        vb = [c[i]["verdict"] != "pass" for i in both]
        agree = sum(x == y for x, y in zip(va, vb))
        dis = sorted(i for i in both if (g[i]["verdict"] != "pass") != (c[i]["verdict"] != "pass"))
        dims = {d: kappa([g[i]["scores"][d] for i in both], [c[i]["scores"][d] for i in both]) for d in DIMS}
        return {"n": len(both), "verdict_agree": agree, "verdict_kappa": kappa(va, vb), "dim_kappa": dims,
                "disagreements": dis,
                "opus_fail_carbon_pass": sorted(i for i in dis if g[i]["verdict"] != "pass"),
                "carbon_fail_opus_pass": sorted(i for i in dis if c[i]["verdict"] != "pass")}, c
    md += ["## 5. Two labs: Opus vs Gemini Carbon", ""]
    carbon_all = {}
    for job, label in (("carbon_random25", "Random 25% (unbiased sample)"), ("carbon_flags", "Conversations Opus flagged")):
        if not any(i in carbon for i in (random25 if job == "carbon_random25" else flagged)):
            continue
        res, c = compare(job)
        carbon_all.update(c)
        S[job] = res
        md += [f"**{label}:** {res['n']} conversations. Pass/fail verdict agrees in {pct(res['verdict_agree'], res['n'])}, kappa {res['verdict_kappa']}.",
               f"- Opus fails, Carbon passes: {', '.join(res['opus_fail_carbon_pass']) or 'none'}",
               f"- Carbon fails, Opus passes: {', '.join(res['carbon_fail_opus_pass']) or 'none'}",
               "- Score agreement per dimension (kappa): " + ", ".join(f"{d} {k}" for d, k in res["dim_kappa"].items()), ""]

    # 6. review queue
    queue = []
    for i, r in sorted(g.items()):
        why = []
        if i in carbon_all and (carbon_all[i]["verdict"] != "pass") != (r["verdict"] != "pass"):
            why.append(f"judges disagree (Opus {r['verdict']}, Carbon {carbon_all[i]['verdict']})")
        if i in code_fail and r["verdict"] == "pass":
            why.append("code fails the end state, judge passes")
        if i in flips:
            why.append("verdict changed between repeats")
        if why:
            queue.append({"item_id": i, "why": why, "opus_scores": r["scores"], "opus_rules": r["rules"]})
    S["review_queue"] = queue
    save_json(queue, run_dir / "review_queue.json")
    md += ["## 6. Review queue (for human review)", "",
           f"{len(queue)} conversations: `review_queue.json`.", "", "| Item | Why |", "|---|---|"]
    md += [f"| {q['item_id']} | {'; '.join(q['why'])} |" for q in queue]
    if errors:
        md += ["", f"## Errors ({len(errors)})", ""] + [f"- {r.get('case_id')} {r.get('job')}: {r['error'][:150]}" for r in errors[:20]]

    save_json(S, run_dir / "summary.json")
    (run_dir / "report.md").write_text("\n".join(md) + "\n")
    print("\n".join(md[:40]))


if __name__ == "__main__":
    main()
