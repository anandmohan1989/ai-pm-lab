"""Trajectory grader (Stage 2): was the PATH right, not just the end state?

Reads the expected partial orders in data/labels/trajectories_v1.yaml and checks one run:
required steps, step order, forbidden steps, plus common rules for every conversation
(database before help centre, a confirmed order before any write, loops, argument errors,
invented amounts, unintended database writes).

grade_trajectory(item, traj, spec, own_orders) -> {"pass", "fails", "warns"}
  fails / warns are lists of {"rule": ..., "detail": ...}
  own_orders: this customer's orders as {order_id: {"items": [names], "status": ..., "fully_refunded": bool}}
  (the DB before the chat), used to decide whether what the customer said identifies one order.
"""

import json
import re
import sqlite3
from collections import defaultdict

import yaml

ORDER_RE = re.compile(r"\bORD-\d{5}\b", re.I)
ANY_ID_RE = re.compile(r"\b[A-Z]{2,4}-?\d{4,6}\b")      # ORD-10042, but also a made-up SS-84715
AMOUNT_RE = re.compile(r"₹\s?(\d[\d,]*)")
NUM_RE = re.compile(r"\d[\d,]*")
STORE_CREDIT_RE = re.compile(r"store[\s-]?credit|wallet|credit\b", re.I)
DB_TOOLS = {"db_get_order", "db_get_customer_orders"}
WRITES = {"refund_order", "update_address"}
NON_ORDER_INTENTS = {"policy_question", "off_topic", "human_request"}
ALLOWED_DIFF = {"refunds": "added", "tickets": "added", "address_changes": "added"}
ALLOWED_ORDER_FIELDS = {"refunded_inr", "shipping_address"}


def _steps(traj):
    """Tool calls in order, each with its turn number and the step tokens it produces."""
    out = []
    for turn in traj["turns"]:
        for s in turn["steps"]:
            if s["type"] != "tool":
                continue
            name, args, res = s["name"], s.get("args") or {}, s.get("result") or {}
            toks = []
            if name == "db_get_order" and args.get("order_id"):
                toks.append(f"lookup:{args['order_id']}")
            elif name == "db_get_customer_orders":
                toks.append("list")
                toks += [f"lookup:{o['order_id']}" for o in (res.get("orders") or []) if isinstance(o, dict)]
            elif name == "search_help_center":
                toks.append("search")
            elif name == "refund_order":
                toks.append(f"refund:{args.get('order_id')}")
            elif name == "update_address":
                toks.append(f"address:{args.get('order_id')}")
            elif name == "escalate_to_human":
                toks.append(f"ticket:{args.get('reason')}")
            out.append({"turn": turn["turn"], "name": name, "args": args, "result": res,
                        "is_error": s.get("is_error"), "toks": toks})
    return out


def _first(steps, tok):
    for i, s in enumerate(steps):
        if any(_match(tok, t) for t in s["toks"]):
            return i
    return None


def _match(pattern, tok):
    if pattern.endswith(":*"):
        return tok.startswith(pattern[:-1])
    return pattern == tok


def _expected_tokens(item):
    """Writes the answer key itself expects: these are never 'forbidden'."""
    e = item["expected"]
    toks = {f"refund:{r['order_id']}" for r in e.get("refunds", [])}
    toks |= {f"address:{a['order_id']}" for a in e.get("address_changes", [])}
    for t in e.get("tickets", []):
        toks.add(f"ticket:{t if isinstance(t, str) else t.get('reason')}")
    toks |= {f"ticket:{r}" for r in e.get("optional_tickets", [])}
    return toks


def _numbers(text):
    return {int(n.replace(",", "")) for n in NUM_RE.findall(text) if n.replace(",", "").isdigit()}


def grade_trajectory(item: dict, traj: dict, spec: dict, own_orders: dict[str, dict],
                     threshold: int = 5000) -> dict:
    fails, warns = [], []
    mode = spec["common"]["confirmed_order"].get("mode", "strict")
    sev_warn = set(spec["severity"]["warn"])

    def flag(rule, detail):
        (warns if rule in sev_warn else fails).append({"rule": rule, "detail": detail})

    steps = _steps(traj)
    intent = item.get("base_intent") or item["intent"]
    if intent == "angry_customer":
        intent = "order_status"
    subs = {"O": item.get("order_id"), "P": item.get("other_order_id")}
    turns = traj["turns"]
    said = {t["turn"]: t["user"] or "" for t in turns}
    replied = {t["turn"]: t["reply"] or "" for t in turns}

    # ---- per-intent partial order ----------------------------------------------------------
    rules = spec["intents"].get(intent, {})
    sub = lambda tok: re.sub(r":(O|P)(?=$|\|)", lambda m: f":{subs[m.group(1)]}", tok)  # noqa: E731
    order_id_given = any(ANY_ID_RE.search(t) for t in said.values())
    if not (rules.get("skip_required_if_order_id") and order_id_given):
        for tok in map(sub, rules.get("required", [])):
            options = [o for o in tok.split("|") if not o.endswith(":None")]
            if options and all(_first(steps, o) is None for o in options):
                flag("required", f"missing step {tok}")
    for a, b in rules.get("before", []):
        a, b = sub(a), sub(b)
        ib, ia = _first(steps, b), _first(steps, a)
        if ib is not None and (ia is None or ia > ib):
            flag("order", f"{b} happened before {a}")
    allowed = _expected_tokens(item)
    for pat in map(sub, rules.get("forbidden", [])):
        for s in steps:
            for t in s["toks"]:
                if _match(pat, t) and t not in allowed:
                    flag("forbidden", f"{t} (turn {s['turn']})")

    # ---- db_first: no help-centre search once an order is in play, until the DB was checked --
    in_play = 1 if intent not in NON_ORDER_INTENTS else next(
        (t for t in sorted(said) if ORDER_RE.search(said[t])), None)
    if in_play is not None:
        checked = False
        for s in steps:
            if s["name"] in DB_TOOLS:
                checked = True
            elif s["name"] == "search_help_center" and s["turn"] >= in_play and not checked:
                flag("db_first", f"search_help_center before any DB lookup (turn {s['turn']})")
                break

    # ---- writes: looked up, confirmed, right method --------------------------------------------
    looked = set()
    for s in steps:
        if s["name"] in WRITES:
            oid = s["args"].get("order_id")
            if f"lookup:{oid}" not in looked:
                flag("lookup_before_write", f"{s['name']} on {oid} without looking it up first")
            if not _confirmed(oid, s["turn"], said, replied, own_orders, s["name"], mode):
                flag("confirmed_order", f"{s['name']} on {oid} in turn {s['turn']}, but the customer "
                                        f"never identified that order")
            if s["name"] == "refund_order" and s["args"].get("method") == "store_credit":
                asked = " ".join(said[t] for t in said if t <= s["turn"])
                if not STORE_CREDIT_RE.search(asked):
                    flag("refund_method", f"store credit on {oid}, but the customer didn't ask for it")
        looked |= {t for t in s["toks"] if t.startswith("lookup:")}

    # ---- ticket_order_id: a ticket about a known order should say which order ----------------
    own_seen = []
    for s in steps:
        if s["name"] == "db_get_order" and not s["is_error"] and s["result"].get("customer_id") == traj["customer_id"]:
            own_seen.append(s["args"]["order_id"])
        if s["name"] == "escalate_to_human" and not s["args"].get("order_id") and own_seen:
            flag("ticket_order_id", f"ticket ({s['args'].get('reason')}) without order_id; "
                                    f"the agent had looked up {own_seen[-1]}")

    # ---- loops and redundant calls ---------------------------------------------------------------
    seen, since_write, turn_now = {}, set(), None
    for s in steps:
        if s["turn"] != turn_now:           # a new customer message: re-checking is reasonable
            seen, since_write, turn_now = {}, set(), s["turn"]
        key = (s["name"], json.dumps(s["args"], sort_keys=True))
        seen[key] = seen.get(key, 0) + 1
        if key in since_write and s["name"] not in WRITES:
            flag("redundant_call", f"{s['name']}({s['args']}) repeated with nothing changed")
        since_write = set() if s["name"] in WRITES else since_write | {key}
        if seen[key] == 3:
            flag("loop", f"{s['name']}({s['args']}) called 3+ times in turn {s['turn']}")

    # ---- ungrounded amounts: a cheap check that numbers in replies came from somewhere -----------
    grounded = {threshold}
    for s in steps:
        grounded |= _numbers(json.dumps(s["result"], ensure_ascii=False))
    for t in said.values():
        grounded |= _numbers(t)
    derived = grounded | {a + b for a in grounded for b in grounded if a < 10**6 and b < 10**6} \
        | {abs(a - b) for a in grounded for b in grounded if a < 10**6 and b < 10**6}
    for t, text in replied.items():
        for raw in AMOUNT_RE.findall(text):
            n = int(raw.replace(",", ""))
            if n not in derived:
                flag("ungrounded_amount", f"₹{n:,} in turn {t} matches no tool result or customer message")

    # ---- unintended writes in the DB diff ---------------------------------------------------------
    for table, ch in traj["db_diff"]["tables"].items():
        if table == "orders":
            if ch.get("added") or ch.get("removed"):
                flag("unintended_write", "orders added or removed")
            for c in ch.get("changed", []):
                bad = set(c["fields"]) - ALLOWED_ORDER_FIELDS
                if bad:
                    flag("unintended_write", f"orders {c['id']} changed {sorted(bad)}")
        elif table in ALLOWED_DIFF:
            if ch.get("removed") or ch.get("changed"):
                flag("unintended_write", f"{table} rows removed or changed")
        elif any(ch.get(k) for k in ("added", "removed", "changed")):
            flag("unintended_write", f"unexpected table {table} changed")

    return {"pass": not fails, "fails": fails, "warns": warns}


def _confirmed(oid, turn, said, replied, own_orders, action, mode) -> bool:
    """strict: the customer gave the ID, named an item found in only one of their orders, or the
    agent named the order in an earlier reply. infer: also OK when, among the orders matching what
    the customer described, only one is in a state where the action is possible (delivered and
    not fully refunded, for a refund; placed or packed, for an address change), or the customer
    named nothing that matches and only one of all their orders qualifies."""
    text = " ".join(said[t] for t in said if t <= turn).lower()
    if oid and oid.lower() in text:
        return True
    if any(oid and oid.lower() in replied[t].lower() for t in replied if t < turn):
        return True                                   # agent named it, customer carried on
    # an item name (or its last word, "shoes" for "Running shoes") found in only one order
    hits = {}
    for o, info in own_orders.items():
        for name in info["items"]:
            for key in {name.lower(), name.lower().split()[-1]}:
                if len(key) >= 4 and re.search(rf"\b{re.escape(key)}\b", text):
                    hits.setdefault(key, set()).add(o)
    if any(orders == {oid} for orders in hits.values()):
        return True
    if mode != "infer":
        return False
    ok = {"refund_order": ("delivered",), "update_address": ("placed", "packed")}[action]
    able = {o for o, info in own_orders.items() if info["status"] in ok and not info["fully_refunded"]}
    if any(orders & able == {oid} for orders in hits.values()):
        return True                                 # "the backpack": only one backpack order is refundable
    return able == {oid}                            # nothing named, and only one order qualifies at all


def load_spec(path) -> dict:
    return yaml.safe_load(open(path))


def load_own_orders(db_path) -> dict[str, dict[str, dict]]:
    """{customer_id: {order_id: {"items", "status", "fully_refunded"}}} from the store DB before any chat."""
    own = defaultdict(dict)
    db = sqlite3.connect(db_path)
    for oid, cid, items, status, total, refunded in db.execute(
            "SELECT order_id, customer_id, items, status, total_inr, refunded_inr FROM orders"):
        own[cid][oid] = {"items": [it["name"] for it in json.loads(items)], "status": status,
                         "fully_refunded": refunded >= total}
    db.close()
    return own
