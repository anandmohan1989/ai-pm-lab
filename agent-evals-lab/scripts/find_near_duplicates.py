"""Stage 1: find near-duplicate conversations by meaning, and calibrate the threshold.

    uv run python scripts/find_near_duplicates.py data/raw/<run folder>

Free and local (embedding model, ~240 MB, downloaded once). The planted copies are the ground
truth: for each threshold we count how many planted pairs are found (recall) and how many
found pairs are really planted (precision). Writes near_duplicates.json.
"""

import json
import sys
from pathlib import Path

import numpy as np

from evals.cleaning.dedup import customer_text, embed, near_duplicate_pairs

MODES = {"meaning only": (False, False), "+ same customer": (True, False),
         "+ same customer & order": (True, True)}

run_dir = Path(sys.argv[1])
logs = [json.loads(line) for line in (run_dir / "logs_scrubbed.jsonl").open()]
injected = json.loads((run_dir / "injected_duplicates.json").read_text())
truth = {frozenset((i["conversation_id"], i["copy_of"])) for i in injected}
kind = {frozenset((i["conversation_id"], i["copy_of"])): i["kind"] for i in injected}

emb = run_dir / "embeddings.npy"
ids_path = run_dir / "embeddings_ids.json"
if emb.exists() and json.loads(ids_path.read_text()) == [c["conversation_id"] for c in logs]:
    vecs = np.load(emb)
else:
    print(f"Embedding {len(logs)} conversations (customer side)...")
    vecs = embed([customer_text(c) for c in logs])

rows = []
for mode, (same, orders) in MODES.items():
    for th in (0.80, 0.85, 0.90, 0.93, 0.95, 0.97):
        pairs = near_duplicate_pairs(logs, vecs, th, same_customer=same, same_orders=orders)
        found = {frozenset(p[:2]) for p in pairs}
        tp = found & truth
        rows.append({"mode": mode, "threshold": th, "pairs_found": len(found),
                     "planted_found": len(tp), "planted_total": len(truth),
                     "near_found": sum(kind[p] == "near" for p in tp),
                     "precision": round(len(tp) / max(len(found), 1), 3),
                     "recall": round(len(tp) / len(truth), 3)})

print(f"\n{'mode':<25}{'threshold':>9}{'pairs':>7}{'planted found':>15}{'near found':>12}"
      f"{'precision':>11}{'recall':>8}")
for r in rows:
    print(f"{r['mode']:<25}{r['threshold']:>9}{r['pairs_found']:>7}"
          f"{r['planted_found']:>9}/{r['planted_total']:<5}{r['near_found']:>8}/100"
          f"{r['precision']:>11.0%}{r['recall']:>8.0%}")

# Examples of "found but not planted" at a loose threshold: what does similar-but-different look like?
idx = {c["conversation_id"]: i for i, c in enumerate(logs)}
loose = near_duplicate_pairs(logs, vecs, 0.90, same_customer=False)
false = [p for p in loose if frozenset(p[:2]) not in truth][:5]
print("\nSimilar but NOT duplicates (different chats, similarity >= 0.90):")
for a, b, s in false:
    print(f"  {s:.2f}  {customer_text(logs[idx[a]])[:80]!r}\n        {customer_text(logs[idx[b]])[:80]!r}")
(run_dir / "near_duplicates.json").write_text(json.dumps({"calibration": rows}, indent=1))
np.save(run_dir / "embeddings.npy", vecs)
(run_dir / "embeddings_ids.json").write_text(json.dumps([c["conversation_id"] for c in logs]))
