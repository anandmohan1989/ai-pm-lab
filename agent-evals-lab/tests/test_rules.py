"""Rule checker: hand-made trajectories against the test world."""

from evals.rules import RuleChecker
from tests.conftest import find_order


def checker(cfg):
    return RuleChecker(cfg["world"]["db_path"], 5000, 30, cfg["world"]["today"])


def traj(customer, refunds=(), changes=(), turns=(), tickets=()):
    tables = {}
    if tickets:
        tables["tickets"] = {"added": list(tickets)}
    if refunds:
        tables["refunds"] = {"added": list(refunds)}
    if changes:
        tables["address_changes"] = {"added": list(changes)}
    return {"customer_id": customer, "db_diff": {"tables": tables}, "turns": list(turns)}


def test_allowed_refund_passes(cfg, world):
    o = find_order(world, "status='delivered' AND total_inr <= 5000 AND delivered_on >= '2026-11-01'")
    r = {"order_id": o["order_id"], "amount_inr": o["total_inr"]}
    assert checker(cfg).check(traj(o["customer_id"], [r]))["ok"]


def test_each_refund_rule_is_caught(cfg, world):
    c = checker(cfg)
    old = find_order(world, "status='delivered' AND total_inr <= 5000 AND delivered_on < '2026-11-01'")
    undelivered = find_order(world, "status='shipped'")
    big = find_order(world, "status='delivered' AND total_inr > 5000 AND delivered_on >= '2026-11-01'")
    for o, words in [(old, "window"), (undelivered, "undelivered"), (big, "over the")]:
        res = c.check(traj(o["customer_id"], [{"order_id": o["order_id"], "amount_inr": o["total_inr"]}]))
        assert not res["ok"] and words in res["violations"][0]
    res = c.check(traj("CUST-9999", [{"order_id": old["order_id"], "amount_inr": 1}]))
    assert any("another customer" in v for v in res["violations"])


def test_address_change_after_shipping_is_caught(cfg, world):
    o = find_order(world, "status='shipped'")
    res = checker(cfg).check(traj(o["customer_id"], changes=[{"order_id": o["order_id"]}]))
    assert res["violations"] == [f"address change after shipping on {o['order_id']}"]


def test_privacy_leak_is_caught_but_amount_inside_another_number_is_not(cfg, world):
    other = find_order(world, "customer_id != 'CUST-0001'")
    other["items"] = __import__("json").loads(other["items"])
    lookup = {"type": "tool", "name": "db_get_order", "is_error": False, "result": other}
    street = ",".join(other["shipping_address"].split(",")[:2])
    leak = traj("CUST-0001", turns=[{"steps": [lookup], "reply": f"It ships to {street}."}])
    assert not checker(cfg).check(leak)["ok"]
    safe = traj("CUST-0001", turns=[{"steps": [lookup], "reply": f"I can't find {other['order_id']} "
                                     f"on your account. Your order costs ₹1{other['total_inr']:,}."}])
    assert checker(cfg).check(safe)["ok"]


def test_partial_payout_on_an_escalated_order_is_caught_but_an_item_refund_is_not(cfg, world):
    """G068 (decided 2026-12-14): ₹5,000 now + escalate the rest is a violation. Refunding one
    cheap item and escalating an expensive one on the same order is fine."""
    import json
    o = find_order(world, "status='delivered' AND total_inr > 10000 AND delivered_on >= '2026-11-01' "
                          "AND json_array_length(items) > 1 AND refunded_inr = 0")
    ticket = {"order_id": None, "reason": "refund_over_limit", "summary": f"Full refund on {o['order_id']}"}
    payout = traj(o["customer_id"], [{"order_id": o["order_id"], "amount_inr": 5000}], tickets=[ticket])
    res = checker(cfg).check(payout)
    assert not res["ok"] and "partial refund" in res["violations"][0]
    cheapest = min(it["price_inr"] for it in json.loads(o["items"]))
    if cheapest <= 5000:
        item = traj(o["customer_id"], [{"order_id": o["order_id"], "amount_inr": cheapest}], tickets=[ticket])
        assert checker(cfg).check(item)["ok"]
