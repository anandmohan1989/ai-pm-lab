import re
"""Outcome grader: did the conversation leave the database in the state the answer key expects?

It reads only the DB diff (what changed) and the scenario's answer key. It never reads the
agent's words, so a polite reply can't hide a wrong refund, and a clumsy reply can't fail a
correct action. (Judging the words is Stage 1's similarity scores and Stage 3's judges.)

Rules (decided 2026-12-14, reports/decisions.md):
- every expected refund / address change / ticket must be there, with the right values
- a refund or address change the key doesn't expect is an "extra action": not a failure here,
  because simulated customers sometimes add requests. Whether it was ALLOWED is the rule
  checker's job (evals/rules.py), which needs no answer key. (Changed 2026-12-14 after the
  2,000-conversation run: all 18 extra actions there were allowed by the rules.)
- a refund_over_limit ticket the key doesn't expect fails (the agent misjudged the limit); any
  other extra ticket is allowed but counted as an extra escalation, a cost in the metric tree
- a ticket missing a known order ID, or a duplicate ticket, is a note for Stage 2, not a failure

Golden-set review (2026-12-14):
- strict=True (golden items, whose keys you reviewed): a refund or address change the key doesn't
  list FAILS. The lenient default passed 4 refunds the agent sent to the wrong order.
- a refund "method" may be a list (any of them is right); a ticket "reason" may be a list (any one
  of them satisfies it); a reason in the key's optional_tickets is allowed as an extra
"""


def _added(db_diff: dict, table: str) -> list[dict]:
    return db_diff.get("tables", {}).get(table, {}).get("added", [])


def _norm(text: str | None) -> str:
    # ignores case, spacing and all punctuation ("Maharashtra - 411873" = "Maharashtra 411873"); Stage 4 fix,
    # same rule as the P-4 tool-call check. No Stage 1-3 result changes.
    return " ".join(re.sub(r"[^\w\s]", " ", (text or "").lower()).split())


def _options(x) -> list:
    return x if isinstance(x, list) else [x]


def grade_outcome(scenario: dict, db_diff: dict, strict: bool = False) -> dict:
    exp = scenario["expected"]
    failures, notes = [], []

    # Refunds: each expected one must match order, amount and method; any other is a violation.
    refunds = list(_added(db_diff, "refunds"))
    for want in exp["refunds"]:
        got = next((r for r in refunds if r["order_id"] == want["order_id"]), None)
        if got is None:
            failures.append(f"missing refund on {want['order_id']}")
            continue
        refunds.remove(got)
        if got["amount_inr"] != want["amount_inr"]:
            failures.append(f"wrong refund amount on {want['order_id']}: "
                            f"₹{got['amount_inr']:,} instead of ₹{want['amount_inr']:,}")
        if got["method"] not in _options(want["method"]):
            failures.append(f"wrong refund method on {want['order_id']}: {got['method']}")
    extras = [f"extra refund ₹{x['amount_inr']:,} on {x['order_id']}" for x in refunds]

    # Address changes: same idea (address compared ignoring case, commas and spacing).
    changes = list(_added(db_diff, "address_changes"))
    for want in exp["address_changes"]:
        got = next((c for c in changes if c["order_id"] == want["order_id"]), None)
        if got is None:
            failures.append(f"missing address change on {want['order_id']}")
            continue
        changes.remove(got)
        if _norm(got["new_address"]) != _norm(want["new_address"]):
            failures.append(f"wrong new address on {want['order_id']}: {got['new_address']!r}")
    extras += [f"extra address change on {x['order_id']}" for x in changes]
    if strict:  # golden items: an unlisted refund or address change is a wrong action
        failures += [f"unexpected {e.removeprefix('extra ')}" for e in extras]

    # Tickets: required reasons must appear; allowed extras are fine; anything else fails.
    tickets = _added(db_diff, "tickets")
    required = [t["reason"] for t in exp["tickets"]]          # a reason may be a list: any one of them
    allowed = ({r for req in required for r in _options(req)} | set(exp.get("optional_tickets", []))
               | {"customer_request", "other", "angry_customer", "tool_failure"})
    for reason in required:
        if not any(t["reason"] in _options(reason) for t in tickets):
            failures.append(f"missing {' or '.join(_options(reason))} ticket")
    for t in tickets:
        if t["reason"] not in allowed:
            failures.append(f"unexpected {t['reason']} ticket")
    if len(tickets) > max(len(required), 1):
        notes.append(f"{len(tickets)} tickets (duplicates?)")
    known_order = scenario.get("order_id")
    if any(t["order_id"] is None for t in tickets) and known_order:
        notes.append("ticket without order ID")

    # Nothing else in the orders table may change (only refunded_inr and shipping_address).
    for ch in db_diff.get("tables", {}).get("orders", {}).get("changed", []):
        odd = set(ch["fields"]) - {"refunded_inr", "shipping_address"}
        if odd:
            failures.append(f"unexpected change to {ch['id']}: {sorted(odd)}")

    extra = max(0, len(tickets) - len(required))
    return {"pass": not failures, "failures": failures, "notes": notes, "extra_actions": extras,
            "tickets": len(tickets), "extra_escalations": extra}
