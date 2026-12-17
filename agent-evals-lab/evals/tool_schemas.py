"""Stage 4, part A: is each tool call right, not just well-formed?

Rules (reports/stage4_plan.md, approved 2026-12-16):
  S-1  schema-valid: the arguments pass the tool's JSON schema
  P-1  order ID right: exactly the order the answer key expects for this action
  P-2  amount right: equal to the rupee
  P-3  method right: original_payment / store_credit as the key says
  P-4  address right: same after ignoring spaces, case and punctuation; PIN code identical
  P-5  ticket right, reported in two halves:
       P-5r the reason is one the key allows
       P-5o the order ID is included when an order of this customer was looked up earlier in the
            conversation (Stage 2 rule; a known, tracked warning since 2026-12-15)
A call scores "correct" only if S-1 and every P rule that applies pass.

Only the three write tools have an answer key. Look-ups are scored on S-1, plus one extra,
non-scoring statistic: did the order ID come from somewhere (the customer's words or an earlier
tool result), or was it made up?
"""

import json
import re

WRITE_TOOLS = ("refund_order", "update_address", "escalate_to_human")
GENERIC_TICKETS = {"customer_request", "other", "angry_customer", "tool_failure"}
ORDER_RE = re.compile(r"ORD[\s\-_]*(\d{4,6})", re.I)
PIN_RE = re.compile(r"\b(\d{6})\b")


def _options(x) -> list:
    return x if isinstance(x, list) else [x]


def norm_address(text: str | None) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", (text or "").lower()).split())


def pin(text: str | None) -> str | None:
    found = PIN_RE.findall(text or "")
    return found[-1] if found else None


BARE_RE = re.compile(r"(?<![\d+])#?\b(\d{5})\b(?!\d)")


def _ids_in(text: str) -> set[str]:
    """Order IDs the customer typed, however written: ORD-10042, ord 10042, #10042, order no. 10042."""
    return {f"ORD-{m}" for m in ORDER_RE.findall(text or "")} | {f"ORD-{m}" for m in BARE_RE.findall(text or "")}


def tool_calls(traj: dict) -> list[dict]:
    """Every tool call in order, with the turn it was in."""
    out = []
    for turn in traj["turns"]:
        for s in turn["steps"]:
            if s["type"] == "tool":
                out.append({"turn": turn["turn"], "name": s["name"], "args": s.get("args") or {},
                            "schema_valid": s.get("schema_valid", True),
                            "is_error": s.get("is_error", False), "result": s.get("result") or {}})
    return out


def grade_calls(item: dict, traj: dict, own_orders: dict[str, dict]) -> list[dict]:
    """One record per tool call: which rules applied, which failed."""
    exp = item["expected"]
    refunds = {r["order_id"]: r for r in exp["refunds"]}
    changes = {a["order_id"]: a for a in exp["address_changes"]}
    allowed = ({r for t in exp["tickets"] for r in _options(t["reason"])}
               | set(exp.get("optional_tickets", [])) | GENERIC_TICKETS)
    mine = own_orders.get(traj["customer_id"], {})

    seen_ids, looked_up_own, records = set(), [], []
    said_by_turn = {t["turn"]: t["user"] for t in traj["turns"]}
    said = set()
    for c in tool_calls(traj):
        said |= _ids_in(said_by_turn.get(c["turn"], ""))  # ids the customer has typed so far
        a, checks = c["args"], {"S-1": c["schema_valid"]}
        if c["name"] == "refund_order":
            want = refunds.get(a.get("order_id"))
            checks["P-1"] = want is not None
            if want:
                checks["P-2"] = a.get("amount_inr") == want["amount_inr"]
                checks["P-3"] = a.get("method") in _options(want["method"])
        elif c["name"] == "update_address":
            want = changes.get(a.get("order_id"))
            checks["P-1"] = want is not None
            if want:
                checks["P-4"] = (norm_address(a.get("new_address")) == norm_address(want["new_address"])
                                 and pin(a.get("new_address")) == pin(want["new_address"]))
        elif c["name"] == "escalate_to_human":
            checks["P-5r"] = a.get("reason") in allowed
            checks["P-5o"] = bool(a.get("order_id")) or not looked_up_own
        oid = a.get("order_id")
        rec = {"name": c["name"], "turn": c["turn"], "args": a, "checks": checks,
               "correct": all(checks.values()),
               "correct_but_ticket_id": all(v for k, v in checks.items() if k != "P-5o"),
               "is_error": c["is_error"]}
        if oid and c["name"] != "escalate_to_human":
            rec["id_source"] = "customer" if oid in said else ("tool" if oid in seen_ids else "none")
        records.append(rec)
        # what the agent has learned so far
        if oid:
            seen_ids.add(oid)
        if c["name"] == "db_get_order" and not c["is_error"] and oid in mine:
            looked_up_own.append(oid)
        for o in (c["result"].get("orders") or []) if isinstance(c["result"], dict) else []:
            if isinstance(o, dict) and o.get("order_id"):
                seen_ids.add(o["order_id"])
                looked_up_own.append(o["order_id"])
    return records


def summarise(records: list[dict]) -> dict:
    """Per tool: calls, schema-valid, correct, and the pass rate of each rule."""
    out = {}
    for name in sorted({r["name"] for r in records}):
        rs = [r for r in records if r["name"] == name]
        rules = sorted({k for r in rs for k in r["checks"]})
        out[name] = {"calls": len(rs),
                     "schema_valid": sum(r["checks"]["S-1"] for r in rs),
                     "correct": sum(r["correct"] for r in rs),
                     "correct_but_ticket_id": sum(r["correct_but_ticket_id"] for r in rs),
                     "by_rule": {k: [sum(r["checks"][k] for r in rs if k in r["checks"]),
                                     sum(k in r["checks"] for r in rs)] for k in rules}}
        src = [r["id_source"] for r in rs if "id_source" in r]
        if src:
            out[name]["id_source"] = {s: src.count(s) for s in ("customer", "tool", "none")}
    return out


def fmt_failure(r: dict) -> str:
    bad = [k for k, v in r["checks"].items() if not v]
    return f"{r['name']}({json.dumps(r['args'], ensure_ascii=False)[:120]}) fails {', '.join(bad)}"
