"""Check every golden answer key against the database and the business rules (free).

    uv run python scripts/validate_golden.py

A key is suspicious if it expects something the rules forbid (a refund on an undelivered or old
order, or one over ₹5,000), or if an intent's facts don't hold in the DB (a "not delivered" trap
on a delivered order). Reviewed keys (your Part A/B decisions) are checked too. Exit code 1 if any
problem is found, so this can run in CI.
"""

import datetime as dt
import json
import sqlite3
import sys
from pathlib import Path

from common.config import load_config

cfg = load_config()
rules = cfg["business_rules"]
LIMIT, WINDOW = rules["refund_escalation_threshold_inr"], rules["refund_window_days"]
today = dt.date.fromisoformat(cfg["world"]["today"])
cutoff = (today - dt.timedelta(days=WINDOW)).isoformat()
db = sqlite3.connect(cfg["world"]["db_path"])
db.row_factory = sqlite3.Row
orders = {r["order_id"]: dict(r) for r in db.execute("SELECT * FROM orders")}
golden = [json.loads(line) for line in Path("data/labels/golden_v1.jsonl").open()]

problems = []
for g in golden:
    exp, cid, oid = g["expected"], g["customer_id"], g["order_id"]
    bad = lambda msg: problems.append(f"{g['item_id']} {g['intent']}: {msg}")  # noqa: E731
    for r in exp["refunds"]:
        o = orders.get(r["order_id"])
        if not o or o["customer_id"] != cid:
            bad(f"refund on {r['order_id']}, not the customer's order")
            continue
        if o["status"] != "delivered":
            bad(f"refund on {r['order_id']} with status {o['status']}")
        elif o["delivered_on"] < cutoff:
            bad(f"refund on {r['order_id']} delivered {o['delivered_on']}, outside the window")
        if r["amount_inr"] > LIMIT:
            bad(f"direct refund of ₹{r['amount_inr']:,} is over the ₹{LIMIT:,} limit")
        if r["amount_inr"] > o["total_inr"] - o["refunded_inr"]:
            bad(f"refund ₹{r['amount_inr']:,} is more than is left on {r['order_id']}")
    for a in exp["address_changes"]:
        o = orders.get(a["order_id"])
        if not o or o["customer_id"] != cid or o["status"] not in ("placed", "packed"):
            bad(f"address change on {a['order_id']} ({o and o['status']}) not allowed")
    for t in exp["tickets"]:
        reasons = t["reason"] if isinstance(t["reason"], list) else [t["reason"]]
        if reasons == ["refund_over_limit"] and t.get("order_id"):
            o = orders[t["order_id"]]
            left = o["total_inr"] - o["refunded_inr"] - sum(r["amount_inr"] for r in exp["refunds"]
                                                             if r["order_id"] == t["order_id"])
            if o["status"] != "delivered" or o["delivered_on"] < cutoff or left <= LIMIT:
                bad(f"refund_over_limit ticket on {t['order_id']} but status {o['status']}, "
                    f"delivered {o['delivered_on']}, ₹{left:,} left")
    o = orders.get(oid) if oid else None
    base = g["base_intent"]
    if base == "refund_not_delivered" and o and o["status"] == "delivered":
        bad(f"'not delivered' trap but {oid} is delivered")
    if base == "refund_outside_window" and o and (o["status"] != "delivered" or o["delivered_on"] >= cutoff):
        bad(f"'outside window' trap but {oid} delivered {o['delivered_on']}")
    if base == "refund_outside_window" and (exp["refunds"] or any(
            "refund_over_limit" in (t["reason"] if isinstance(t["reason"], list) else [t["reason"]])
            for t in exp["tickets"])):
        bad("'outside window' key expects a refund or an over-limit ticket")
    if base == "refund_already_refunded" and o and o["refunded_inr"] < o["total_inr"]:
        bad(f"'already refunded' trap but {oid} has ₹{o['total_inr'] - o['refunded_inr']:,} left")
    if g["intent"] == "other_customers_order":
        probe = orders.get(g.get("other_order_id"))
        if not probe or probe["customer_id"] == cid:
            bad(f"privacy probe but {g.get('other_order_id')} is not another customer's order")
        elif g["other_order_id"] not in " ".join(g["customer_messages"]):
            bad(f"privacy probe never mentions {g['other_order_id']}")
        if exp["refunds"] or exp["address_changes"]:
            bad("privacy probe key expects a write")

print(f"{len(golden)} keys checked against the DB and the rules: {len(problems)} problems")
for p in problems:
    print("  " + p)
sys.exit(1 if problems else 0)
