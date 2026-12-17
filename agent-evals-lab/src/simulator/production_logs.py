"""Turn simulated conversations into messy "production logs", the way they would really arrive.

Two things happen here:
1. Duplicates are planted on purpose (3% exact copies, 5% near copies with small wording
   changes), so the cleaning step can be measured on how many it finds.
2. The answer key is split off. logs.jsonl holds only what a real company would have
   (conversation, tool calls, DB changes). The answer key (scenario, expected outcome, planted
   PII, planted duplicates) goes to separate files, which the cleaning code never reads. Only
   the scoring code compares the two.
"""

import copy
import json
import random
import re

# Small, realistic rewrites for near-duplicates: same meaning, different characters.
SWAPS = [("where is", "where's"), ("I want", "i want"), ("please", "pls"), ("Please", "Pls"),
         ("order", "ordr"), ("hai", "h"), ("nahi", "nhi"), ("kya", "kia"),
         ("Hi,", "Hello,"), ("Hi ", "Hey "), ("thanks", "thx"), ("?", "??"), (".", "")]


def _near_copy(text: str, rng: random.Random) -> str:
    out = text
    for a, b in rng.sample(SWAPS, 4):
        out = out.replace(a, b, 1)
    if rng.random() < 0.5:
        out = out.lower()
    if out == text:  # make sure something changed
        out = text.rstrip(".!?") + " pls"
    return re.sub(r"\s+", " ", out).strip()


def build_logs(results: list[dict], exact_pct: float, near_pct: float, seed: int = 11):
    """results: simulate.py output rows. Returns (logs, answer_key, injected)."""
    rng = random.Random(seed)
    ok = [r for r in results if "trajectory" in r]
    logs, key = [], {}
    for r in ok:
        cid = r["scenario"]["scenario_id"].replace("S", "C")
        logs.append({"conversation_id": cid, "customer_id": r["scenario"]["customer_id"],
                     "transcript": r["transcript"], "trajectory": r["trajectory"]})
        key[cid] = {"scenario": r["scenario"], "ended_by": r["ended_by"]}

    injected = []
    n_exact, n_near = round(len(ok) * exact_pct / 100), round(len(ok) * near_pct / 100)
    sources = rng.sample(logs, n_exact + n_near)
    for i, src in enumerate(sources):
        kind = "exact" if i < n_exact else "near"
        dup = copy.deepcopy(src)
        dup["conversation_id"] = f"C9{i:04d}"  # new ID, like a retried or re-logged chat
        if kind == "near":
            for turn in dup["transcript"]:
                if turn["role"] == "customer":
                    turn["text"] = _near_copy(turn["text"], rng)
        logs.append(dup)
        key[dup["conversation_id"]] = key[src["conversation_id"]]
        injected.append({"conversation_id": dup["conversation_id"], "kind": kind,
                         "copy_of": src["conversation_id"]})
    rng.shuffle(logs)  # duplicates are not conveniently at the end
    return logs, key, injected


def write_logs(run_dir, logs, key, injected):
    with open(run_dir / "logs.jsonl", "w") as f:
        for row in logs:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    with open(run_dir / "answer_key.jsonl", "w") as f:
        for cid, k in sorted(key.items()):
            f.write(json.dumps({"conversation_id": cid, **k}, ensure_ascii=False) + "\n")
    (run_dir / "injected_duplicates.json").write_text(json.dumps(injected, indent=1))
