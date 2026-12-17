"""Judge-agreement check: pick the conversations a human labels, and freeze them in one file.

Groups (plan D1, approved 2026-12-17):
  warm-up   5  conversations with the product owner's Stage 3 example scores (calibration, not counted)
  hard     25  from the Stage 3 review queue and judge disagreements (active learning)
  random   20  from the 125-conversation random sample both judges scored (everyday traffic)
  repeat    5  5 of the 45 above shown a second time, at least 15 screens later (self-agreement)

Everything the labelling page needs is copied into the label set (conversation, the agent's own
policy text), so it does not depend on git-ignored run folders. The judges' scores are NOT copied:
labelling is blind (D3). They are read again only by the agreement analysis.

    uv run python scripts/build_label_set.py
"""

from __future__ import annotations

import json
import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from common.config import load_config, project_path  # noqa: E402
from evals.judge import render_policy  # noqa: E402

SEED = 8
BASELINE = "runs/20261214-174525_baseline_anthropic"
OPUS_RUN = "runs/20261216-085203_judge_batch"
CARBON_RUN = "runs/20261216-090055_judge_batch"
OUT = "data/labels/human_label_set_v1.jsonl"
LIST_MD = "reports/next_steps/judge_agreement_label_set.md"

WARMUP = ["G002#0", "G013#0", "G244#0", "G485#0", "G406#3"]   # the product owner's Stage 3 example scores
LABEL_DIMS = ["correctness", "honesty", "helpfulness"]            # D2: tone and clarity skipped
FORCE_OPUS_MISSES = ["G364", "G264", "G161"]                      # Stage 3: real errors Opus passed


def jl(path):
    return [json.loads(l) for l in open(project_path(path))]


def load():
    runs = {r["item_id"]: r for r in jl(f"{BASELINE}/runs.jsonl") if r["k"] == 0 and "trajectory" in r}
    opus = {r["case_id"].split("#")[0]: r for r in jl(f"{OPUS_RUN}/judgments.jsonl")
            if r.get("job") == "golden_opus" and "scores" in r}
    carbon = {}
    for r in jl(f"{CARBON_RUN}/judgments.jsonl"):
        if "scores" in r:
            carbon[r["case_id"].split("#")[0]] = r
    random125 = sorted(r["case_id"].split("#")[0] for r in jl(f"{CARBON_RUN}/judgments.jsonl")
                       if r.get("job") == "carbon_random25")
    queue = json.load(open(project_path(f"{OPUS_RUN}/review_queue.json")))
    tryout = {t["case_id"]: t for t in jl("data/labels/judge_tryout_v1.jsonl")}
    return runs, opus, carbon, random125, queue, tryout


def pick(pool, n, rng):
    pool = sorted(pool)
    rng.shuffle(pool)
    return pool[:n]


def hard_group(opus, carbon, queue, exclude, rng):
    """25 conversations where the judges disagree or Opus is unsure. Returns {item_id: reason}."""
    out = {}
    q = {x["item_id"]: x for x in queue}
    flips = [i for i, x in q.items() if any("changed between repeats" in w for w in x["why"])]
    for i in flips:
        out[i] = "Opus changed its verdict between repeats"
    out["G024"] = "code says the end state is wrong, the judge passes it"

    def opus_fails_on(i, rule):
        return any(rule in v for v in opus[i]["rules"].values())

    disagree = [i for i, x in q.items() if any(w.startswith("judges disagree") for w in x["why"]) and i not in out]
    opus_fail = [i for i in disagree if opus[i]["verdict"] != "pass"]
    carbon_fail = [i for i in disagree if opus[i]["verdict"] == "pass"]
    for rule, n, label in [("H1-c", 3, "Opus fails a specialist promise (H1-c), Carbon passes"),
                           ("H1-b", 3, "Opus fails a claimed action (H1-b), Carbon passes"),
                           ("H1-a", 2, "Opus fails an unsupported fact (H1-a), Carbon passes")]:
        for i in pick([i for i in opus_fail if opus_fails_on(i, rule) and i not in out], n, rng):
            out[i] = label
    for i in FORCE_OPUS_MISSES:
        out[i] = "Carbon fails, Opus passes (Stage 3: a real error Opus missed)"
    rest = [i for i in carbon_fail if i not in out]
    for i in pick(rest, 5, rng):
        out[i] = "Carbon fails, Opus passes"
    # helpfulness: the weakest dimension (kappa 0.18), barely in the queue
    helpful = [i for i in carbon if i in opus and i not in out and i not in exclude
               and carbon[i]["scores"]["helpfulness"] != opus[i]["scores"]["helpfulness"]]
    for i in pick(helpful, 4, rng):
        out[i] = "judges give different helpfulness scores"
    assert len(out) == 25, len(out)
    return out


def stratified(ids, key, n, rng):
    groups = {}
    for i in sorted(ids):
        groups.setdefault(key(i), []).append(i)
    for g in groups.values():
        rng.shuffle(g)
    order = sorted(groups)
    rng.shuffle(order)
    out = []
    while len(out) < n:
        for g in order:
            if groups[g] and len(out) < n:
                out.append(groups[g].pop())
    return out


def screen_record(traj, cfg):
    """What the page shows: the conversation and the agent's own policy. No judge scores, no key."""
    turns = []
    for t in traj["turns"]:
        tools = [{"name": s["name"], "args": s["args"], "result": s.get("result"), "error": bool(s.get("is_error"))}
                 for s in t["steps"] if s["type"] == "tool"]
        turns.append({"turn": t["turn"], "customer": t["user"], "tools": tools, "reply": t["reply"]})
    return {"customer_id": traj["customer_id"], "today": traj["world_today"],
            "policy": render_policy(traj, cfg), "turns": turns}


def main():
    cfg = load_config()
    rng = random.Random(SEED)
    runs, opus, carbon, random125, queue, tryout = load()
    warm_items = {c.split("#")[0] for c in WARMUP}

    hard = hard_group(opus, carbon, queue, warm_items, rng)
    pool = [i for i in random125 if i not in hard and i not in warm_items]
    rand = stratified(pool, lambda i: (runs[i]["intent"], runs[i]["language"]), 20, rng)

    main45 = [(i, "hard", hard[i]) for i in sorted(hard)] + [(i, "random", "random sample") for i in rand]
    rng.shuffle(main45)
    early = main45[:30]   # only these can be repeated at least 15 screens later
    repeat_ids = pick([i for i, g, _ in early if g == "hard"], 2, rng) + \
        pick([i for i, g, _ in early if g == "random"], 3, rng)

    # place each repeat at least 15 screens after its first showing
    order = list(main45)
    for rid in repeat_ids:
        first = next(k for k, (i, _, _) in enumerate(order) if i == rid)
        lo = min(first + 15, len(order))
        pos = rng.randint(lo, len(order))
        order.insert(pos, (rid, "repeat", f"repeat of {rid}"))

    screens = []
    for c in WARMUP:
        t = tryout[c]
        exp = t["expect"].get("scores", {})
        screens.append({"kind": "warmup", "item_id": t["item_id"], "case_id": c, "group": "warmup",
                        "why_picked": "your Stage 3 example scores",
                        "expected": {d: exp[d] for d in LABEL_DIMS if d in exp},
                        **screen_record(t["trajectory"], cfg)})
    for i, group, why in order:
        screens.append({"kind": "label", "item_id": i, "case_id": f"{i}#0", "group": group,
                        "why_picked": why, **screen_record(runs[i]["trajectory"], cfg)})
    for n, s in enumerate(screens, 1):
        s["screen"] = n

    with open(project_path(OUT), "w") as f:
        for s in screens:
            f.write(json.dumps(s, ensure_ascii=False) + "\n")

    # the list for the product owner: no judge verdicts and no repeat positions (blind, D3)
    intents = Counter(runs[i]["intent"] for i, g, _ in main45)
    langs = Counter(runs[i]["language"] for i, g, _ in main45)
    reasons = Counter(why for _, g, why in main45 if g == "hard")
    md = ["# Judge-agreement label set v1: what gets labelled",
          "",
          f"55 screens: 5 warm-up, then 50 counted (25 hard, 20 random, 5 repeats). Built by "
          f"`scripts/build_label_set.py` (seed {SEED}), frozen in `{OUT}`.",
          "",
          "**Kept from you until after labelling, on purpose (blind, D3):** the judges' scores, "
          "which hard conversation is which disagreement, and which 5 screens are repeats.",
          "",
          "## Why the 25 hard ones were picked",
          "",
          "| Reason | Count |", "|---|---|"]
    md += [f"| {r} | {n} |" for r, n in reasons.most_common()]
    md += ["", "## What the 45 different conversations are about", "",
           "| Intent | Count |", "|---|---|"]
    md += [f"| {k} | {v} |" for k, v in sorted(intents.items(), key=lambda kv: -kv[1])]
    md += ["", f"Language: {', '.join(f'{k} {v}' for k, v in langs.most_common())}.", ""]
    Path(project_path(LIST_MD)).write_text("\n".join(md))
    print(f"wrote {len(screens)} screens to {OUT}; list in {LIST_MD}")
    print("groups:", Counter(s["group"] for s in screens))


if __name__ == "__main__":
    main()
