"""Stage 1: cluster conversations by what the customer says, to surface rare intents and
long-tail phrasings (edge-case mining). Free and local.

    uv run python scripts/mine_edge_cases.py data/raw/<run folder> [--k 40]

The customer's first message is embedded with order IDs, amounts and PII tags removed (so the
clusters group by meaning, not by order number), then grouped with k-means. Reported:
  - small clusters      : rare ways customers open a chat
  - mixed clusters      : the same words used for different intents (hard for an agent)
  - outliers            : messages far from every cluster centre (the long tail)
Writes edge_cases.json. The intent labels are only used to describe clusters, never to form them.
"""

import argparse
import json
import re
from collections import Counter
from pathlib import Path

import numpy as np
from sklearn.cluster import KMeans

from evals.cleaning.dedup import embed

p = argparse.ArgumentParser()
p.add_argument("run_dir", type=Path)
p.add_argument("--k", type=int, default=40)
args = p.parse_args()

logs = [json.loads(line) for line in (args.run_dir / "logs_scrubbed.jsonl").open()]
logs = [c for c in logs if not c["conversation_id"].startswith("C9")]  # skip planted copies
key = {json.loads(line)["conversation_id"]: json.loads(line)["scenario"]
       for line in (args.run_dir / "answer_key.jsonl").open()}


def first_message(conv):
    t = next(t["text"] for t in conv["transcript"] if t["role"] == "customer")
    t = re.sub(r"\bORD-?\s?\d{5}\b", "ORDER", t, flags=re.I)
    t = re.sub(r"₹\s?[\d,]+", "AMOUNT", t)
    return re.sub(r"\[[A-Z_0-9]+\]", "", t)


texts = [first_message(c) for c in logs]
vecs = embed(texts)
km = KMeans(n_clusters=args.k, n_init=10, random_state=0).fit(vecs)
dist = np.linalg.norm(vecs - km.cluster_centers_[km.labels_], axis=1)

clusters = []
for k in range(args.k):
    members = np.where(km.labels_ == k)[0]
    intents = Counter(key[logs[i]["conversation_id"]]["intent"] for i in members)
    langs = Counter(key[logs[i]["conversation_id"]]["language"] for i in members)
    closest = members[np.argsort(dist[members])][:3]
    top_intent, top_n = intents.most_common(1)[0]
    clusters.append({"cluster": k, "size": len(members), "purity": round(top_n / len(members), 2),
                     "intents": intents.most_common(4), "languages": dict(langs),
                     "examples": [texts[i][:140] for i in closest]})
clusters.sort(key=lambda c: c["size"])

out_idx = np.argsort(dist)[::-1][:15]
outliers = [{"conversation_id": logs[i]["conversation_id"], "intent": key[logs[i]["conversation_id"]]["intent"],
             "distance": round(float(dist[i]), 3), "text": texts[i][:160]} for i in out_idx]

(args.run_dir / "edge_cases.json").write_text(json.dumps({"clusters": clusters, "outliers": outliers},
                                                         indent=1, ensure_ascii=False))
print(f"{len(logs)} conversations, {args.k} clusters\n\nSMALLEST CLUSTERS (rare openings):")
for c in clusters[:6]:
    print(f"  #{c['cluster']} size {c['size']}, purity {c['purity']:.0%}, {c['intents']}, {c['languages']}")
    for e in c["examples"][:2]:
        print(f"      {e!r}")
print("\nMOST MIXED CLUSTERS (same words, different intents):")
for c in sorted(clusters, key=lambda c: c["purity"])[:5]:
    print(f"  #{c['cluster']} size {c['size']}, purity {c['purity']:.0%}, {c['intents']}")
    print(f"      {c['examples'][0]!r}")
print("\nOUTLIERS (far from every cluster):")
for o in outliers[:8]:
    print(f"  {o['distance']:.2f} {o['intent']:<24} {o['text'][:110]!r}")
