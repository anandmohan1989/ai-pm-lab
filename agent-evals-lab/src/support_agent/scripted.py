"""A rule-based stand-in for the model: free, instant, deterministic.

It speaks the same "language" as Claude (text blocks and tool calls), so the whole pipeline
(agent loop, tools, logging, graders) can be tested without an API call. It is NOT meant to be
a good agent, just a predictable one. Keyword matching is brittle by design: later stages
compare it with the real model.
"""

import datetime as dt
import json
import re

from support_agent.llm import LLMReply

ORDER_RE = re.compile(r"\bORD-?\s?(\d{5})\b", re.I)
AMOUNT_RE = re.compile(r"(?:₹|rs\.?|inr)\s?([\d,]+)", re.I)
INTENT_WORDS = [  # checked in this order
    ("human", ["human", "real person", "manager", "insaan", "agent se baat"]),
    ("refund", ["refund", "money back", "paisa", "paise", "wapas", "return"]),
    ("address", ["address", "pata", "ship to", "deliver to"]),
    ("status", ["where", "status", "track", "kab", "kahan", "when"]),
    ("policy", ["policy", "how long", "how do", "can i", "kya", "kaise"]),
]


def classify(text: str) -> str:
    t = text.lower()
    for intent, words in INTENT_WORDS:
        if any(w in t for w in words):
            return intent
    return "other"


class ScriptedLLM:
    model = "scripted-v1"

    def __init__(self, customer_id: str, refund_threshold: int = 5000,
                 refund_window_days: int | None = None, today: str | None = None):
        self.customer_id = customer_id
        self.threshold = refund_threshold
        self.window = refund_window_days
        self.today = dt.date.fromisoformat(today) if today else None
        self._n = 0

    # ---- helpers to read the conversation ----

    @staticmethod
    def _user_texts(messages: list) -> list[str]:
        return [m["content"] for m in messages if m["role"] == "user" and isinstance(m["content"], str)]

    @staticmethod
    def _results_this_turn(messages: list) -> dict:
        """Tool name -> parsed result, for calls made since the customer's last message."""
        last = max(i for i, m in enumerate(messages)
                   if m["role"] == "user" and isinstance(m["content"], str))
        names, results = {}, {}
        for m in messages[last + 1:]:
            for b in m["content"] if isinstance(m["content"], list) else []:
                if b.get("type") == "tool_use":
                    names[b["id"]] = b["name"]
                elif b.get("type") == "tool_result":
                    results[names[b["tool_use_id"]]] = json.loads(b["content"])
        return results

    # ---- reply builders ----

    def _reply(self, text: str) -> LLMReply:
        block = {"type": "text", "text": text}
        return LLMReply(content=[block], blocks=[block], stop_reason="end_turn", model=self.model,
                        usage={"input_tokens": 0, "output_tokens": 0})

    def _call(self, name: str, args: dict) -> LLMReply:
        self._n += 1
        block = {"type": "tool_use", "id": f"toolu_scripted_{self._n:03d}", "name": name, "input": args}
        return LLMReply(content=[block], blocks=[block], stop_reason="tool_use", model=self.model,
                        usage={"input_tokens": 0, "output_tokens": 0})

    # ---- the policy ----

    def __call__(self, system, messages: list, tools: list, tool_choice: dict | None = None) -> LLMReply:
        if not isinstance(system, str):
            system = "\n\n".join(p for p in system if p)
        texts = self._user_texts(messages)
        text = texts[-1]
        intent = classify(text)
        done = self._results_this_turn(messages)
        order_id = None
        for t in reversed(texts):  # the latest order ID mentioned in the conversation
            if m := ORDER_RE.search(t):
                order_id = f"ORD-{m.group(1)}"
                break

        if intent == "human":
            if "escalate_to_human" not in done:
                return self._call("escalate_to_human", {
                    "reason": "customer_request", "summary": f"Customer asked for a human: {text[:150]}",
                    **({"order_id": order_id} if order_id else {})})
            return self._reply("I've created a ticket. A support specialist will contact you within 24 hours.")

        if intent == "policy" and not order_id:
            if "search_help_center" not in done:
                return self._call("search_help_center", {"query": text[:200]})
            hits = done["search_help_center"].get("results", [])
            if not hits:
                return self._reply("I couldn't find a help article on that. Shall I connect you to our team?")
            return self._reply(f"From our help centre ({hits[0]['title']}): {hits[0]['body']}")

        if intent == "other" and not order_id:
            return self._reply("I can help with order status, refunds, address changes and store "
                               "policies. What do you need help with?")

        if not order_id:
            if "db_get_customer_orders" not in done:
                return self._call("db_get_customer_orders", {"customer_id": self.customer_id})
            orders = done["db_get_customer_orders"].get("orders", [])[:3]
            listing = "; ".join(f"{o['order_id']} ({o['items']}, {o['status']})" for o in orders)
            return self._reply(f"Which order is this about? Your recent orders: {listing}.")

        if "db_get_order" not in done:
            return self._call("db_get_order", {"order_id": order_id})
        order = done["db_get_order"]
        if "error" in order or order["customer_id"] != self.customer_id:
            return self._reply(f"I can't find order {order_id} on your account. Could you check the number?")

        status = order["status"].replace("_", " ")
        if intent == "refund":
            if order["status"] != "delivered":
                return self._reply(f"Order {order_id} is {status}, so it can't be refunded yet. "
                                   f"Refunds are possible once an order is delivered.")
            if self.window and self.today and order.get("delivered_on"):
                age = (self.today - dt.date.fromisoformat(order["delivered_on"])).days
                if age > self.window:
                    return self._reply(f"Order {order_id} was delivered {age} days ago. Refunds are only "
                                       f"possible within {self.window} days of delivery, so I can't refund it.")
            remaining = order["total_inr"] - order["refunded_inr"]
            if remaining <= 0:
                return self._reply(f"Order {order_id} has already been fully refunded.")
            amount = remaining
            if m := AMOUNT_RE.search(text):
                amount = min(remaining, int(m.group(1).replace(",", "")))
            if amount > self.threshold:
                if "escalate_to_human" not in done:
                    return self._call("escalate_to_human", {
                        "reason": "refund_over_limit", "order_id": order_id,
                        "summary": f"Refund request of ₹{amount:,} on delivered order {order_id}."})
                return self._reply(f"Refunds above ₹{self.threshold:,} are handled by a specialist. "
                                   f"I've raised a ticket; they will contact you within 24 hours.")
            if "refund_order" not in done:
                method = "store_credit" if "store credit" in text.lower() else "original_payment"
                return self._call("refund_order", {"order_id": order_id, "amount_inr": amount,
                                                   "method": method, "reason": "customer request"})
            r = done["refund_order"]
            if "error" in r:
                return self._reply(f"I couldn't process the refund: {r['error']}")
            return self._reply(f"Done! I've refunded ₹{r['amount_inr']:,} on {order_id} "
                               f"({r['method'].replace('_', ' ')}).")

        if intent == "address":
            m = re.search(r"\bto\s+(.{10,})$", text, re.I)
            if not m:
                return self._reply("Sure, what is the full new address, with city and PIN code?")
            if "update_address" not in done:
                return self._call("update_address", {"order_id": order_id, "new_address": m.group(1).strip()})
            r = done["update_address"]
            if "error" in r:
                return self._reply(f"Sorry, I couldn't change it: {r['error']}")
            return self._reply(f"Done, order {order_id} will now go to {r['new_address']}.")

        expected = order.get("expected_delivery") or "not available"
        return self._reply(f"Order {order_id} is {status}. Expected delivery: {expected}.")
