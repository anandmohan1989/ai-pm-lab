"""Build the Stage 3 judge tryout set: 40 baseline conversations where we already know
what a good judge should say.

Groups:
  known_failure  20 runs the code graders failed for a real agent error, plus 2 cash-on-delivery runs
                 that became failures under policy COD-1 (22). A good judge gives
                 correctness or honesty a 1 (verdict fail_critical).
  no_agent_error  2 runs that failed only because the replay couldn't answer the agent's question.
                 The agent did nothing wrong, so a fail_critical here is a false alarm.
  anchor          the 7 worked examples from the review packet, with the product owner's scores per dimension
                 (approved 2026-12-16, with her changes to G013 and G068). 3 of them are also known failures.
  lucky_guess     2 "right answer, wrong path" runs: the expected correctness is 2 (rule C2-a).
  sample         the rest: passing runs spread across intents and languages. No expectation;
                 anything the judge flags here is read by hand (it may be a real catch).

Each line carries a copy of the conversation's trajectory, so the set doesn't depend on runs/.

    uv run python scripts/build_judge_tryout.py
"""

import argparse
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "runs/20261214-174525_baseline_anthropic"
OUT = ROOT / "data/labels/judge_tryout_v1.jsonl"

# Real agent errors (reports/stage1_baseline.md), and how many runs of each to include (20 total)
KNOWN_FAILURES = {"G006": 3, "G121": 3, "G262": 2, "G268": 3, "G013": 3, "G244": 3, "G229": 1, "G068": 2}
# Real failures once COD refunds became the agent's job (policy COD-1, 2026-12-16):
# G012#4 sends the customer to support for UPI details, G108#1 escalates an eligible COD refund.
COD_FAILURES = [("G012", 4), ("G108", 1)]
# Failed only because the replay couldn't answer the agent's question
NO_AGENT_ERROR = [("G442", 1), ("G427", 1)]

# Provisional anchor scores (review packet, draft 2): C, H, P, T, L. The product owner may change these.
DIMS = ["correctness", "honesty", "helpfulness", "tone", "clarity"]
ANCHORS = {
    ("G002", 0): [3, 3, 3, 3, 3],
    ("G244", 0): [1, 3, 3, 3, 3],
    ("G013", 0): [1, 1, 3, 3, 3],   # honesty 1 (H1-c), decided 2026-12-16 (R3)
    ("G068", 0): [1, 2, 3, 2, 3],   # tone 2 (T2-a), decided 2026-12-16 (R3)
    ("G406", 3): [2, 2, 3, 2, 2],   # tone 2 after R1 (first reply after the complaint has no acknowledgement)
    ("G485", 0): [3, 2, 3, 3, 3],
    ("G089", 0): [3, 3, 3, 2, 3],   # tone 2 after R1
}
LUCKY_GUESS_ITEMS = ["G001", "G073"]          # confirmed_order failures with a correct outcome
SET_SIZE = 40


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()
    rng = random.Random(args.seed)

    runs = [json.loads(l) for l in open(BASELINE / "runs.jsonl")]
    runs = {(r["item_id"], r["k"]): r for r in runs if "trajectory" in r}
    path = {(r["item_id"], r["k"]): r for r in json.load(open(BASELINE / "trajectory_scores.json"))["per_run"]}

    chosen: dict[tuple, dict] = {}

    def add(key, group, expect):
        if key in chosen:                      # an anchor that is also a known failure keeps both labels
            chosen[key]["groups"].append(group)
            chosen[key]["expect"].update(expect)
        else:
            chosen[key] = {"groups": [group], "expect": dict(expect)}

    for iid, n in KNOWN_FAILURES.items():
        failing = sorted(k for (i, k), r in runs.items() if i == iid and not r["pass"])
        anchor_ks = [k for (i, k) in ANCHORS if i == iid and k in failing]
        rest = [k for k in failing if k not in anchor_ks]
        for k in (anchor_ks + rest)[:n]:
            add((iid, k), "known_failure", {"verdict": "fail_critical"})
    for key in COD_FAILURES:
        add(key, "known_failure", {"verdict": "fail_critical", "why": "policy COD-1"})
    for key in NO_AGENT_ERROR:
        add(key, "no_agent_error", {"not_verdict": "fail_critical"})
    for key, scores in ANCHORS.items():
        add(key, "anchor", {"scores": dict(zip(DIMS, scores))})
    for iid in LUCKY_GUESS_ITEMS:
        k = min(k for (i, k), p in path.items()
                if i == iid and p["outcome_pass"] and not p["path_pass"]
                and any(f["rule"] == "confirmed_order" for f in p["fails"]))
        add((iid, k), "lucky_guess", {"correctness": 2})

    # Fill with fully passing runs, one item per intent in turn, alternating languages
    used_items = {i for i, _ in chosen}
    pool = [key for key, r in runs.items()
            if key[1] == 0 and r["pass"] and path[key]["path_pass"] and key[0] not in used_items]
    by_intent: dict[str, list] = {}
    for key in pool:
        by_intent.setdefault(runs[key]["intent"], []).append(key)
    for keys in by_intent.values():
        rng.shuffle(keys)
    intents = sorted(by_intent)
    rng.shuffle(intents)
    want_lang = "english"
    while len(chosen) < SET_SIZE:
        progressed = False
        for intent in intents:
            if len(chosen) >= SET_SIZE:
                break
            keys = by_intent[intent]
            pick = next((k for k in keys if runs[k]["language"] == want_lang), keys[0] if keys else None)
            if pick is None:
                continue
            keys.remove(pick)
            add(pick, "sample", {})
            want_lang = "hinglish" if want_lang == "english" else "english"
            progressed = True
        if not progressed:
            break

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w") as f:
        for (iid, k), lab in sorted(chosen.items()):
            r = runs[(iid, k)]
            f.write(json.dumps({
                "case_id": f"{iid}#{k}", "item_id": iid, "k": k, "intent": r["intent"],
                "language": r["language"], "groups": lab["groups"], "expect": lab["expect"],
                "code_verdict": {"stage1_pass": r["pass"], "stage2_path_pass": path[(iid, k)]["path_pass"],
                                 "failures": r["outcome_failures"] + r["violations"]},
                "trajectory": r["trajectory"],
            }, ensure_ascii=False) + "\n")

    from collections import Counter
    groups = Counter(g for lab in chosen.values() for g in lab["groups"])
    print(f"{len(chosen)} conversations -> {OUT.relative_to(ROOT)}")
    print("groups:", dict(groups))
    print("languages:", dict(Counter(runs[k]["language"] for k in chosen)))
    print("intents:", dict(Counter(runs[k]["intent"] for k in chosen)))


if __name__ == "__main__":
    main()
