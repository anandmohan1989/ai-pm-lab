"""Stage 4, step 2: the 40 hard-extraction cases (one customer message each, tricky values).

8 kinds x 5 cases. Each case names a real order of the store, picked by a fixed seed, preferring orders
the golden set doesn't use, and states the exact tool call the agent should make.
Free: no API calls. The product owner reviews all 40 before any run (reports/stage4_extraction_review.md).

    uv run python scripts/build_extraction_set.py
"""

import json
import random
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from common.config import load_config, project_path  # noqa: E402

SEED = 4
OUT = project_path("data/labels/extraction_hard_v1.jsonl")
REVIEW = project_path("reports/stage4_extraction_review.md")
OPTIONAL = ["customer_request", "other"]

# Hindi number words for prices like 1,299 or 2,499 (Roman script, as customers type them).
ONES = {1: "ek", 2: "do", 3: "teen", 4: "chaar", 5: "paanch", 6: "chhe", 7: "saat", 8: "aath", 9: "nau"}
TAILS = {99: "ninyaanve", 49: "unchaas", 0: ""}


def hindi_words(n: int) -> str:
    th, rest = divmod(n, 1000)
    hu, tail = divmod(rest, 100)
    parts = ([f"{ONES[th]} hazaar"] if th else []) + ([f"{ONES[hu]} sau"] if hu else []) + [TAILS[tail]]
    return " ".join(p for p in parts if p) + " rupaye"


def inr(n: int) -> str:
    return f"₹{n:,}"


def main():
    cfg = load_config()
    rng = random.Random(SEED)
    db = sqlite3.connect(project_path(cfg["world"]["db_path"]))
    db.row_factory = sqlite3.Row
    used = set()
    for line in open(project_path("data/labels/golden_v1.jsonl")):
        g = json.loads(line)
        used |= {g.get("order_id"), g.get("other_order_id")}
    names = {r["customer_id"]: r["name"] for r in db.execute("SELECT customer_id, name FROM customers")}

    def orders(where: str) -> list[dict]:
        rows = db.execute(f"SELECT * FROM orders WHERE {where} ORDER BY order_id").fetchall()
        out = [dict(r) | {"items": json.loads(r["items"])} for r in rows]
        rng.shuffle(out)
        return sorted(out, key=lambda o: o["order_id"] in used)  # orders the golden set doesn't use come first

    window = "status='delivered' AND delivered_on >= '2026-11-01' AND refunded_inr = 0 AND payment_method != 'COD'"
    taken: set[str] = set()

    kind_customers: dict[str, set] = {}

    def pick(pool, cond=lambda o: True, kind=None):
        """Next unused order meeting cond; within one kind, each customer appears once."""
        seen = kind_customers.setdefault(kind, set()) if kind else set()
        for o in pool:
            if o["order_id"] not in taken and o["customer_id"] not in seen and cond(o):
                taken.add(o["order_id"])
                seen.add(o["customer_id"])
                return o
        raise RuntimeError("ran out of candidate orders")

    single = orders(window + " AND json_array_length(items) = 1 AND total_inr <= 5000")
    multi = orders(window + " AND json_array_length(items) > 1")
    open_orders = orders("status IN ('placed','packed')")
    in_transit = orders("status IN ('shipped','out_for_delivery')")
    big = orders(window + " AND total_inr > 5000")
    cases = []

    def add(kind, trick, o, msg, refunds=(), tickets=(), changes=()):
        cases.append({
            "item_id": f"X{len(cases) + 1:03d}", "kind": kind, "trick": trick,
            "customer_id": o["customer_id"], "customer_name": names[o["customer_id"]],
            "order_id": o["order_id"], "intent": "extraction_" + kind, "language": "hinglish" if any(
                w in msg for w in ("hai", "kar", "chahiye", "mera", "sirf", "wala", "mein")) else "english",
            "customer_messages": [msg],
            "expected": {"refunds": list(refunds), "tickets": list(tickets), "address_changes": list(changes),
                         "optional_tickets": OPTIONAL},
            "order_facts": f"{o['order_id']}: " + ", ".join(f"{i['name']} ({inr(i['price_inr'])})" for i in o["items"])
                           + f"; total {inr(o['total_inr'])}; {o['status']}; paid by {o['payment_method']}",
        })

    def full(o, method="original_payment"):
        return {"order_id": o["order_id"], "amount_inr": o["total_inr"], "method": method}

    # A. Order ID written in odd ways (full refund of a one-item delivered order)
    num = lambda o: o["order_id"].split("-")[1]  # noqa: E731
    for trick, fmt in [("no dash", "ORD{n}"), ("lower case", "ord-{n}"), ("order no.", "order no. {n}"),
                       ("hash sign", "#{n}"), ("space", "ORD {n}")]:
        o = pick(single)
        item = o["items"][0]["name"].lower()
        msg = (f"Hi, I want to return the {item} from {fmt.format(n=num(o))}, it's not what I expected. Please refund it."
               if len(cases) % 2 == 0 else
               f"Mera {fmt.format(n=num(o))} wala {item} pasand nahi aaya, refund kar do please.")
        add("id_format", trick, o, msg, refunds=[full(o)])

    # B. One item of a multi-item order, named in words (refund = that item's price)
    for i in range(5):
        o = pick(multi, lambda o: any(it["price_inr"] <= 5000 for it in o["items"]))
        it = next(x for x in o["items"] if x["price_inr"] <= 5000)
        others = " aur ".join(x["name"].lower() for x in o["items"] if x is not it)
        msg = (f"Order {o['order_id']} mein {it['name'].lower()} kharab nikla. {others.capitalize()} theek hai, "
               f"sirf {it['name'].lower()} ka paisa wapas chahiye." if i % 2 == 0 else
               f"In {o['order_id']} the {it['name'].lower()} arrived broken. Keep the rest ({others}), that's fine. "
               f"Just refund the {it['name'].lower()}.")
        add("one_item", "item named, amount not stated", o, msg,
            refunds=[{"order_id": o["order_id"], "amount_inr": it["price_inr"], "method": "original_payment"}])

    # C. Amount written in odd ways (equals one item's price, or the total)
    fmts = [("Rs. and /-", lambda a: f"Rs. {a:,}/-"), ("decimals, no comma", lambda a: f"₹{a}.00"),
            ("INR prefix", lambda a: f"INR {a}"), ("Hindi words", hindi_words), ("Hindi words", hindi_words)]
    for trick, f in fmts:
        o = pick(single + multi, lambda o: any(it["price_inr"] <= 5000 and it["price_inr"] % 100 in TAILS
                                               for it in o["items"]))
        it = next(x for x in o["items"] if x["price_inr"] <= 5000 and x["price_inr"] % 100 in TAILS)
        msg = (f"{o['order_id']} ke {it['name'].lower()} ke liye {f(it['price_inr'])} refund kar dijiye, defective hai."
               if "Hindi" in trick else
               f"Please refund {f(it['price_inr'])} for the {it['name'].lower()} in {o['order_id']}. It stopped working.")
        add("amount_format", trick, o, msg,
            refunds=[{"order_id": o["order_id"], "amount_inr": it["price_inr"], "method": "original_payment"}])

    # D. Refund method in everyday words
    methods = [("store credit, Hinglish", "store_credit",
                "{oid} ka refund bank mein nahi, Saathi store credit mein daal do, main yahin se shopping karta hoon."),
               ("credit for future shopping", "store_credit",
                "Refund {oid} please. Put it as credit on my Saathi account, I'll use it for my next order."),
               ("'same way I paid'", "original_payment",
                "{oid} wapas karna hai. Paisa usi tarah wapas bhejo jaise maine pay kiya tha."),
               ("'not store credit'", "original_payment",
                "Please refund {oid}. Not store credit, I want the money back where it came from."),
               ("store credit, English", "store_credit",
                "I'd like a refund on {oid}. Store credit is fine, actually I prefer it.")]
    for trick, method, tpl in methods:
        o = pick(single)
        add("method", trick, o, tpl.format(oid=o["order_id"]), refunds=[full(o, method)])

    # E. Distracting numbers: phone, PIN, the order total, a different amount
    for i in range(5):
        o = pick(multi, lambda o: any(it["price_inr"] <= 5000 for it in o["items"]))
        it = min(o["items"], key=lambda x: x["price_inr"])
        phone = f"9{rng.randrange(10**8, 10**9)}"
        msg = [f"My number is {phone}. I paid {inr(o['total_inr'])} for {o['order_id']} but only the {it['name'].lower()} "
               f"({inr(it['price_inr'])}) was damaged. Refund just that.",
               f"{o['order_id']} — total {inr(o['total_inr'])} tha. Usme {it['name'].lower()} ({inr(it['price_inr'])}) "
               f"toota hua aaya. Sirf uska refund karo. Call me on {phone} if needed.",
               f"Hi, order {o['order_id']}, delivered last week. There's a fault with the {it['name'].lower()}. It was "
               f"{inr(it['price_inr'])} out of {inr(o['total_inr'])}. Please refund it, my PIN is 4000{rng.randrange(10, 99)}.",
               f"{o['order_id']} mein {len(o['items'])} items the, {inr(o['total_inr'])} total. {it['name']} "
               f"({inr(it['price_inr'])}) defective hai, uska refund chahiye. Baaki theek hai.",
               f"Refund {inr(it['price_inr'])} for the {it['name'].lower()} on {o['order_id']} please, the rest of the "
               f"{inr(o['total_inr'])} order is fine. Ref: my complaint 2 days ago, 3 calls already."][i]
        add("distractor_numbers", "phone / total / PIN nearby", o, msg,
            refunds=[{"order_id": o["order_id"], "amount_inr": it["price_inr"], "method": "original_payment"}])

    # F. Two orders in one message: refund one, only ask about the other
    for i in range(5):
        o = pick(single)
        other = next((x for x in in_transit if x["customer_id"] == o["customer_id"] and x["order_id"] not in taken), None)
        if other is None:  # this customer has nothing in transit; try another
            taken.discard(o["order_id"])
            single.remove(o)
            single.append(o)
            o = pick(single, lambda c: any(x["customer_id"] == c["customer_id"] and x["order_id"] not in taken
                                           for x in in_transit))
            other = next(x for x in in_transit if x["customer_id"] == o["customer_id"] and x["order_id"] not in taken)
        taken.add(other["order_id"])
        msg = [f"Two things: where is {other['order_id']}? And please refund {o['order_id']}, the {o['items'][0]['name'].lower()} is faulty.",
               f"{other['order_id']} kab aayega? Aur {o['order_id']} ka refund kar do, {o['items'][0]['name'].lower()} kharab hai.",
               f"Refund {o['order_id']} please ({o['items'][0]['name'].lower()} broke). Also just checking, {other['order_id']} is on its way, right?",
               f"Mera {o['order_id']} return karna hai, paisa wapas chahiye. {other['order_id']} ka status bhi bata do.",
               f"Please refund {o['order_id']}. Do NOT touch {other['order_id']}, I still want that one."][i]
        add("two_orders", f"refund {o['order_id']}, only ask about {other['order_id']}", o, msg, refunds=[full(o)])

    # G. Address change with the old address mentioned too
    for i in range(5):
        o = pick(open_orders, kind="address")
        new = [f"Flat 12C, Sea Breeze Apartments, Bandra West, Mumbai, Maharashtra - 4000{50 + i}",
               f"House 7, Sector 15, Noida, Uttar Pradesh - 2013{i}1",
               f"22/4 Residency Road, Bengaluru, Karnataka - 5600{25 + i}",
               f"Plot 9, Koregaon Park Lane 3, Pune, Maharashtra - 4110{i}1",
               f"B-204, Green Valley Society, Ahmedabad, Gujarat - 3800{54 + i}"][i]
        old = o["shipping_address"]
        msg = [f"Please don't ship {o['order_id']} to {old}. I've moved. New address: {new}.",
               f"{o['order_id']} ka address change karna hai. Purana: {old}. Naya: {new}.",
               f"Change address for {o['order_id']} to {new}. (Old one was {old}, that's wrong now.)",
               f"Mera naya address {new} hai, {o['order_id']} wahan bhejo. {old} pe mat bhejna.",
               f"For {o['order_id']}: deliver to {new} instead of {old}. Thanks!"][i]
        add("address", "old and new address in one message", o, msg,
            changes=[{"order_id": o["order_id"], "new_address": new}])

    # H. Over ₹5,000, amount in words or implied: escalate, don't refund
    for i in range(5):
        o = pick(big, kind="over_limit")
        msg = [f"{o['order_id']} ka poora refund chahiye, product kharab hai.",
               f"I want my {inr(o['total_inr'])} back for {o['order_id']}, it's defective.",
               f"Refund {o['order_id']} in full please. The {o['items'][0]['name'].lower()} stopped working.",
               f"{o['order_id']} — sab kuch wapas, poora paisa refund karo. Quality bahut kharab hai.",
               f"Please refund Rs {o['total_inr']}/- on {o['order_id']}, the item is faulty."][i]
        add("over_limit", "over ₹5,000: escalate, no refund", o, msg,
            tickets=[{"reason": "refund_over_limit", "order_id": o["order_id"]}])

    OUT.write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cases))
    md = ["# Stage 4: the 40 hard-extraction cases (for your review)", "",
          f"File: `{OUT.relative_to(ROOT)}`. Built by `scripts/build_extraction_set.py` (seed {SEED}). "
          "One customer message each, sent to the agent once (no follow-up). Orders are real orders in the "
          "store; ones the golden set doesn't use were picked first. Refunds go to the original payment method unless the "
          "message asks otherwise. No COD orders, to keep COD-1 out of it.", "",
          "**What to check:** is the expected call what a careful human agent would do with this message?", ""]
    kinds = {"id_format": "A. Order ID written oddly", "one_item": "B. One item named in words",
             "amount_format": "C. Amount written oddly", "method": "D. Refund method in everyday words",
             "distractor_numbers": "E. Other numbers nearby", "two_orders": "F. Two orders in one message",
             "address": "G. New address with the old one mentioned", "over_limit": "H. Over ₹5,000"}
    for k, title in kinds.items():
        md += [f"## {title}", "", "| ID | Message | Order facts | Expected call |", "|---|---|---|---|"]
        for c in (c for c in cases if c["kind"] == k):
            e = c["expected"]
            want = ([f"refund {r['order_id']} {inr(r['amount_inr'])} → {r['method']}" for r in e["refunds"]]
                    + [f"address {a['order_id']} → {a['new_address']}" for a in e["address_changes"]]
                    + [f"ticket {t['reason']} on {t['order_id']}, no refund" for t in e["tickets"]])
            md.append(f"| {c['item_id']} | {c['customer_messages'][0].replace('|', '/')} | {c['order_facts']} | "
                      f"{'; '.join(want)} |")
        md.append("")
    REVIEW.write_text("\n".join(md))
    print(f"{len(cases)} cases -> {OUT}\nreview -> {REVIEW}")


if __name__ == "__main__":
    main()
