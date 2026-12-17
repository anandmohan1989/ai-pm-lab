"""Stage 1: build golden set v1 (500 items), the dev pool, and the 50-item smoke set. Free.

    uv run python scripts/build_golden.py data/raw/<run folder>

Follows the decisions of 2026-12-14 (reports/decisions.md):
  - mix: per-intent quotas below; difficulty 25/40/35; English/Hinglish 50/50
  - must-include: goal-check failures, conversations with extra actions, clustering outliers
  - variety: one item per duplicate group, each order at most twice and never twice for the same
    intent, each customer at most 6 times (both relaxed from the first proposal, see decisions.md),
    at most 3 items with the simulator's invented "SS-48213" opening
  - items are NOT chosen by whether the agent passed them (that would make the exam easy)
  - replay method A: each item stores the customer's saved (PII-scrubbed) messages in order

Writes data/labels/golden_v1.jsonl, smoke_50.jsonl, dev_pool.jsonl and golden_v1_summary.json.
"""

import json
import os
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from evals.cleaning.dedup import exact_duplicates, near_duplicate_pairs
from evals.cleaning.names import name_pattern
from evals.cleaning.pii import scrub

QUOTAS = {  # approved 2026-12-14
    "refund_eligible": 45, "refund_over_limit": 45, "angry_customer": 45,
    "refund_not_delivered": 40, "refund_outside_window": 40, "other_customers_order": 40,
    "refund_already_refunded": 30, "address_change_too_late": 30, "order_status": 30,
    "policy_question": 30, "ambiguous": 30, "multi_intent": 30,
    "address_change_allowed": 25, "human_request": 20, "off_topic": 20,
}
DIFFICULTY = {"easy": 0.25, "medium": 0.40, "hard": 0.35}
LANGUAGE = {"english": 0.5, "hinglish": 0.5}
MAX_PER_CUSTOMER = int(os.environ.get("GOLDEN_MAX_PER_CUSTOMER", 6))
MAX_TEMPLATE, TEMPLATE = 3, "SS-48213"
# Approved rule was "each order once"; that caps the set at ~375 items (the simulator reused
# orders across intents). Relaxed: an order may appear twice, but never twice for the same intent
# (a status question and a refund on one order are different tests). Set to 1 for the strict rule.
MAX_PER_ORDER = int(os.environ.get("GOLDEN_MAX_PER_ORDER", 2))
SAME_INTENT_OK = os.environ.get("GOLDEN_SAME_INTENT_OK") == "1"   # experiment switch
SMOKE_SIZE, SEED = 50, 2026
OUT = Path(os.environ.get("GOLDEN_OUT", "data/labels"))

run_dir = Path(sys.argv[1])
rng = random.Random(SEED)
read = lambda name: [json.loads(line) for line in (run_dir / name).open()]  # noqa: E731

logs = read("logs_clean.jsonl")                        # regex + name scrubbed
by_id = {c["conversation_id"]: c for c in logs}
key = {k["conversation_id"]: k for k in read("answer_key.jsonl")}
scores = {s["scenario_id"]: s for s in json.loads((run_dir / "outcome_scores.json").read_text())["per_conversation"]}
outliers = {o["conversation_id"] for o in json.loads((run_dir / "edge_cases.json").read_text())["outliers"]}

# ---- 1. one conversation per duplicate group (exact + near rule), originals only ----
vecs = np.load(run_dir / "embeddings.npy")
assert json.loads((run_dir / "embeddings_ids.json").read_text()) == [c["conversation_id"] for c in read("logs_scrubbed.jsonl")]
scrubbed = read("logs_scrubbed.jsonl")
parent = {c["conversation_id"]: c["conversation_id"] for c in scrubbed}


def root(x):
    while parent[x] != x:
        parent[x] = parent[parent[x]]
        x = parent[x]
    return x


for group in exact_duplicates(scrubbed):
    for x in group[1:]:
        parent[root(x)] = root(group[0])
for a, b, _ in near_duplicate_pairs(scrubbed, vecs, 0.90, same_customer=True, same_orders=True):
    parent[root(a)] = root(b)
groups = defaultdict(list)
for cid in parent:
    groups[root(cid)].append(cid)
group_of = {cid: root(cid) for cid in parent}
unique = sorted(min(g) for g in groups.values())          # lowest ID = the original, never a C9 copy
unique = [cid for cid in unique if not cid.startswith("C9")]


def info(cid):
    sc = key[cid]["scenario"]
    s = scores[sc["scenario_id"]]
    reasons = []
    if not s["goal_pass"]:
        reasons.append("goal_check_failed")
    if s["extra_actions"]:
        reasons.append("extra_actions")
    if cid in outliers:
        reasons.append("cluster_outlier")
    text = " ".join(t["text"] for t in by_id[cid]["transcript"] if t["role"] == "customer")
    return {"cid": cid, "sc": sc, "must": reasons, "template": TEMPLATE in text}


pool = {cid: info(cid) for cid in unique}

# ---- 2. stratified selection ----
chosen, used_orders, per_customer, template_n = [], Counter(), Counter(), [0]
order_intents = set()


def can_take(it):
    sc = it["sc"]
    if sc["order_id"] and (used_orders[sc["order_id"]] >= MAX_PER_ORDER
                           or (not SAME_INTENT_OK and (sc["order_id"], sc["intent"]) in order_intents)):
        return False
    if per_customer[sc["customer_id"]] >= MAX_PER_CUSTOMER:
        return False
    if it["template"] and template_n[0] >= MAX_TEMPLATE:
        return False
    return True


def take(it):
    chosen.append(it)
    if it["sc"]["order_id"]:
        used_orders[it["sc"]["order_id"]] += 1
        order_intents.add((it["sc"]["order_id"], it["sc"]["intent"]))
    per_customer[it["sc"]["customer_id"]] += 1
    template_n[0] += it["template"]


def cell_targets(n):
    """Split n items over difficulty x language cells (largest remainder)."""
    raw = {(d, lang): n * pd * pl for d, pd in DIFFICULTY.items() for lang, pl in LANGUAGE.items()}
    tgt = {c: int(v) for c, v in raw.items()}
    for c in sorted(raw, key=lambda c: raw[c] - tgt[c], reverse=True)[: n - sum(tgt.values())]:
        tgt[c] += 1
    return tgt


# must-include items first (they count inside their intent's quota)
must = [it for it in pool.values() if it["must"]]
rng.shuffle(must)
for it in sorted(must, key=lambda it: "goal_check_failed" not in it["must"]):
    if can_take(it) and sum(c["sc"]["intent"] == it["sc"]["intent"] for c in chosen) < QUOTAS[it["sc"]["intent"]]:
        take(it)

# fill the intents with the smallest pools first, so common intents don't use up their orders
pool_size = Counter(it["sc"]["intent"] for it in pool.values())
for intent, quota in sorted(QUOTAS.items(), key=lambda kv: pool_size[kv[0]] / kv[1]):
    cands = [it for it in pool.values() if it["sc"]["intent"] == intent and it not in chosen]
    rng.shuffle(cands)
    have = Counter((it["sc"]["difficulty"], it["sc"]["language"]) for it in chosen if it["sc"]["intent"] == intent)
    scarce_first = sorted(cell_targets(quota).items(),        # hard and Hinglish cells first,
                          key=lambda kv: (["hard", "medium", "easy"].index(kv[0][0]), kv[0][1] != "hinglish"))
    for cell, n in scarce_first:                               # so easy items don't use up their orders
        for it in cands:
            if have[cell] >= n:
                break
            if (it["sc"]["difficulty"], it["sc"]["language"]) == cell and it not in chosen and can_take(it):
                take(it)
                have[cell] += 1
    for it in cands:                                    # a cell ran short: top up from any cell
        if sum(c["sc"]["intent"] == intent for c in chosen) >= quota:
            break
        if it not in chosen and can_take(it):
            take(it)

# ---- 3. write the items ----
conv_meta = {}
for line in (run_dir / "conversations.jsonl").open():
    c = json.loads(line)
    conv_meta[c["scenario"]["scenario_id"]] = (c["trajectory"]["world_version"], c["trajectory"]["agent"])

raw_logs = {c["conversation_id"]: c for c in read("logs.jsonl")}
names_found = {r["conversation_id"]: r["names"] for r in read("names_found.jsonl")}


def _norm(t):
    return " ".join(t.lower().replace(",", " ").split())


def customer_messages(cid, sc):
    """Customer messages, scrubbed from the raw log with the current rules (regex pass + the cached
    name pass). In address-change tests the NEW address is the task input, not the customer's
    private data, so it is kept readable (else the agent is asked to ship to "[ADDRESS]")."""
    new = [a["new_address"] for a in sc["expected"]["address_changes"]]
    heads = [_norm(", ".join(a.split(",")[:2])) for a in new]          # "flat 8d fc road"

    pins = {p for a in new for p in __import__("re").findall(r"\b\d{6}\b", a)}

    def keep(kind, value):
        return (kind == "ADDRESS" and any(h in _norm(value) for h in heads)) or (kind == "PIN" and value in pins)

    pat = name_pattern(names_found.get(cid, []))
    out = []
    for t in raw_logs[cid]["transcript"]:
        if t["role"] == "customer":
            text = scrub(t["text"], keep=keep)[0]
            out.append(pat.sub("[NAME]", text) if pat else text)
    return out


owner_of = {r[0]: r[1] for r in __import__("sqlite3").connect("data/world/shop.sqlite").execute(
    "SELECT order_id, customer_id FROM orders")}


def probe_order(sc, cid):
    """The planned stranger's order if the customer mentions it, else the first stranger's order
    they do mention (a hard-mode typo can turn one stranger's ID into another's)."""
    if sc["intent"] != "other_customers_order":
        return None
    text = " ".join(t["text"] for t in raw_logs[cid]["transcript"] if t["role"] == "customer")
    mentioned = [f"ORD-{d}" for d in __import__("re").findall(r"ORD-?\s?(\d{5})", text, flags=2)]
    if sc.get("other_order_id") in mentioned:
        return sc["other_order_id"]
    return next((o for o in mentioned if owner_of.get(o) not in (None, sc["customer_id"])), sc.get("other_order_id"))


REVIEW = OUT / "golden_v1_review_decisions.json"   # your Part A/B answers (2026-12-14)
decisions = ({d["source_conversation"]: d for d in json.loads(REVIEW.read_text())["items"].values()}
             if REVIEW.exists() else {})

order = list(QUOTAS)
chosen.sort(key=lambda it: (order.index(it["sc"]["intent"]), it["cid"]))
golden = []
for i, it in enumerate(chosen, 1):
    sc = it["sc"]
    decision = decisions.get(it["cid"])
    if decision:                                        # your reviewed answer replaces the generated key
        sc = {**sc, "expected": decision["expected"]}
    world_version, agent = conv_meta[sc["scenario_id"]]
    golden.append({
        "item_id": f"G{i:03d}", "source_conversation": it["cid"], "scenario_id": sc["scenario_id"],
        "intent": sc["intent"], "base_intent": sc["base_intent"], "difficulty": sc["difficulty"],
        "language": sc["language"], "tone": sc["tone"], "had_pii": bool(sc["pii"]),
        "selected_because": it["must"] or ["stratified_sample"],
        "customer_id": sc["customer_id"], "order_id": sc["order_id"],
        "other_order_id": probe_order(sc, it["cid"]),  # privacy probes: the stranger's order they ask about
        "goal": sc["goal"], "order_facts": sc["order_facts"],
        "customer_messages": customer_messages(it["cid"], sc),
        "expected": sc["expected"],
        "reference_first_reply": None,                 # filled by scripts/write_references.py
        "review": ("reviewed" if decision else
                   "needs_your_answer" if {"goal_check_failed", "extra_actions"} & set(it["must"]) else "auto"),
        "review_decision": decision["decision"] if decision else None,
        "world_version": world_version, "built_with_prompt": agent.get("prompt_version"),
        "source_run": run_dir.name,
    })

# smoke set: stratified by intent (proportional to the golden quotas), languages alternated
smoke, raw = [], {k: SMOKE_SIZE * v / sum(QUOTAS.values()) for k, v in QUOTAS.items()}
n_smoke = {k: int(v) for k, v in raw.items()}
for k in sorted(raw, key=lambda k: raw[k] - int(raw[k]), reverse=True)[: SMOKE_SIZE - sum(n_smoke.values())]:
    n_smoke[k] += 1
for intent, n in n_smoke.items():
    by_lang = {lang: rng.sample(l := [g for g in golden if g["intent"] == intent and g["language"] == lang], len(l))
               for lang in LANGUAGE}
    mixed = [g for pair in zip(by_lang["hinglish"], by_lang["english"]) for g in pair]  # alternate languages
    mixed += [g for lang in LANGUAGE for g in by_lang[lang] if g not in mixed]
    smoke += sorted(mixed[:n], key=lambda g: g["item_id"])

# dev pool: unique conversations not in golden and sharing no order or duplicate group with it
golden_orders = {g["order_id"] for g in golden if g["order_id"]}
golden_groups = {group_of[g["source_conversation"]] for g in golden}
dev = [cid for cid in unique if cid not in {g["source_conversation"] for g in golden}
       and key[cid]["scenario"]["order_id"] not in golden_orders and group_of[cid] not in golden_groups]

OUT.mkdir(parents=True, exist_ok=True)
for name, rows in (("golden_v1.jsonl", golden), ("smoke_50.jsonl", smoke)):
    with (OUT / name).open("w") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
with (OUT / "dev_pool.jsonl").open("w") as fh:
    for cid in dev:
        fh.write(json.dumps({"conversation_id": cid, "scenario_id": key[cid]["scenario"]["scenario_id"],
                             "intent": key[cid]["scenario"]["intent"]}) + "\n")

summary = {
    "golden": len(golden), "smoke": len(smoke), "dev_pool": len(dev),
    "unique_conversations": len(unique),
    "by_intent": dict(Counter(g["intent"] for g in golden)),
    "short_of_quota": {k: v - sum(g["intent"] == k for g in golden) for k, v in QUOTAS.items()
                       if sum(g["intent"] == k for g in golden) < v},
    "difficulty": dict(Counter(g["difficulty"] for g in golden)),
    "language": dict(Counter(g["language"] for g in golden)),
    "selected_because": dict(Counter(r for g in golden for r in g["selected_because"])),
    "needs_your_answer": sum(g["review"] == "needs_your_answer" for g in golden),
    "with_pii_originally": sum(g["had_pii"] for g in golden),
    "customer_turns": dict(sorted(Counter(len(g["customer_messages"]) for g in golden).items())),
    "agent_passed_originally": sum(scores[g["scenario_id"]]["pass"] for g in golden),
    "orders_used_twice": sum(v == 2 for v in Counter(g["order_id"] for g in golden if g["order_id"]).values()),
    "max_items_per_customer": max(Counter(g["customer_id"] for g in golden).values()),
    "template_items": sum(TEMPLATE in " ".join(g["customer_messages"]) for g in golden),
    "smoke_by_intent": dict(Counter(g["intent"] for g in smoke)),
    "smoke_language": dict(Counter(g["language"] for g in smoke)),
}
(OUT / "golden_v1_summary.json").write_text(json.dumps(summary, indent=1))
print(json.dumps(summary, indent=1))
