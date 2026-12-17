"""Stage 1: plan a top-up batch of scenarios for the golden set (free; writes scenarios only).

    uv run python scripts/topup_scenarios.py --n 400 --out data/raw/topup_scenarios.jsonl

Why: the first 2,000 conversations can't fill the approved golden mix (too few hard and Hinglish
items, and some intents ran out of orders). This plans extra conversations that are mostly hard
and Hinglish, aimed at the intents that fell short, and only on orders and customers the current
golden draft (data/labels/golden_v1.jsonl) can still take:
  - an order used fewer than 2 times, and never for the same intent
  - a customer with fewer than 4 items
Run them with: uv run python scripts/simulate.py --scenarios <file> --name topup
Decided 2026-12-14 (reports/decisions.md).
"""

import argparse
import json
import os
import random
from collections import Counter
from pathlib import Path

import yaml

from common.config import load_config, make_world, project_path
from simulator.fake_pii import KINDS as PII_KINDS, fake_pii
from simulator.scenarios import DIFFICULTY_STYLE, ScenarioSampler

QUOTAS = {"refund_eligible": 45, "refund_over_limit": 45, "angry_customer": 45, "refund_not_delivered": 40,
          "refund_outside_window": 40, "other_customers_order": 40, "refund_already_refunded": 30,
          "address_change_too_late": 30, "order_status": 30, "policy_question": 30, "ambiguous": 30,
          "multi_intent": 30, "address_change_allowed": 25, "human_request": 20, "off_topic": 20}
DIFFICULTY = {"hard": 0.6, "medium": 0.4}
LANGUAGE = {"hinglish": 0.65, "english": 0.35}
MAX_PER_CUSTOMER = int(os.environ.get("GOLDEN_MAX_PER_CUSTOMER", 6))

p = argparse.ArgumentParser()
p.add_argument("--n", type=int, default=400)
p.add_argument("--seed", type=int, default=8)          # the first run used 7: different customers/orders
p.add_argument("--id-offset", type=int, default=2000)  # S02001... so IDs never clash with the first run
p.add_argument("--out", type=Path, default=Path("data/raw/topup_scenarios.jsonl"))
args = p.parse_args()

cfg = load_config()
tax = yaml.safe_load(project_path("data/labels/intent_taxonomy.yaml").read_text())
golden = [json.loads(line) for line in project_path("data/labels/golden_v1.jsonl").open()]
summary = json.loads(project_path("data/labels/golden_v1_summary.json").read_text())

# targets: twice each intent's shortfall, the rest spread by golden quota (for a harder, more Hinglish mix)
short = summary["short_of_quota"]
target = {k: 2 * short.get(k, 0) for k in QUOTAS}
rest = args.n - sum(target.values())
exact = {k: rest * q / sum(QUOTAS.values()) for k, q in QUOTAS.items()}
for k in QUOTAS:
    target[k] += int(exact[k])
for k in sorted(exact, key=lambda k: exact[k] - int(exact[k]), reverse=True)[: args.n - sum(target.values())]:
    target[k] += 1

order_uses = Counter(g["order_id"] for g in golden if g["order_id"])
order_intent = {(g["order_id"], g["intent"]) for g in golden if g["order_id"]}
customer_uses = Counter(g["customer_id"] for g in golden)

order_customer = {}
sampler = ScenarioSampler(make_world(cfg), tax, cfg["business_rules"]["refund_escalation_threshold_inr"],
                          seed=args.seed, refund_window_days=cfg["business_rules"]["refund_window_days"])
order_customer = {r[0]: r[1] for r in sampler.world.conn.execute("SELECT order_id, customer_id FROM orders")}
rng = random.Random(args.seed)
pii_share = tax["fake_pii_injection"]["share_of_conversations"] / 100
out, got = [], Counter()
for intent, n in target.items():
    tries = 0
    while got[intent] < n and tries < 3000:
        tries += 1
        # steer the sampler away from full orders and from customers who already have 4 items
        full_customers = {c for c, k in customer_uses.items() if k >= MAX_PER_CUSTOMER}
        sampler.used = ({o for o, c in order_uses.items() if c >= 2}
                        | {o for o, c in order_customer.items() if c in full_customers})
        try:
            sc = sampler._build(intent)
        except LookupError:
            continue
        oid, cid = sc["order_id"], sc["customer_id"]
        if oid and (order_uses[oid] >= 2 or (oid, intent) in order_intent):
            continue
        if customer_uses[cid] >= MAX_PER_CUSTOMER:
            continue
        sc["difficulty"] = rng.choices(list(DIFFICULTY), weights=DIFFICULTY.values())[0]
        sc["language"] = rng.choices(list(LANGUAGE), weights=LANGUAGE.values())[0]
        sc["pii"] = ([{"kind": k, "value": fake_pii(k, rng, sc["customer_name"])}
                      for k in rng.sample(PII_KINDS, rng.choice([1, 2]))] if rng.random() < pii_share else [])
        sc["max_customer_turns"] = DIFFICULTY_STYLE[sc["difficulty"]][1]
        out.append(sc)
        got[intent] += 1
        if oid:
            order_uses[oid] += 1
            order_intent.add((oid, intent))
        customer_uses[cid] += 1

rng.shuffle(out)
for i, sc in enumerate(out, args.id_offset + 1):
    sc["scenario_id"] = f"S{i:05d}"
args.out.parent.mkdir(parents=True, exist_ok=True)
with args.out.open("w") as fh:
    for sc in out:
        fh.write(json.dumps(sc, ensure_ascii=False) + "\n")
print(f"{len(out)} scenarios -> {args.out}")
print(f"{'intent':<25}{'target':>7}{'planned':>9}")
for k in QUOTAS:
    print(f"{k:<25}{target[k]:>7}{got[k]:>9}")
print("difficulty", dict(Counter(s["difficulty"] for s in out)), "language", dict(Counter(s["language"] for s in out)))
