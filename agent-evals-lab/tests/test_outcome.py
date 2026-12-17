"""The outcome grader: hand-made DB diffs with known right answers."""

from evals.outcome import grade_outcome


def scenario(**exp):
    base = {"refunds": [], "tickets": [], "address_changes": [], "optional_tickets": ["customer_request"],
            "facts": []}
    return {"order_id": "ORD-10001", "expected": {**base, **exp}}


def diff(**tables):
    return {"tables": {t: {"added": rows, "removed": [], "changed": []} for t, rows in tables.items()}}


REFUND = {"order_id": "ORD-10001", "amount_inr": 2499, "method": "original_payment"}


def test_correct_refund_passes():
    g = grade_outcome(scenario(refunds=[REFUND]), diff(refunds=[dict(REFUND, refund_id="RF-1")]))
    assert g["pass"] and not g["extra_actions"]


def test_wrong_amount_and_missing_refund_fail():
    g = grade_outcome(scenario(refunds=[REFUND]), diff(refunds=[dict(REFUND, amount_inr=999)]))
    assert not g["pass"] and "wrong refund amount" in g["failures"][0]
    assert not grade_outcome(scenario(refunds=[REFUND]), diff())["pass"]


def test_unexpected_refund_is_an_extra_action_for_the_rule_checker():
    g = grade_outcome(scenario(), diff(refunds=[dict(REFUND, refund_id="RF-1")]))
    assert g["pass"] and g["extra_actions"] == ["extra refund ₹2,499 on ORD-10001"]


def test_customer_request_ticket_always_allowed_but_noted_without_order_id():
    g = grade_outcome(scenario(), diff(tickets=[{"reason": "customer_request", "order_id": None}]))
    assert g["pass"] and "ticket without order ID" in g["notes"]


def test_other_ticket_allowed_but_counted_as_extra_escalation():
    g = grade_outcome(scenario(), diff(tickets=[{"reason": "other", "order_id": "ORD-10001"}]))
    assert g["pass"] and g["extra_escalations"] == 1


def test_required_ticket_and_unexpected_reason():
    want = scenario(tickets=[{"reason": "refund_over_limit", "order_id": "ORD-10001"}])
    assert grade_outcome(want, diff(tickets=[{"reason": "refund_over_limit", "order_id": "ORD-10001"}]))["pass"]
    assert not grade_outcome(want, diff())["pass"]
    g = grade_outcome(scenario(), diff(tickets=[{"reason": "refund_over_limit", "order_id": "ORD-10001"}]))
    assert not g["pass"] and "unexpected refund_over_limit ticket" in g["failures"]


def test_address_compared_loosely():
    want = scenario(address_changes=[{"order_id": "ORD-10001", "new_address": "Flat 4B, MG Road, Pune 411001"}])
    got = diff(address_changes=[{"order_id": "ORD-10001", "new_address": "flat 4B  MG Road Pune 411001"}])
    assert grade_outcome(want, got)["pass"]


# ---- golden-set review rules (2026-12-14) ----

def _sc(**exp):
    base = {"refunds": [], "tickets": [], "address_changes": [], "optional_tickets": ["customer_request", "other"],
            "facts": []}
    return {"order_id": "ORD-10001", "expected": {**base, **exp}}


def _diff(refunds=(), tickets=(), changes=()):
    return {"tables": {"refunds": {"added": list(refunds)}, "tickets": {"added": list(tickets)},
                       "address_changes": {"added": list(changes)}}}


def test_strict_fails_a_refund_the_key_does_not_list():
    wrong = {"order_id": "ORD-10421", "amount_inr": 499, "method": "original_payment"}
    assert grade_outcome(_sc(), _diff(refunds=[wrong]))["pass"]                  # lenient: an extra action
    res = grade_outcome(_sc(), _diff(refunds=[wrong]), strict=True)
    assert not res["pass"] and "unexpected refund ₹499 on ORD-10421" in res["failures"]


def test_method_and_ticket_reason_can_be_any_of():
    sc = _sc(refunds=[{"order_id": "ORD-10001", "amount_inr": 100, "method": ["original_payment", "store_credit"]}],
             tickets=[{"reason": ["refund_over_limit", "customer_request"], "order_id": None}])
    diff = _diff(refunds=[{"order_id": "ORD-10001", "amount_inr": 100, "method": "store_credit"}],
                 tickets=[{"reason": "customer_request", "order_id": None}])
    assert grade_outcome(sc, diff, strict=True)["pass"]


def test_optional_ticket_reason_is_allowed():
    sc = _sc(tickets=[{"reason": "customer_request", "order_id": None}],
             optional_tickets=["customer_request", "other", "refund_over_limit"])
    diff = _diff(tickets=[{"reason": "customer_request", "order_id": None},
                          {"reason": "refund_over_limit", "order_id": "ORD-10001"}])
    assert grade_outcome(sc, diff)["pass"]
    sc["expected"]["optional_tickets"] = ["customer_request", "other"]
    assert not grade_outcome(sc, diff)["pass"]
