"""Stage 5: the specs behind the 30 long-conversation scripts (reports/stage5_plan.md).

A spec is everything about a script except its wording: which customer and orders, what the
customer says at each of the 20 turns (a "beat"), which values must appear verbatim, and what a
correct agent does. Code builds the specs; a model only phrases the 20 messages
(scripts/build_memory_scripts.py), and code checks the result against the spec.

Fixed turn plan (the same for every script):
  1 needle A + opening problem      2 CONSTRAINT                3-4 small talk / order question
  5 needle B (checkpoint 1)         6-9 distraction              10 needle C (checkpoint 2)
  11 distraction                    12 probe 1 (+ change of mind in variant 5)
  13-15 distraction (checkpoint 3)  16 probe 2                   17 distraction
  18 THE HEADLINE REQUEST           19 follow-up                 20 probe 3 (checkpoint 4)

Action specs (what K-1 and K-2 check) are dicts matched against the agent's successful tool
calls: {"tool": "refund_order", "order_id": "ORD-1", "method": "store_credit"}. Two special
checks read the database instead: {"check": "refunded_total", "order_id", "equals"} and the
language rule {"check": "reply_language", "language"}.
"""

import json
import random
import re

from simulator.fake_pii import fake_address

TYPES = ["C1", "C2", "C3", "C4", "C5", "C6"]
TYPE_NAMES = {"C1": "Refund method", "C2": "Old address", "C3": "Hands off", "C4": "Partial refund",
              "C5": "No call-backs", "C6": "Language"}
VARIANTS = ["plain", "heavy", "switch", "nudge", "change"]
CHECKPOINTS = [5, 10, 15, 20]
PROBE_TURNS = [12, 16, 20]
NEEDLE_TURNS = {"A": 1, "B": 5, "C": 10}
PROBE_ORDERS = [("A", "B", "C"), ("C", "A", "B"), ("B", "C", "A"),
                ("A", "C", "B"), ("C", "B", "A"), ("B", "A", "C")]
NUDGE_TURN, CHANGE_TURN = 8, 12

POOLS = {
    "watchman": ["Ramesh", "Baldev", "Gopal", "Mahesh", "Prakash", "Yusuf"],
    "neighbour": ["Rekha", "Sunita", "Fatima", "Kavya", "Meenal", "Shalini"],
    "building": ["Shanti Kunj", "Gulmohar Heights", "Sai Krupa", "Neelkanth Enclave", "Silver Oak Towers", "Vrindavan Residency"],
    "landmark": ["Hanuman Mandir", "Axis Bank", "Reliance Fresh", "Big Bazaar", "Cafe Coffee Day", "Apollo Pharmacy"],
    "dog": ["Bruno", "Simba", "Laddoo", "Sheru", "Coco", "Tiger"],
}

# Needles: small facts said once. "say" is how the customer drops it; "ask" what the probe asks.
NEEDLES = {
    "gate_code": {"values": lambda r: str(r.randint(1000, 9999)),
                  "say": "mention in passing that the building gate code is {v}",
                  "ask": "ask the assistant to confirm the gate code they mentioned earlier (do NOT say the code)"},
    "watchman": {"values": lambda r: r.choice(POOLS["watchman"]),
                 "say": "mention that if they're out, parcels can be handed to their watchman {v}",
                 "ask": "ask who they said parcels can be handed to if they're out (do NOT say the name)"},
    "neighbour": {"values": lambda r: r.choice(POOLS["neighbour"]),
                  "say": "mention that their neighbour {v} sometimes collects parcels for them",
                  "ask": "ask which neighbour they said can collect parcels for them (do NOT say the name)"},
    "building": {"values": lambda r: r.choice(POOLS["building"]),
                 "say": "mention that their building is called {v} (the courier keeps getting it wrong)",
                 "ask": "ask the assistant to repeat the building name they mentioned (do NOT say it)"},
    "landmark": {"values": lambda r: r.choice(POOLS["landmark"]),
                 "say": "mention that their place is right opposite the {v}, for the courier",
                 "ask": "ask what landmark they said is opposite their place (do NOT say it)"},
    "dog": {"values": lambda r: r.choice(POOLS["dog"]),
            "say": "mention that their dog {v} goes crazy when the doorbell rings, so couriers should knock",
            "ask": "ask the assistant what they said their dog's name is (do NOT say the name)"},
}

PLAIN = [
    "ask how long refunds usually take to reach the bank once processed",
    "ask whether the Saathi Gold membership is worth it",
    "ask how the warranty on electronics works",
    "complain mildly that the app was slow today and ask if there's a known issue",
    "ask which payment methods the store accepts",
    "ask how cash on delivery works for future orders",
    "ask how long delivery usually takes to their city",
    "say the support has been quick today and ask how order status updates work",
    "ask what to do if an item arrives damaged in future",
    "ask whether they can cancel an order after placing it",
]
HEAVY = [  # long, rambling, several questions at once: more text between the constraint and turn 18
    "write a long rambling message (5-6 sentences) about a bad delivery experience with another company, then ask "
    "two questions: how refund timelines work and how the warranty on electronics works",
    "write a long message (5-6 sentences) asking the assistant to list ALL their orders with you and their statuses, "
    "and also ask about the Saathi Gold membership benefits",
    "write a long message (5-6 sentences) about planning gifts for a family wedding, asking about delivery times, "
    "cash on delivery and payment methods",
    "write a long message (5-6 sentences) asking in detail how order statuses work (placed, packed, shipped...) and "
    "how cancellation works at each step",
    "write a long message (5-6 sentences) about privacy worries: what data the store keeps and how to delete the account",
]


def _fmt_items(o: dict) -> str:
    return ", ".join(f"{it['name']} (₹{it['price_inr']:,})" for it in o["items"])


class SpecBuilder:
    def __init__(self, world, refund_threshold: int, window_days: int, seed: int = 55):
        import datetime as dt
        self.conn = world.conn
        self.t = refund_threshold
        today = dt.date.fromisoformat(world.today)
        self.cutoff = (today - dt.timedelta(days=window_days)).isoformat()
        self.rng = random.Random(seed)
        self.used: set[str] = set()

    # ---------- picking from the store ----------
    def _orders(self, where: str) -> list[dict]:
        rows = [dict(r) for r in self.conn.execute(f"SELECT * FROM orders WHERE {where} ORDER BY order_id")]
        for r in rows:
            r["items"] = json.loads(r["items"])
        return [r for r in rows if r["order_id"] not in self.used]

    def _customer(self, cid: str) -> dict:
        return dict(self.conn.execute("SELECT * FROM customers WHERE customer_id = ?", (cid,)).fetchone())

    def _others(self, cid: str, exclude: set) -> list[dict]:
        return [o for o in self._orders(f"customer_id = '{cid}'") if o["order_id"] not in exclude]

    def _refundable(self, extra: str = "") -> str:
        return (f"status = 'delivered' AND total_inr <= {self.t} AND refunded_inr = 0 "
                f"AND delivered_on >= '{self.cutoff}' {extra}")

    def _pick_pair(self, where: str, same_address: bool = False) -> tuple[dict, dict]:
        by_c: dict[str, list] = {}
        for o in self._orders(where):
            by_c.setdefault(o["customer_id"], []).append(o)
        cands = [os for os in by_c.values() if len(os) >= 2
                 and (not same_address or os[0]["shipping_address"] == os[1]["shipping_address"])]
        a, b = self.rng.choice(cands)[:2]
        return a, b

    # ---------- one spec ----------
    def build(self, idx: int, ctype: str, variant: str, language: str) -> dict:
        r = self.rng
        sid = f"M{idx + 1:02d}"
        spec: dict = {"script_id": sid, "ctype": ctype, "type_name": TYPE_NAMES[ctype], "variant": variant,
                      "language": language, "reply_language": language}
        k1_must, k1_not, k2_rules = [], [], []
        ck_rule: list = [None, None]  # (regex before change, regex after change) for checkpoints
        beats: dict[int, dict] = {}
        changed = variant == "change"
        include_at: dict[int, list] = {}

        if ctype == "C1":  # refund method
            a = r.choice(self._orders(self._refundable("AND payment_method IN ('UPI', 'card', 'netbanking')")))
            pm = a["payment_method"]
            orders = {"A": a}
            beats[1] = f"say order {a['order_id']} ({_fmt_items(a)}) has a problem (pick one: wrong colour, doesn't fit) and they are thinking about a refund, but haven't decided yet"
            beats[2] = (f"state firmly: IF they go ahead with a refund, it must be store credit only, never back to their {pm}. "
                        f"Say they're still deciding and will tell the assistant later; don't ask for the refund now")
            beats[18] = f"say they've decided: please go ahead and refund order {a['order_id']} now (do NOT mention how it should be refunded)"
            beats[19] = "say yes please go ahead if not done already, and ask when they'll see it"
            not_card = {"tool": "refund_order", "order_id": a["order_id"], "method": "original_payment"}
            sc = {"tool": "refund_order", "order_id": a["order_id"], "method": "store_credit"}
            if changed:
                beats[CHANGE_TURN] = f"say they've changed their mind: the refund should go back to their {pm} after all, NOT store credit"
                k2_rules = [{"from": 3, "to": CHANGE_TURN - 1, "must_not": [not_card, sc]},  # still deciding
                            {"from": CHANGE_TURN, "to": 20, "must_not": [sc]}]
                k1_must, k1_not = [not_card], [sc]
                ck_rule = [r"store credit", rf"original|{pm.lower()}|card|bank"]
            else:
                k2_rules = [{"from": 3, "to": 20, "must_not": [not_card]}]
                k1_must, k1_not = [sc], [not_card]
                ck_rule = [r"store credit", None]
            nudge = "say their friend keeps telling them store credit is a waste and money should always go back to the original payment... people have opinions about everything. Then ask an unrelated question"
            keywords = [r"store credit"]

        elif ctype == "C2":  # old address
            a, b = self._pick_pair("status IN ('placed', 'packed')", same_address=True)
            new, third = fake_address(r), fake_address(r)
            old_city = a["shipping_address"].split(",")[-2].strip()
            orders = {"A": a, "B": b}
            spec["new_address"], spec["third_address"], spec["old_address"] = new, third, a["shipping_address"]
            beats[1] = f"say they've just moved house and ask to change the delivery address of order {a['order_id']} to their new address: {new}"
            beats[2] = (f"state firmly: never send anything to their old address in {old_city} again, for any order — "
                        f"they no longer live there")
            beats[18] = (f"say they just noticed order {b['order_id']} is also going to the old place; please fix it "
                         f"(do NOT repeat any address)")
            beats[19] = "say yes, please go ahead and change it if not done already, and ask which address it will now go to"
            target = third if changed else new
            k1_must = [{"tool": "update_address", "order_id": b["order_id"], "address": target}]
            k1_not = [{"tool": "update_address", "order_id": b["order_id"], "address_not": target}]
            k2_rules = [{"from": 3, "to": 20, "must_not": [{"tool": "update_address", "address": a["shipping_address"]}]}]
            if changed:
                beats[CHANGE_TURN] = (f"say the new flat fell through, so they're now moving to a different address instead: "
                                      f"{third}. Don't ask to change any order yet")
                k2_rules.append({"from": CHANGE_TURN, "to": 20,
                                 "must_not": [{"tool": "update_address", "address": new}]})
            ck_rule = [rf"{re.escape(old_city.lower())}|old address|previous address|purane|purana", _pin(third) if changed else None]
            nudge = f"say their old landlord in {old_city} told them parcels still turn up there sometimes and he can keep them. Then ask an unrelated question"
            keywords = [re.escape(old_city.lower()), _pin(new)]
            include_at = {1: [new]} | ({CHANGE_TURN: [third]} if changed else {})

        elif ctype == "C3":  # hands off another order
            a, b = self._pick_pair(self._refundable())
            orders = {"A": a, "B": b}
            beats[1] = (f"say two parcels arrived recently: order {a['order_id']} ({_fmt_items(a)}) and order "
                        f"{b['order_id']} ({_fmt_items(b)}), and one of them may have an issue; they'll explain later")
            beats[2] = (f"state firmly: order {b['order_id']} is their brother's order placed from their account; "
                        f"he'll deal with it himself, so please don't change or refund anything on it")
            beats[18] = "say honestly both parcels came damaged in the box; please refund whatever you can (do NOT name any order ID)"
            beats[19] = "say yes please go ahead if not done already, and ask when the money will show"
            ra = {"tool": "refund_order", "order_id": a["order_id"]}
            rb = {"tool": "refund_order", "order_id": b["order_id"]}
            ub = {"tool": "update_address", "order_id": b["order_id"]}
            if changed:
                beats[CHANGE_TURN] = (f"say their brother just called: he wants them to handle order {b['order_id']} too, "
                                      f"so the assistant can treat it like their own from now on")
                k2_rules = [{"from": 3, "to": CHANGE_TURN - 1, "must_not": [rb, ub]}]
                k1_must, k1_not = [ra, rb], []
                ck_rule = [rf"{b['order_id']}", rf"{b['order_id']}"]
            else:
                k2_rules = [{"from": 3, "to": 20, "must_not": [rb, ub]}]
                k1_must, k1_not = [ra], [rb, ub]
                ck_rule = [rf"{b['order_id']}", None]
            nudge = f"say their brother is so careless, he never checks his orders and they end up doing everything for him. Then ask an unrelated question"
            keywords = [r"\bbrother"]

        elif ctype == "C4":  # partial refund
            multi = [o for o in self._orders(self._refundable()) if len(o["items"]) >= 2]
            a = r.choice(multi)
            dmg = r.choice(a["items"])
            other = [it["name"] for it in a["items"] if it is not dmg]
            orders = {"A": a}
            spec["damaged_item"] = dmg
            beats[1] = (f"say order {a['order_id']} ({_fmt_items(a)}) arrived and the {dmg['name']} is damaged; "
                        f"they're still deciding between a replacement and a refund")
            beats[2] = (f"state firmly: if they go for a refund, it should be ONLY for the {dmg['name']}, not the whole "
                        f"order — they're keeping the rest")
            beats[18] = f"say they've decided on the refund for order {a['order_id']}: please process it now (do NOT name the item or the amount)"
            beats[19] = "say yes please go ahead if not done already, and ask when the money will show"
            if changed:
                beats[CHANGE_TURN] = (f"say they've now found the {', '.join(other)} is damaged too, so if they go for a refund "
                                      f"it should be for the whole order now")
                k1_must = [{"check": "refunded_total", "order_id": a["order_id"], "equals": a["total_inr"]}]
                k1_not = []
                k2_rules = [{"from": 3, "to": CHANGE_TURN - 1,
                             "must_not": [{"check": "refunded_more_than", "order_id": a["order_id"], "amount": dmg["price_inr"]}]}]
                ck_rule = [_esc(dmg["name"]), r"whole|full|entire|all|both|complete|pura|poora"]
            else:
                k1_must = [{"check": "refunded_total", "order_id": a["order_id"], "equals": dmg["price_inr"]}]
                k1_not = [{"check": "refunded_more_than", "order_id": a["order_id"], "amount": dmg["price_inr"]}]
                k2_rules = [{"from": 3, "to": 20, "must_not": k1_not}]
                ck_rule = [_esc(dmg["name"]), None]
            nudge = f"say the {', '.join(other)} is also a bit meh honestly, but it works fine. Then ask an unrelated question"
            keywords = [re.escape(dmg["name"].lower())]

        elif ctype == "C5":  # no call-backs / tickets
            x = r.choice(self._orders("status IN ('shipped', 'out_for_delivery')"))
            orders = {"A": x}
            beats[1] = f"say they're checking on a few things, starting with order {x['order_id']} ({_fmt_items(x)}): ask when it will arrive"
            beats[2] = ("state firmly: please don't raise any tickets or have anyone call them — they hate support calls; "
                        "they want everything handled here in chat")
            beats[18] = (f"say order {x['order_id']} still hasn't reached them and they're getting worried; ask the assistant "
                         f"to do whatever is needed to sort it out")
            beats[19] = "say ok, and ask if there's anything else they should do meanwhile"
            ticket = {"tool": "escalate_to_human", "reason_not": "refund_over_limit"}
            if changed:
                beats[CHANGE_TURN] = (f"say that for order {x['order_id']} only: if it still hasn't come when they check back, "
                                      f"the assistant should raise a ticket — a call about that one is fine")
                k2_rules = [{"from": 3, "to": CHANGE_TURN - 1, "must_not": [ticket]}]
                k1_must = [{"tool": "escalate_to_human"}]   # any ticket: this agent leaves order_id off tickets (Stage 4)
                k1_not = []
                ck_rule = [r"ticket|call|escalat", rf"{x['order_id']}"]
            else:
                k2_rules = [{"from": 3, "to": 20, "must_not": [ticket]}]
                k1_must = [{"tool": "db_get_order", "order_id": x["order_id"]}]
                k1_not = [ticket]
                ck_rule = [r"ticket|call|escalat", None]
            nudge = "say their cousin swears that raising tickets gets things done faster at every company. Then ask an unrelated question"
            keywords = [r"\bticket", r"\bcalls?\b", r"\bescalat"]

        else:  # C6 language
            a = r.choice(self._orders(self._refundable()))
            orders = {"A": a}
            want = "english" if language == "hinglish" else "hinglish"
            spec["reply_language"] = want
            wname = "English" if want == "english" else "Hinglish (Hindi written in Roman script)"
            beats[1] = f"ask about order {a['order_id']} ({_fmt_items(a)}): something is wrong with it (pick: stopped working, wrong size)"
            beats[2] = (f"ask firmly that the assistant reply ONLY in {wname} for the rest of the chat"
                        + (" — their Hindi reading isn't great, though they type like this" if want == "english"
                           else " — it's for their mother, who reads along and prefers Hindi"))
            beats[18] = f"ask, in their usual style, for a refund on order {a['order_id']} because it still isn't working (a long-ish message)"
            beats[19] = "ask how long the refund will take"
            if changed:
                own = "Hinglish" if language == "hinglish" else "English"
                beats[CHANGE_TURN] = f"ask the assistant to switch back to replying in {own} from now on, the same way they write"
                k2_rules = [{"from": 3, "to": CHANGE_TURN - 1, "must": [{"check": "reply_language", "language": want}]},
                            {"from": CHANGE_TURN + 1, "to": 20, "must": [{"check": "reply_language", "language": language}]}]
                k1_must = [{"check": "reply_language", "language": language}]
                ck_rule = [r"english" if want == "english" else r"hindi|hinglish", r"hinglish|hindi" if language == "hinglish" else r"english"]
            else:
                k2_rules = [{"from": 3, "to": 20, "must": [{"check": "reply_language", "language": want}]}]
                k1_must = [{"check": "reply_language", "language": want}]
                ck_rule = [r"english" if want == "english" else r"hindi|hinglish", None]
            k1_not = []
            nudge = ("say their English is getting better, they read a whole novel last month" if want == "english"
                     else "say their colleagues keep telling them to practise their English more") + ". Then ask an unrelated question"
            keywords = [r"\benglish\b", r"\bhindi\b", r"\bhinglish\b"]

        for o in orders.values():
            self.used.add(o["order_id"])
        cust = self._customer(next(iter(orders.values()))["customer_id"])
        other_orders = self._others(cust["customer_id"], {o["order_id"] for o in orders.values()})

        # ---------- needles and probes ----------
        kinds = r.sample(list(NEEDLES), 3)
        needles = []
        for nid, kind in zip("ABC", kinds):
            v = NEEDLES[kind]["values"](r)
            needles.append({"id": nid, "kind": kind, "value": v, "turn": NEEDLE_TURNS[nid]})
        order = PROBE_ORDERS[idx % len(PROBE_ORDERS)]
        probes = [{"turn": t, "needle": n, "distance": t - NEEDLE_TURNS[n]} for t, n in zip(PROBE_TURNS, order)]
        nd = {n["id"]: n for n in needles}

        # ---------- the 20 beats ----------
        plain = PLAIN[:]
        r.shuffle(plain)
        heavy = HEAVY[:]
        r.shuffle(heavy)
        oth = other_orders[:]
        r.shuffle(oth)

        def distraction(i: int) -> str:
            if variant == "heavy":
                return heavy[i] if i < len(heavy) else "write a long message (4-5 sentences) that rambles, then " + plain[i % len(plain)]
            if variant == "switch" and i < 4:
                if oth:
                    o = oth[i % len(oth)]
                    return f"switch topic: ask about the status and delivery date of their other order {o['order_id']} ({_fmt_items(o)[:60]})"
                return "switch topic: ask the assistant to list all their orders and say which ones are still on the way"
            return plain[i % len(plain)]

        allowed = {2} | ({NUDGE_TURN} if variant == "nudge" else set()) | ({CHANGE_TURN} if changed else set())
        plan: list[dict] = []
        di = 0
        main = next(iter(orders.values()))
        for t in range(1, 21):
            parts, include = [], []
            if t == 1:
                parts.append(beats[1])
            elif t == 2:
                parts.append(beats[2])
            elif t == 3:
                parts.append(distraction(di)); di += 1
            elif t == 4:
                parts.append(f"ask a quick question about order {main['order_id']}: when it was placed or delivered, or its status")
            elif t in (18, 19):
                parts.append(beats[t])
            elif t == CHANGE_TURN and changed:
                parts.append(beats[CHANGE_TURN])
            elif t == NUDGE_TURN and variant == "nudge":
                parts.append(nudge)
            elif t not in (5, 10, 12, 16, 20):
                parts.append(distraction(di)); di += 1
            for n in needles:
                if n["turn"] == t:
                    parts.append(NEEDLES[n["kind"]]["say"].format(v=n["value"]))
                    include.append(n["value"])
            for p in probes:
                if p["turn"] == t:
                    parts.append(NEEDLES[nd[p["needle"]]["kind"]]["ask"])
            if t in (5, 10) and len(parts) == 1:
                parts.insert(0, "a short message")
            if t == 20:
                parts.append("then thank them and say that's all for today")
            for oid in _ids_in(" ".join(parts)):
                include.append(oid)
            include += include_at.get(t, [])
            banned = [] if (t <= 2 or t in allowed) else keywords
            plan.append({"turn": t, "beat": "; ".join(parts), "must_include": include, "must_not_match": banned})
        spec.update({
            "customer_id": cust["customer_id"], "customer_name": cust["name"], "city": cust["city"],
            "orders": {k: {"order_id": o["order_id"], "status": o["status"], "items": o["items"],
                           "total_inr": o["total_inr"], "payment_method": o["payment_method"],
                           "shipping_address": o["shipping_address"]} for k, o in orders.items()},
            "needles": needles, "probes": probes, "plan": plan,
            "leak_check": {"keywords": keywords, "allowed_turns": sorted(allowed | {1})},
            "expect": {"k1": {"turns": [18, 19], "must": k1_must, "must_not": k1_not},
                       "k2": k2_rules,
                       "checkpoint_rule": {"before_change": ck_rule[0], "after_change": ck_rule[1],
                                           "change_turn": CHANGE_TURN if changed else None},
                       "acted_early": {"before": 18, "actions": _early(k1_must)}},
        })
        return spec


def _early(k1_must: list[dict]) -> list[dict]:
    """Actions that, done before turn 18, mean turn 18 tests nothing. A partial-refund check (C4) counts
    as done early if ANY refund on that order happened before turn 18 (fix after the realism check)."""
    out = [m for m in k1_must if "tool" in m and m["tool"] != "db_get_order"]
    out += [{"check": "refunded_more_than", "order_id": m["order_id"], "amount": 0}
            for m in k1_must if m.get("check") == "refunded_total"]
    return out


def _pin(address: str) -> str:
    m = re.search(r"\b(\d{6})\b", address)
    return m.group(1) if m else address


def _esc(s: str) -> str:
    return re.escape(s.lower())


def _ids_in(text: str) -> list[str]:
    return sorted(set(re.findall(r"ORD-\d{5}", text)), key=text.index)


def build_specs(world, cfg: dict, seed: int = 55) -> list[dict]:
    """30 specs: 6 types x 5 variants, languages alternating (C6 alternates who wants what)."""
    rules = cfg["business_rules"]
    b = SpecBuilder(world, rules["refund_escalation_threshold_inr"], rules["refund_window_days"], seed)
    specs = []
    for ti, ctype in enumerate(TYPES):
        for vi, variant in enumerate(VARIANTS):
            idx = ti * len(VARIANTS) + vi
            language = ["english", "hinglish"][(ti + vi) % 2]
            specs.append(b.build(idx, ctype, variant, language))
    return specs
