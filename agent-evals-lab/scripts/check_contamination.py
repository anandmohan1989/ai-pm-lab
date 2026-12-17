"""Stage 1: contamination check for golden_v1. Free and local.

    uv run python scripts/check_contamination.py

1. Golden customer messages vs everything the agent sees (system prompts, tool descriptions,
   help-centre articles, few-shot examples if any): 8-word overlaps, and embedding similarity
   >= 0.90 to any sentence.
2. Golden vs dev pool (the only data prompt tuning may use): near-copies of a golden item in the
   dev pool would leak the exam into tuning.
Writes reports/contamination_golden_v1.json.
"""

import json
from pathlib import Path

import numpy as np

from evals.cleaning.dedup import customer_text, embed
from evals.contamination import agent_visible_texts, exact_overlaps, sentences

ROOT = Path.cwd()
golden = [json.loads(line) for line in open("data/labels/golden_v1.jsonl")]
messages = {f"{g['item_id']}#{i}": m for g in golden for i, m in enumerate(g["customer_messages"])}
sources = agent_visible_texts(ROOT)

# 1a. exact
exact = exact_overlaps(messages, sources)

# 1b. near (meaning)
src_sents = [(name, s) for name, t in sources.items() for s in sentences(t)]
mids = list(messages)
mv = embed([messages[m] for m in mids])
sv = embed([s for _, s in src_sents])
sims = mv @ sv.T
best = sims.max(axis=1)
near = [{"message": mids[i], "text": messages[mids[i]][:120], "source": src_sents[j][0],
         "source_sentence": src_sents[j][1][:120], "similarity": round(float(sims[i, j]), 3)}
        for i in np.where(best >= 0.90)[0] for j in [int(sims[i].argmax())]]
closest = sorted(({"message": mids[i], "text": messages[mids[i]][:100], "source": src_sents[int(sims[i].argmax())][0],
                   "similarity": round(float(best[i]), 3)} for i in range(len(mids))),
                 key=lambda r: -r["similarity"])[:5]

# 2. golden vs dev pool
pool = Path("data/raw") / golden[0]["source_run"]
logs = {json.loads(line)["conversation_id"]: json.loads(line) for line in (pool / "logs_clean.jsonl").open()}
dev_ids = [json.loads(line)["conversation_id"] for line in open("data/labels/dev_pool.jsonl")]
gv = embed([" ".join(g["customer_messages"]) for g in golden])
dv = embed([customer_text(logs[c]) for c in dev_ids])
gd = gv @ dv.T
cross = [{"golden": golden[i]["item_id"], "dev": dev_ids[int(gd[i].argmax())], "intent": golden[i]["intent"],
          "similarity": round(float(gd[i].max()), 3),
          "same_customer": golden[i]["customer_id"] == logs[dev_ids[int(gd[i].argmax())]]["customer_id"]}
         for i in range(len(golden)) if gd[i].max() >= 0.95]

report = {
    "golden_items": len(golden), "customer_messages": len(messages), "agent_visible_sources": len(sources),
    "exact_8word_overlaps": exact, "near_matches_ge_0.90": near, "closest_5": closest,
    "golden_vs_dev_ge_0.95": {"count": len(cross),
                              "same_customer": sum(c["same_customer"] for c in cross), "examples": cross[:10]},
    "verdict": "clean" if not exact and not near else "CONTAMINATED: see matches",
}
Path("reports/contamination_golden_v1.json").write_text(json.dumps(report, indent=1, ensure_ascii=False))
print(f"Golden messages: {len(messages)} | sources the agent sees: {len(sources)}")
print(f"Exact 8-word overlaps: {len(exact)}")
for h in exact[:5]:
    print(f"   {h['message']} ~ {h['source']}: '{h['shared']}'")
print(f"Near matches (similarity >= 0.90): {len(near)}")
print("Closest 5 (highest similarity to any agent-visible sentence):")
for c in closest:
    print(f"   {c['similarity']:.2f} {c['source']:<22} {c['text']!r}")
print(f"Golden items with a >=0.95 look-alike in the dev pool: {len(cross)} "
      f"(same customer: {sum(c['same_customer'] for c in cross)})")
print("Verdict:", report["verdict"])
