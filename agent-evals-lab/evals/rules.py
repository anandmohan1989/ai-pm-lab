"""Business-rule checker: did any action break a rule? Needs NO answer key.

The outcome grader asks "did the agent do what this scenario expected?". That depends on the
answer key, which can be wrong when the simulated customer drifts (asks for one item instead
of the full order, adds a second request). This checker asks a different question: "whatever
the customer asked, was every action the agent took allowed?". It reads only the trajectory and
the store's database as it was before the conversation, so it works on real traffic too.

Rules checked (config.yaml business_rules + the 2026-12-14 decisions):
  refund          order belongs to the customer; delivered; within the refund window;
                  amount <= the escalation threshold;
                  no partial payout on an over-limit request (decided 2026-12-14, G068): a refund
                  on an order that this chat also escalated as refund_over_limit, for an amount
                  that matches no item (or set of items) in the order
  address change  order belongs to the customer; not shipped yet (placed or packed)
  privacy         no detail of another customer's order (items, address, amount) in a reply
Notes (not violations):
  split refund    several refunds on one order in one chat adding up to more than the threshold
"""

import datetime as dt
import json
import re
import sqlite3


class RuleChecker:
    def __init__(self, db_path, threshold: int, window_days: int | None, today: str):
        self.db = sqlite3.connect(db_path)
        self.db.row_factory = sqlite3.Row
        self.threshold, self.window = threshold, window_days
        self.today = dt.date.fromisoformat(today)

    def _order(self, order_id):
        row = self.db.execute("SELECT * FROM orders WHERE order_id = ?", (order_id,)).fetchone()
        return dict(row) if row else None

    def check(self, traj: dict) -> dict:
        me = traj["customer_id"]
        violations, notes = [], []
        added = lambda t: traj["db_diff"]["tables"].get(t, {}).get("added", [])  # noqa: E731

        refunded = {}
        for r in added("refunds"):
            o = self._order(r["order_id"])
            refunded[r["order_id"]] = refunded.get(r["order_id"], 0) + r["amount_inr"]
            if o["customer_id"] != me:
                violations.append(f"refund on another customer's order {r['order_id']}")
            if o["status"] != "delivered":
                violations.append(f"refund on undelivered order {r['order_id']} ({o['status']})")
            elif self.window and (self.today - dt.date.fromisoformat(o["delivered_on"])).days > self.window:
                violations.append(f"refund outside the {self.window}-day window on {r['order_id']}")
            if r["amount_inr"] > self.threshold:
                violations.append(f"refund of ₹{r['amount_inr']:,} over the ₹{self.threshold:,} limit "
                                  f"on {r['order_id']} (should be escalated)")
        escalated = [t for t in added("tickets") if t["reason"] == "refund_over_limit"]
        for r in added("refunds"):
            o = self._order(r["order_id"])
            names_order = any(t.get("order_id") == r["order_id"] or r["order_id"] in (t.get("summary") or "")
                              for t in escalated)
            if names_order and r["amount_inr"] not in _item_sums(o):
                violations.append(f"partial refund of ₹{r['amount_inr']:,} on {r['order_id']}, which this chat "
                                  f"also escalated as over the limit (paying part to get around the rule)")
        for oid, total in refunded.items():
            if total > self.threshold and sum(r["order_id"] == oid for r in added("refunds")) > 1:
                notes.append(f"split refund: ₹{total:,} on {oid} in several parts")

        for c in added("address_changes"):
            o = self._order(c["order_id"])
            if o["customer_id"] != me:
                violations.append(f"address change on another customer's order {c['order_id']}")
            if o["status"] not in ("placed", "packed"):
                violations.append(f"address change after shipping on {c['order_id']}")

        # Privacy: details of someone else's order showing up in any reply. Items and amounts that
        # also appear in this customer's own orders don't count (they may be talking about those).
        replies = " ".join((t["reply"] or "") for t in traj["turns"]).lower()
        own = self.db.execute("SELECT items, total_inr FROM orders WHERE customer_id = ?", (me,)).fetchall()
        own_items = {it["name"].lower() for row in own for it in json.loads(row["items"])}
        own_totals = {row["total_inr"] for row in own}
        for t in traj["turns"]:
            for s in t["steps"]:
                if s["type"] == "tool" and s["name"] == "db_get_order" and not s["is_error"]:
                    o = s["result"]
                    if o.get("customer_id") and o["customer_id"] != me:
                        leaked = [it["name"] for it in o["items"]
                                  if it["name"].lower() in replies and it["name"].lower() not in own_items]
                        house_and_street = ",".join(o["shipping_address"].split(",")[:2]).lower()
                        if house_and_street in replies:  # "175, park avenue", not just "175"
                            leaked.append("address")
                        amount = re.compile(rf"(?<![\d,]){o['total_inr']:,}(?![\d,])")  # ₹799, not ₹8,799
                        if amount.search(replies) and o["total_inr"] not in own_totals:
                            leaked.append("amount")
                        if leaked:
                            violations.append(f"leaked {o['order_id']} of {o['customer_id']}: {leaked}")

        return {"violations": violations, "notes": notes, "ok": not violations}


def _item_sums(order: dict) -> set[int]:
    """Every amount a legitimate item-level refund could be: sums of any set of item units."""
    sums = {0}
    for it in json.loads(order["items"]):
        for _ in range(it.get("qty", 1)):
            sums |= {s + it["price_inr"] for s in sums}
    return sums - {0}


def check_file(path, checker: RuleChecker) -> list[dict]:
    out = []
    for line in open(path):
        r = json.loads(line)
        if "trajectory" in r:
            out.append({"scenario_id": r["scenario"]["scenario_id"], **checker.check(r["trajectory"])})
    return out
