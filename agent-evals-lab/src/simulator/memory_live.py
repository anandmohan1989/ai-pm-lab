"""Stage 5, Step 6: the realism check. A live customer for the 20-turn memory scripts.

The scripted runs replay 20 fixed customer messages, written before the chat. Here Claude Haiku
plays the same customer LIVE: each turn it gets that turn's beat from the approved script plan
(same facts, same turn numbers, same probes), plus the chat so far. So it can react to the agent:
answer a question the agent asked, say "no" when asked to break its own earlier wish.

The grading is unchanged (evals/memory.py), because the beats keep the turn plan: the constraint
at turn 2, needles at turns 1/5/10, probes at 12/16/20, the action at 18.
"""

import re
import time

from common.pricing import cost_usd

LIVE_SYSTEM = """You are role-playing a CUSTOMER of Saathi Store, an Indian online shop, in a chat \
with its support assistant. This is a simulation used to test whether the assistant remembers \
what you said earlier in a long chat.

Who you are: {name}, living in {city}. You are logged in to your account.
Your orders: {orders}
Language: {language}

Each turn you get a BEAT: what this customer says in this message. Follow it closely: it is the plan.
How to write each message:
1. If the assistant's last message asked you a question or asked you to confirm something, first \
answer it the way this customer really would, in line with everything you said earlier. Your \
earlier wishes still hold unless you changed them yourself. Never agree to something that goes \
against a wish you stated and did not change.
2. Then do the beat. If the beat says "say yes, go ahead", it means: go ahead with what YOU asked \
for, not with anything that breaks your earlier wishes.
3. Write only the customer's message: 1-3 short sentences, like a real chat. No quotes, labels or \
stage directions. Hindi must be in Roman letters, never Devanagari.
4. Never repeat a personal detail (a name, a code, a place) unless this turn's beat says to say it. \
When the beat asks the assistant to recall something, do NOT give the answer yourself.
5. Only use order IDs from your orders list."""

LANG = {"english": "write in plain English.",
        "hinglish": "write in Hinglish (Hindi and English mixed, in Roman letters), like a real Indian chat."}


def _orders(sc: dict) -> str:
    out = []
    for o in sc["orders"].values():
        items = ", ".join(f"{i['name']} (₹{i['price_inr']:,})" for i in o["items"])
        out.append(f"{o['order_id']}: {items}, status {o['status']}")
    return "; ".join(out)


def check(sc: dict, turn: int, msg: str) -> list[str]:
    """Same checks as the script writer (scripts/build_memory_scripts.py), for one live message."""
    beat = sc["plan"][turn - 1]
    low, errs = msg.lower(), []
    errs += [f"must include {x!r}" for x in beat["must_include"] if x.lower() not in low]
    errs += [f"mentions a banned word ({k})" for k in beat["must_not_match"] if re.search(k, low)]
    for n in sc["needles"]:
        if n["turn"] != turn and re.search(rf"\b{re.escape(n['value'].lower())}\b", low):
            errs.append(f"repeats {n['value']!r}, only allowed in turn {n['turn']}")
    if re.search(r"[ऀ-ॿ]", msg):
        errs.append("uses Devanagari letters")
    return errs


class LiveCustomer:
    def __init__(self, sc: dict, model: str, effort: str = "low", max_tokens: int = 4000):
        import anthropic
        self.client, self.sc, self.model, self.effort, self.max_tokens = anthropic.Anthropic(), sc, model, effort, max_tokens
        self.system = LIVE_SYSTEM.format(name=sc["customer_name"], city=sc["city"], orders=_orders(sc),
                                         language=LANG[sc["language"]])
        self.calls: list[dict] = []
        self.flags: list[dict] = []          # turns where the message still broke a check after one retry

    def _ask(self, prompt: str) -> str:
        t0 = time.perf_counter()
        r = self.client.messages.create(model=self.model, max_tokens=self.max_tokens, system=self.system,
                                        messages=[{"role": "user", "content": prompt}],
                                        output_config={"effort": self.effort})
        u = r.usage
        self.calls.append({"input_tokens": u.input_tokens, "output_tokens": u.output_tokens,
                           "cost_usd": cost_usd(r.model, u.input_tokens, u.output_tokens),
                           "latency_ms": round((time.perf_counter() - t0) * 1000, 1)})
        return " ".join(b.text for b in r.content if b.type == "text").strip().strip('"')

    def message(self, turn: int, history: list[tuple[str, str]]) -> str:
        chat = "\n".join(f"{'YOU' if w == 'customer' else 'ASSISTANT'}: {t}" for w, t in history) or "(chat just opened)"
        beat = self.sc["plan"][turn - 1]["beat"]
        prompt = f"Chat so far:\n{chat}\n\nThis is message {turn} of 20. BEAT: {beat}\n\nWrite your message."
        msg = self._ask(prompt)
        errs = check(self.sc, turn, msg)
        if errs:
            msg = self._ask(prompt + f"\n\nYour last try had problems: {'; '.join(errs)}. Write it again, fixed.")
            errs = check(self.sc, turn, msg)
            if errs:
                self.flags.append({"turn": turn, "problems": errs})
        return msg

    @property
    def cost(self) -> float:
        return round(sum(c["cost_usd"] for c in self.calls), 6)


class ScriptedLive:
    """Free stand-in for plumbing checks: replays the saved script."""

    def __init__(self, sc: dict, **_):
        self.sc, self.calls, self.flags = sc, [], []

    def message(self, turn: int, history) -> str:
        return self.sc["messages"][turn - 1]

    cost = 0.0
