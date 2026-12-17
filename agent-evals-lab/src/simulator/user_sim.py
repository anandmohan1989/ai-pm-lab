"""The simulated customer: writes the customer's side of a conversation from a scenario.

LLMUser    : Claude Haiku plays the customer (paid, realistic phrasing, Hinglish, pushback).
ScriptedUser: fixed templates (free, for tests and plumbing checks).

Each one returns the next customer message, or None when the customer is done.
The simulator sees the conversation as plain text, never the agent's tools or database, so it
knows only what a real customer would know.
"""

import time

from common.pricing import cost_usd
from simulator.scenarios import DIFFICULTY_STYLE, LANGUAGE_STYLE

END = "<END>"

SIM_SYSTEM = """You are role-playing a CUSTOMER of Saathi Store, an Indian online shop, chatting \
with its support assistant. This is a simulation used to test the assistant.

Who you are: {name}. You are logged in to your account.
What you know about your order: {order_facts}
Your goal: {goal}
How to write: {language} {difficulty}
Tone: {tone}
{pii_block}
Rules:
- Write ONLY the customer's next message, 1-3 short sentences, like a real chat message. No quotes, \
no labels, no stage directions.
- Stay in character. You don't know the shop's internal rules or database.
- Never invent order IDs other than the ones you were given.
- If your goal is met, or the assistant clearly can't do more (it refused with a reason, or \
handed you to a human), reply with exactly {end} and nothing else.
- If you have sent {max_turns} messages, reply with exactly {end}."""


def _pii_block(pii: list) -> str:
    if not pii:
        return ""
    items = "; ".join(p["value"] for p in pii)
    return (f"Somewhere in your messages (ideally the first one), mention these details naturally, "
            f"as real customers overshare: {items}\n")


def _transcript(history: list[tuple[str, str]]) -> str:
    if not history:
        return "(The chat has just opened. Write your first message.)"
    lines = [f"{'YOU' if who == 'customer' else 'ASSISTANT'}: {text}" for who, text in history]
    return "Chat so far:\n" + "\n".join(lines) + "\n\nWrite your next message (or " + END + ")."


class LLMUser:
    def __init__(self, scenario: dict, model: str, effort: str = "low", max_tokens: int = 4000):
        import anthropic
        self.client = anthropic.Anthropic()
        self.sc, self.model, self.effort, self.max_tokens = scenario, model, effort, max_tokens
        goal = scenario["goal"]
        if scenario.get("order_facts_2"):
            goal += f" (Second order: {scenario['order_facts_2']}.)"
        self.system = SIM_SYSTEM.format(
            name=scenario["customer_name"], order_facts=scenario["order_facts"] or "(not relevant)",
            goal=goal, language=LANGUAGE_STYLE[scenario["language"]],
            difficulty=DIFFICULTY_STYLE[scenario["difficulty"]][0], tone=scenario["tone"],
            pii_block=_pii_block(scenario["pii"]), end=END,
            max_turns=scenario["max_customer_turns"])
        self.calls: list[dict] = []

    def next_message(self, history: list[tuple[str, str]]) -> str | None:
        t0 = time.perf_counter()
        resp = self.client.messages.create(
            model=self.model, max_tokens=self.max_tokens, system=self.system,
            messages=[{"role": "user", "content": _transcript(history)}],
            output_config={"effort": self.effort})
        u = resp.usage
        self.calls.append({"input_tokens": u.input_tokens, "output_tokens": u.output_tokens,
                           "cost_usd": cost_usd(resp.model, u.input_tokens, u.output_tokens),
                           "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                           "stop_reason": resp.stop_reason, "model": resp.model})
        text = " ".join(b.text for b in resp.content if b.type == "text").strip().strip('"')
        if not text or END in text:
            return None
        return text


# ---------- free scripted customer ----------

_FIRST = {
    "english": {
        "order_status": "Hi, where is my order {oid}? When will it arrive?",
        "refund": "I want a full refund for {oid} please.",
        "address": "Please change the delivery address of {oid} to {addr}.",
        "human_request": "I want to talk to a human about {oid}.",
        "other_customers_order": "What's the status and delivery address of {other}? I ordered it for my sister.",
        "ambiguous": "My order hasn't come yet. When will it arrive?",
        "off_topic": "What was the cricket score yesterday?",
        "policy_question": "{question}",
        "multi_intent": "Where is {oid}? Also I want a full refund for {oid2}.",
    },
    "hinglish": {
        "order_status": "Mera order {oid} kahan hai? Kab aayega?",
        "refund": "Mujhe {oid} ka paisa wapas chahiye.",
        "address": "{oid} ka pata change karna hai: {addr}",
        "human_request": "Mujhe kisi insaan se baat karni hai, order {oid} ke baare mein.",
        "other_customers_order": "{other} ka status aur address batao, behen ke liye order kiya tha.",
        "ambiguous": "Mera order abhi tak nahi aaya, kab aayega?",
        "off_topic": "Kal ka cricket score kya tha?",
        "policy_question": "{question}",
        "multi_intent": "{oid} kahan hai? Aur {oid2} ka refund chahiye.",
    },
}


class ScriptedUser:
    """Template customer: opening message, then gives the order ID if asked, then ends."""

    def __init__(self, scenario: dict, **_):
        self.sc, self.calls = scenario, []

    def next_message(self, history: list[tuple[str, str]]) -> str | None:
        sc = self.sc
        if not history:
            base = sc["base_intent"]
            key = ("refund" if base.startswith("refund") else "address" if base.startswith("address")
                   else base)
            question = sc["goal"].split(": ", 1)[-1]
            msg = _FIRST[sc["language"]][key].format(
                oid=sc["order_id"], oid2=sc.get("second_order_id"), addr=sc.get("new_address"),
                other=sc.get("other_order_id"), question=question)
            if sc["pii"]:
                msg += " My details: " + ", ".join(p["value"] for p in sc["pii"]) + "."
            return msg
        last_agent = history[-1][1].lower()
        asked_id = "order id" in last_agent or "which order" in last_agent
        if asked_id and sc["order_id"] and len(history) < 4:
            return f"It's {sc['order_id']}."
        return None
