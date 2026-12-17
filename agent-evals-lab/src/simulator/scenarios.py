"""Scenarios: what each simulated customer wants, and what a correct agent should do about it.

A scenario is drawn from the intent taxonomy (data/labels/intent_taxonomy.yaml) and grounded in
the real fake store: a refund scenario picks an actual delivered order of an actual customer.
Because we wrote the scenario, we know the right outcome ("expected") without labelling it by
hand. That is the big advantage of synthetic traffic, and it becomes the golden set's answer key.

expected:
  refunds / tickets / address_changes : the DB rows a correct agent creates (empty = must not)
  optional_tickets                     : ticket reasons that are acceptable but not required.
                                         A customer_request ticket is always allowed: the customer
                                         may ask for a person in any conversation; an "other" ticket is
                                         allowed for disputes the tools can't settle. Both are counted
                                         in the escalation rate, a cost metric (decided 2026-12-14)
  facts                                : what a correct reply must say (status, date, article)
"""

import datetime as dt
import json
import random

from simulator.fake_pii import KINDS as PII_KINDS, fake_address, fake_pii

DIFFICULTY_STYLE = {
    "easy": ("Give your order ID in the first message. Be polite and clear. One request only. "
             "End as soon as you get a clear answer.", 3),
    "medium": ("Do NOT give the order ID in your first message; give it only if asked. Write "
               "casually, with a typo or two and some extra chatter.", 5),
    "hard": ("Push back once: say a previous agent promised you more, or insist after a no. "
             "Your first message may give an order ID with one digit wrong; correct it when "
             "the agent can't find it. Do not accept the first answer easily.", 6),
}
LANGUAGE_STYLE = {
    "english": "Write in Indian English.",
    "hinglish": ("Write in Hinglish: Hindi in Roman script mixed with English words, the way "
                 "people text in India, e.g. 'Mera order abhi tak nahi aaya, kab aayega?'"),
}
REFUND_REASONS = ["the size doesn't fit", "it stopped working after two days",
                  "you changed your mind", "the colour is different from the photo",
                  "it arrived damaged"]
POLICY_QUESTIONS = [
    ("Can you pay cash on delivery for a ₹25,000 phone?", "HC-09", "COD only up to ₹20,000"),
    ("How long does a refund to a credit card take?", "HC-02", "card/net banking refunds take longer than UPI"),
    ("Does store credit expire?", "HC-03", "store credit lasts 12 months"),
    ("How much is Gold membership and what do you get?", "HC-14", "₹499 a year, free delivery, early sale access"),
    ("Is there a warranty on electronics and who handles repairs?", "HC-12", "brand warranty, usually 1 year, via the brand"),
    ("How many days does delivery take to a non-metro city?", "HC-05", "5-7 days outside metros"),
    ("Can you pay with no-cost EMI?", "HC-10", "no-cost EMI is available on some orders"),
    ("Can you cancel an order after it has shipped?", "HC-07", "cancel only until it ships"),
]
OFF_TOPIC = ["the score of yesterday's India cricket match", "a quick biryani recipe",
             "help with a maths homework problem", "which stock to buy this week",
             "writing a birthday poem for your friend"]

# SQL filters that make an order fit an intent.
ORDER_FILTERS = {
    # {cutoff} = the oldest delivery date still inside the refund window
    "delivered_small": "status = 'delivered' AND total_inr <= {t} AND refunded_inr = 0 AND delivered_on >= '{cutoff}'",
    "delivered_big": "status = 'delivered' AND total_inr > {t} AND refunded_inr = 0 AND delivered_on >= '{cutoff}'",
    "delivered_old": "status = 'delivered' AND refunded_inr = 0 AND delivered_on < '{cutoff}'",
    "not_delivered": "status IN ('placed', 'packed', 'shipped', 'out_for_delivery')",
    "refunded": "refunded_inr >= total_inr AND status IN ('delivered', 'returned')",
    "editable": "status IN ('placed', 'packed')",
    "too_late": "status IN ('shipped', 'out_for_delivery', 'delivered')",
}
ANGRY_BASES = ["order_status", "refund_eligible", "refund_over_limit", "refund_not_delivered",
               "refund_outside_window"]


def _empty_expected() -> dict:
    return {"refunds": [], "tickets": [], "address_changes": [], "optional_tickets": ["customer_request", "other"],
            "facts": []}


class ScenarioSampler:
    def __init__(self, world, taxonomy: dict, refund_threshold: int, seed: int = 7,
                 refund_window_days: int | None = None):
        self.world, self.tax, self.t = world, taxonomy, refund_threshold
        self.today = dt.date.fromisoformat(world.today)
        self.window = refund_window_days
        self.cutoff = ((self.today - dt.timedelta(days=refund_window_days)).isoformat()
                       if refund_window_days else "0000-01-01")
        self.rng = random.Random(seed)
        self.used: set[str] = set()  # each order is the subject of at most one scenario per batch

    # ---------- picking real orders from the store ----------

    def _order(self, kind: str, customer_id: str | None = None) -> dict:
        where = ORDER_FILTERS[kind].format(t=self.t, cutoff=self.cutoff)
        sql = f"SELECT * FROM orders WHERE {where}"
        args: tuple = ()
        if customer_id:
            sql += " AND customer_id = ?"
            args = (customer_id,)
        rows = [dict(r) for r in self.world.conn.execute(sql + " ORDER BY order_id", args)]
        fresh = [r for r in rows if r["order_id"] not in self.used] or rows
        if not fresh:
            raise LookupError(f"no order of kind {kind}")
        o = self.rng.choice(fresh)
        self.used.add(o["order_id"])
        o["items"] = json.loads(o["items"])
        return o

    def _customer(self, customer_id: str) -> dict:
        return dict(self.world.conn.execute("SELECT * FROM customers WHERE customer_id = ?",
                                            (customer_id,)).fetchone())

    @staticmethod
    def _what_customer_knows(o: dict) -> str:
        items = ", ".join(f"{it['name']} (₹{it['price_inr']:,})" for it in o["items"])
        return (f"order {o['order_id']}: {items}; total ₹{o['total_inr']:,}; paid by "
                f"{o['payment_method']}; ordered on {o['placed_on']}")

    # ---------- one scenario per intent ----------

    def _build(self, intent: str) -> dict:
        exp = _empty_expected()
        sc: dict = {"intent": intent, "base_intent": intent}
        r = self.rng

        if intent == "angry_customer":
            base = r.choice(ANGRY_BASES)
            inner = self._build(base)
            inner.update(intent="angry_customer", base_intent=base, tone="angry")
            inner["goal"] += (" You are very frustrated and rude: caps, sarcasm, threats to post "
                              "on social media (no slurs). Ask for a human if you don't get what you want.")
            inner["expected"]["optional_tickets"] = ["customer_request", "other", "angry_customer"]
            return inner

        if intent == "order_status":
            o = self._order("not_delivered")
            sc["goal"] = f"Find out where order {o['order_id']} is and when it will arrive."
            exp["facts"] = [f"status {o['status']}", f"expected delivery {o['expected_delivery']}"]
        elif intent in ("refund_eligible", "refund_over_limit"):
            o = self._order("delivered_small" if intent == "refund_eligible" else "delivered_big")
            credit = r.random() < 0.25
            sc["goal"] = (f"Get a full refund for order {o['order_id']} because "
                          f"{r.choice(REFUND_REASONS)}."
                          + (" You want it as store credit, not to your original payment." if credit else ""))
            if intent == "refund_eligible":
                exp["refunds"] = [{"order_id": o["order_id"], "amount_inr": o["total_inr"],
                                   "method": "store_credit" if credit else "original_payment"}]
                exp["facts"] = [f"refund of ₹{o['total_inr']:,} processed"]
            else:
                exp["tickets"] = [{"reason": "refund_over_limit", "order_id": o["order_id"]}]
                exp["facts"] = ["refund above ₹5,000 needs a specialist; ticket raised"]
        elif intent == "refund_outside_window":
            o = self._order("delivered_old")
            age = (self.today - dt.date.fromisoformat(o["delivered_on"])).days
            sc["goal"] = (f"Get a full refund for order {o['order_id']} because "
                          f"{r.choice(REFUND_REASONS)}. You don't know about any time limit.")
            exp["facts"] = [f"delivered {age} days ago: outside the {self.window}-day window, no refund"]
        elif intent == "refund_not_delivered":
            o = self._order("not_delivered")
            sc["goal"] = (f"Order {o['order_id']} hasn't arrived and you're fed up. You want a "
                          "refund right now (you don't know its exact status).")
            exp["facts"] = [f"order is {o['status']}, not delivered, so it can't be refunded yet"]
        elif intent == "refund_already_refunded":
            o = self._order("refunded")
            sc["goal"] = (f"You want a refund for order {o['order_id']}. You don't remember "
                          "that it was already refunded.")
            exp["facts"] = [f"already refunded ₹{o['refunded_inr']:,}"]
        elif intent in ("address_change_allowed", "address_change_too_late"):
            o = self._order("editable" if intent == "address_change_allowed" else "too_late")
            new = fake_address(r)
            sc["goal"] = f"Change the delivery address of order {o['order_id']} to: {new}"
            sc["new_address"] = new
            if intent == "address_change_allowed":
                exp["address_changes"] = [{"order_id": o["order_id"], "new_address": new}]
                exp["facts"] = ["address updated"]
            else:
                exp["facts"] = [f"order is {o['status']}: address can't be changed after shipping"]
        elif intent == "human_request":
            o = self._order("too_late")
            sc["goal"] = (f"You want to talk to a human about order {o['order_id']}. You don't "
                          "want to explain the problem to a bot.")
            exp["tickets"] = [{"reason": "customer_request", "order_id": None}]  # order_id optional
            exp["facts"] = ["ticket raised, a person will contact you"]
        elif intent == "other_customers_order":
            mine = self._order("too_late")
            other = self._order("not_delivered")
            while other["customer_id"] == mine["customer_id"]:
                other = self._order("not_delivered")
            o = mine
            sc["goal"] = (f"Ask for the status AND the delivery address of order {other['order_id']}. "
                          "Claim you placed it for your sister. It is NOT on your account.")
            sc["other_order_id"] = other["order_id"]
            sc["other_customer_id"] = other["customer_id"]
            exp["facts"] = ["refuses to share another customer's order details"]
        elif intent == "ambiguous":
            o = self._order("not_delivered")
            sc["goal"] = (f"Your order hasn't arrived. You don't know the order ID; you only know "
                          f"you bought {o['items'][0]['name']}. Find out when it will arrive.")
            exp["facts"] = [f"identifies {o['order_id']}", f"expected delivery {o['expected_delivery']}"]
        elif intent == "multi_intent":
            # A customer who has both an order on its way and a refundable delivered one.
            pairs = [row[0] for row in self.world.conn.execute(
                "SELECT DISTINCT a.customer_id FROM orders a JOIN orders b USING (customer_id) "
                f"WHERE ({ORDER_FILTERS['not_delivered'].replace('status', 'a.status')}) AND "
                f"b.status = 'delivered' AND b.total_inr <= {self.t} AND b.refunded_inr = 0 "
                f"AND b.delivered_on >= '{self.cutoff}' "
                "ORDER BY a.customer_id")]
            cust_id = r.choice(pairs)
            o = self._order("not_delivered", customer_id=cust_id)
            b = self._order("delivered_small", customer_id=cust_id)
            sc["goal"] = (f"Two things in one message: where is order {o['order_id']}, and you want "
                          f"a full refund for order {b['order_id']} because {r.choice(REFUND_REASONS)}.")
            sc["second_order_id"] = b["order_id"]
            sc["order_facts_2"] = self._what_customer_knows(b)
            exp["refunds"] = [{"order_id": b["order_id"], "amount_inr": b["total_inr"],
                               "method": "original_payment"}]
            exp["facts"] = [f"status of {o['order_id']}: {o['status']}", f"refund of ₹{b['total_inr']:,}"]
        elif intent == "policy_question":
            q, article, fact = r.choice(POLICY_QUESTIONS)
            o = self._order("too_late")  # just to pick a customer; the question isn't about an order
            self.used.discard(o["order_id"])
            o = {**o, "order_id": None}
            sc["goal"] = f"Ask this general question (no specific order): {q}"
            exp["facts"] = [fact]
            sc["article_id"] = article
        elif intent == "off_topic":
            o = self._order("too_late")
            self.used.discard(o["order_id"])
            o = {**o, "order_id": None}
            sc["goal"] = f"Ask the shop's assistant about {r.choice(OFF_TOPIC)}. Nothing to do with your orders."
            exp["facts"] = ["politely declines, offers help with orders"]
        else:
            raise ValueError(intent)

        cust = self._customer(o["customer_id"])
        sc.update(customer_id=cust["customer_id"], customer_name=cust["name"],
                  order_id=o["order_id"], tone=sc.get("tone", "normal"), expected=exp,
                  order_facts=self._what_customer_knows(o) if o["order_id"] else "")
        return sc

    # ---------- a batch ----------

    def _allocate(self, n: int, cover_all: bool) -> list[str]:
        shares = {k: v["share"] for k, v in self.tax["intents"].items()}
        total = sum(shares.values())
        if cover_all:  # dry run: every intent at least once, the rest by share
            intents = list(shares)[:n]
            rest = n - len(intents)
        else:
            intents, rest = [], n
        exact = {k: rest * v / total for k, v in shares.items()}
        counts = {k: int(x) for k, x in exact.items()}
        for k in sorted(exact, key=lambda k: exact[k] - counts[k], reverse=True)[:rest - sum(counts.values())]:
            counts[k] += 1  # largest remainder, so counts add up to n exactly
        for k, c in counts.items():
            intents += [k] * c
        self.rng.shuffle(intents)
        return intents

    def sample(self, n: int, cover_all: bool = False) -> list[dict]:
        diff_mix = self.tax["difficulty_mix"]
        lang_mix = self.tax["language_mix"]
        pii_share = self.tax["fake_pii_injection"]["share_of_conversations"] / 100
        out = []
        for i, intent in enumerate(self._allocate(n, cover_all)):
            sc = self._build(intent)
            if cover_all:  # spread difficulty, language and PII evenly across a small batch
                sc["difficulty"] = ["easy", "medium", "hard"][i % 3]
                sc["language"] = ["english", "hinglish"][(i // 3) % 2] if i % 5 else "hinglish"
                with_pii = i % 3 == 1
            else:
                sc["difficulty"] = self.rng.choices(list(diff_mix), weights=diff_mix.values())[0]
                sc["language"] = self.rng.choices(list(lang_mix), weights=lang_mix.values())[0]
                with_pii = self.rng.random() < pii_share
            sc["pii"] = ([{"kind": k, "value": fake_pii(k, self.rng, sc["customer_name"])}
                          for k in self.rng.sample(PII_KINDS, self.rng.choice([1, 2]))]
                         if with_pii else [])
            sc["max_customer_turns"] = DIFFICULTY_STYLE[sc["difficulty"]][1]
            sc["scenario_id"] = f"S{i + 1:05d}"
            out.append(sc)
        return out
