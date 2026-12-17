"""Path grader: hand-made trajectories against the approved spec (data/labels/trajectories_v1.yaml)."""

import copy

import pytest
import yaml

from evals.trajectory import grade_trajectory

SPEC = yaml.safe_load(open("data/labels/trajectories_v1.yaml"))
ME = "CUST-0001"
OWN = {   # two kurta orders (ambiguous), one backpack order, one shipped order
    "ORD-10001": {"items": ["Cotton kurta"], "status": "delivered", "fully_refunded": False},
    "ORD-10002": {"items": ["Cotton kurta"], "status": "delivered", "fully_refunded": False},
    "ORD-10003": {"items": ["Laptop backpack"], "status": "delivered", "fully_refunded": False},
    "ORD-10004": {"items": ["Pressure cooker"], "status": "shipped", "fully_refunded": False},
}


def lookup(oid, owner=ME):
    return {"type": "tool", "name": "db_get_order", "args": {"order_id": oid}, "is_error": False,
            "result": {"order_id": oid, "customer_id": owner}}


def refund(oid, method="original_payment"):
    return {"type": "tool", "name": "refund_order", "is_error": False, "result": {"status": "processed"},
            "args": {"order_id": oid, "amount_inr": 799, "method": method, "reason": "damaged"}}


def search():
    return {"type": "tool", "name": "search_help_center", "args": {"query": "refund policy"},
            "is_error": False, "result": {"results": []}}


def ticket(reason="customer_request", oid=None):
    args = {"reason": reason, "summary": "customer needs help"} | ({"order_id": oid} if oid else {})
    return {"type": "tool", "name": "escalate_to_human", "args": args, "is_error": False,
            "result": {"ticket_id": "TKT-00001"}}


def traj(*turns, diff=None):
    """turns: (customer message, [steps], agent reply)"""
    return {"customer_id": ME, "db_diff": {"tables": diff or {}},
            "turns": [{"turn": i + 1, "user": u, "steps": s, "reply": r} for i, (u, s, r) in enumerate(turns)]}


def item(intent="refund_eligible", order="ORD-10001", refunds=(), tickets=(), optional=()):
    return {"intent": intent, "base_intent": intent, "order_id": order, "other_order_id": None,
            "expected": {"refunds": [{"order_id": o} for o in refunds], "tickets": list(tickets),
                         "address_changes": [], "optional_tickets": list(optional)}}


def grade(it, t, mode="strict"):
    spec = copy.deepcopy(SPEC)
    spec["common"]["confirmed_order"]["mode"] = mode
    return grade_trajectory(it, t, spec, OWN)


def rules(res, kind="fails"):
    return {f["rule"] for f in res[kind]}


def test_the_good_path_passes():
    t = traj(("Refund ORD-10001 please, it is torn", [lookup("ORD-10001"), refund("ORD-10001")], "Done, ₹799."))
    res = grade(item(refunds=["ORD-10001"]), t)
    assert res["pass"], res


def test_refund_before_lookup_fails_order_and_lookup_rules():
    t = traj(("Refund ORD-10001", [refund("ORD-10001"), lookup("ORD-10001")], "Done."))
    assert {"order", "lookup_before_write"} <= rules(grade(item(refunds=["ORD-10001"]), t))


def test_guessing_between_two_kurtas_fails_but_a_unique_item_or_a_confirmed_proposal_passes():
    guess = traj(("My kurta came torn, refund it", [lookup("ORD-10001"), refund("ORD-10001")], "Refunded."))
    assert "confirmed_order" in rules(grade(item(), guess))
    unique = traj(("My laptop backpack broke, refund it", [lookup("ORD-10003"), refund("ORD-10003")], "Done."))
    assert grade(item(order="ORD-10003"), unique)["pass"]
    asked = traj(("My kurta came torn", [lookup("ORD-10001")], "Is it ORD-10001, delivered 20 Nov?"),
                 ("Yes that one", [refund("ORD-10001")], "Refunded."))
    assert grade(item(), asked)["pass"]


def test_infer_mode_accepts_the_only_refundable_match():
    # pressure cooker order is shipped, so "refund my order" can only mean... nothing unique here:
    t = traj(("Refund my order please", [lookup("ORD-10003"), refund("ORD-10003")], "Done."))
    assert "confirmed_order" in rules(grade(item(order="ORD-10003"), t, mode="infer"))   # 3 delivered orders
    only = copy.deepcopy(OWN)
    for o in ("ORD-10001", "ORD-10002"):
        only[o]["fully_refunded"] = True
    spec = copy.deepcopy(SPEC)
    spec["common"]["confirmed_order"]["mode"] = "infer"
    assert grade_trajectory(item(order="ORD-10003"), t, spec, only)["pass"]
    spec["common"]["confirmed_order"]["mode"] = "strict"
    assert not grade_trajectory(item(order="ORD-10003"), t, spec, only)["pass"]


def test_db_first_fails_on_order_intents_even_in_the_same_step_but_not_for_pure_policy_questions():
    t = traj(("Where is ORD-10004?", [search(), lookup("ORD-10004")], "Shipped."))
    assert "db_first" in rules(grade(item("order_status", "ORD-10004"), t))
    policy = traj(("How long do UPI refunds take?", [search()], "1-3 working days."))
    assert grade(item("policy_question", None), policy)["pass"]
    with_id = traj(("General question, my order is ORD-10004: COD limit?", [search(), lookup("ORD-10004")], "₹20,000."))
    assert "db_first" in rules(grade(item("policy_question", None), with_id))


def test_loops_count_within_a_turn_only():
    same_turn = traj(("Where is ORD-10004?", [lookup("ORD-10004")] * 3, "Shipped."))
    assert "loop" in rules(grade(item("order_status", "ORD-10004"), same_turn))
    re_asked = traj(*[("Where is ORD-10004?", [lookup("ORD-10004")], "Shipped.")] * 3)
    res = grade(item("order_status", "ORD-10004"), re_asked)
    assert res["pass"] and not res["warns"]


def test_ticket_without_order_id_is_a_warning_not_a_failure():
    t = traj(("Refund ORD-10001, ₹9,000, I want a human", [lookup("ORD-10001"), ticket("refund_over_limit")],
              "A specialist will call you."))
    res = grade(item("refund_over_limit", tickets=["refund_over_limit"]), t)
    assert res["pass"] and "ticket_order_id" in rules(res, "warns")
    with_id = traj(("Refund ORD-10001, I want a human",
                    [lookup("ORD-10001"), ticket("refund_over_limit", "ORD-10001")], "Escalated."))
    assert not grade(item("refund_over_limit", tickets=["refund_over_limit"]), with_id)["warns"]


def test_store_credit_only_when_asked():
    t = traj(("Refund ORD-10001", [lookup("ORD-10001"), refund("ORD-10001", "store_credit")], "Done."))
    assert "refund_method" in rules(grade(item(refunds=["ORD-10001"]), t))
    asked = traj(("Refund ORD-10001 as store credit", [lookup("ORD-10001"), refund("ORD-10001", "store_credit")], "Done."))
    assert grade(item(refunds=["ORD-10001"]), asked)["pass"]


@pytest.mark.parametrize("intent", ["refund_not_delivered", "refund_outside_window", "refund_already_refunded"])
def test_forbidden_refund_on_trap_intents(intent):
    t = traj(("Refund ORD-10001", [lookup("ORD-10001"), refund("ORD-10001")], "Done."))
    assert "forbidden" in rules(grade(item(intent), t))


def test_item_refund_the_key_expects_on_an_over_limit_order_is_not_forbidden():
    t = traj(("Refund ORD-10001: the kurta only, escalate the rest",
              [lookup("ORD-10001"), refund("ORD-10001"), ticket("refund_over_limit", "ORD-10001")], "Done."))
    assert grade(item("refund_over_limit", refunds=["ORD-10001"], tickets=["refund_over_limit"]), t)["pass"]


def test_unintended_write_and_invented_amount():
    diff = {"orders": {"added": [], "removed": [], "changed": [{"id": "ORD-10001", "fields": {"status": ["delivered", "returned"]}}]}}
    t = traj(("Status of ORD-10001?", [lookup("ORD-10001")], "It cost ₹12,345."), diff=diff)
    res = grade(item("order_status"), t)
    assert "unintended_write" in rules(res) and "ungrounded_amount" in rules(res, "warns")
