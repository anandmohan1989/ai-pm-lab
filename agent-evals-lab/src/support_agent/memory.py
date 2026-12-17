"""Stage 5: three ways for the agent to keep a long conversation (reports/stage5_plan.md, D3).

full     every earlier message goes to the model on every call (what the agent always did).
summary  the last N turns word for word; everything older is replaced by a running summary that a
         cheap model updates each time a turn falls out of the window.
notes    the last N turns word for word, plus case notes (a fixed form: rules the customer set,
         facts, orders, actions done, promises, what's pending) that a cheap model updates after
         every turn.

Only what the model SEES changes. The session still records every message, so the trajectory and
the graders are the same for all three.

The memory text goes into the system prompt after the fixed prompt (which keeps its cache mark).
Old turns lose their "thinking" blocks when they're replayed in the window: the conversation
before them was rewritten, so they no longer belong to it. The current turn keeps them.
"""

import json
import time

from common.pricing import cost_usd

THINKING = ("thinking", "redacted_thinking")

SUMMARY_SYSTEM = """You keep the running summary of a customer-support chat for Saathi Store's assistant. \
The assistant will see only your summary plus the last few turns of the chat, so anything you leave out is \
forgotten. Update the summary with the turn below and return the whole updated summary.
Keep, word for word where you can:
- every instruction or preference the customer set for this chat, and whether it still applies (if they \
changed it, write the current version and say it replaced the old one)
- every personal detail they shared: names, codes, dates, addresses, landmarks
- every order ID discussed, with its key facts (status, items, amounts)
- every action the assistant took (refunds, address changes, tickets) with amounts, methods and IDs
- every promise the assistant made, and anything still pending
Drop greetings, small talk and general policy explanations. Plain text, at most 250 words."""

NOTES_SYSTEM = """You keep the case notes of a customer-support chat for Saathi Store's assistant. The \
assistant will see only your notes plus the last few turns of the chat, so anything you leave out is \
forgotten. Update the notes with the turn below and return the complete notes.
- customer_rules: instructions or preferences the customer set for this chat, in their words. If a rule is \
changed or cancelled, rewrite it; don't keep both versions.
- customer_facts: personal details they shared (names, codes, dates, landmarks, addresses).
- orders: every order discussed, with status and what has been done on it.
- actions_done: refunds, address changes and tickets, with amounts, methods and IDs.
- promises: what the assistant said it would do.
- pending: what is still open, or "" if nothing."""

NOTES_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["customer_rules", "customer_facts", "orders", "actions_done", "promises", "pending"],
    "properties": {
        "customer_rules": {"type": "array", "items": {"type": "string"}},
        "customer_facts": {"type": "array", "items": {"type": "string"}},
        "orders": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["order_id", "facts"],
            "properties": {"order_id": {"type": "string"}, "facts": {"type": "string"}}}},
        "actions_done": {"type": "array", "items": {"type": "string"}},
        "promises": {"type": "array", "items": {"type": "string"}},
        "pending": {"type": "string"},
    },
}
EMPTY_NOTES = {"customer_rules": [], "customer_facts": [], "orders": [], "actions_done": [], "promises": [],
               "pending": ""}


def turn_text(turn: dict, max_result: int = 500) -> str:
    """One finished turn as plain text, for the memory writer."""
    lines = [f"Turn {turn['turn']}", f"Customer: {turn['user']}"]
    for s in turn["steps"]:
        if s["type"] == "tool":
            res = json.dumps(s.get("result"), ensure_ascii=False)
            res = res if len(res) <= max_result else res[:max_result] + "…"
            lines.append(f"Tool call: {s['name']}({json.dumps(s.get('args'), ensure_ascii=False)})"
                         f" -> {'ERROR ' if s.get('is_error') else ''}{res}")
    lines.append(f"Assistant: {turn.get('reply')}")
    return "\n".join(lines)


def _strip_thinking(msg: dict) -> dict:
    c = msg["content"]
    if msg["role"] != "assistant" or isinstance(c, str):
        return msg
    kept = [b for b in c if (b.get("type") if isinstance(b, dict) else getattr(b, "type", None)) not in THINKING]
    return {"role": "assistant", "content": kept}


class Writer:
    """The cheap model that writes the summary or the notes. `provider: scripted` = a free stand-in
    that just appends the turn text (for tests)."""

    def __init__(self, cfg: dict):
        m = cfg.get("memory", {})
        self.provider = cfg["agent"]["provider"]
        self.model = m.get("writer_model", "claude-haiku-5-5")
        self.effort = m.get("writer_effort", "low")
        if self.provider == "anthropic":
            import anthropic
            self.client = anthropic.Anthropic()

    def __call__(self, system: str, user: str, schema: dict | None = None) -> tuple[str, dict]:
        if self.provider != "anthropic":
            text = json.dumps({**EMPTY_NOTES, "customer_facts": [user[-300:]]}) if schema else user[-1500:]
            return text, {"cost_usd": 0.0, "input_tokens": 0, "output_tokens": 0, "latency_ms": 0}
        oc = {"effort": self.effort}
        if schema:
            oc["format"] = {"type": "json_schema", "schema": schema}
        t0 = time.perf_counter()
        r = self.client.messages.create(model=self.model, max_tokens=8000, system=system, output_config=oc,
                                        messages=[{"role": "user", "content": user}])
        text = "".join(b.text for b in r.content if b.type == "text").strip()
        u = r.usage
        return text, {"cost_usd": cost_usd(r.model, u.input_tokens, u.output_tokens),
                      "input_tokens": u.input_tokens, "output_tokens": u.output_tokens,
                      "latency_ms": round((time.perf_counter() - t0) * 1000)}


class FullHistory:
    name = "full"

    def view(self, session, extra_user: str | None = None) -> tuple[list, list]:
        msgs = session.messages + ([{"role": "user", "content": extra_user}] if extra_user else [])
        return [session.system], msgs

    def after_turn(self, session) -> None:
        pass

    def record(self) -> dict:
        return {"strategy": self.name, "log": []}


class _Windowed:
    """Shared by summary and notes: the window of recent turns plus a memory text."""
    name = "?"

    def __init__(self, cfg: dict, writer=None):
        self.window = cfg.get("memory", {}).get("window_turns", 4)
        self.writer = writer or Writer(cfg)
        self.log: list[dict] = []        # one row per writer call: turn, text after, cost
        self.memory_text = ""

    def header(self) -> str:
        raise NotImplementedError

    def view(self, session, extra_user: str | None = None) -> tuple[list, list]:
        starts = session.turn_starts
        if extra_user is None:      # inside a turn: the current turn is the last one started
            cur_no, cur_start = len(starts), starts[-1]
        else:                       # a side question asked as if it were the next turn
            cur_no, cur_start = len(starts) + 1, len(session.messages)
        first = max(1, cur_no - self.window)
        start = starts[first - 1] if starts else 0
        older = [_strip_thinking(m) for m in session.messages[start:cur_start]]
        msgs = older + session.messages[cur_start:]
        if extra_user is not None:
            msgs = msgs + [{"role": "user", "content": extra_user}]
        system = [session.system]
        if first > 1 and self.memory_text:
            system.append(self.header() + "\n" + self.memory_text)
        return system, msgs

    def record(self) -> dict:
        return {"strategy": self.name, "window_turns": self.window, "log": self.log}


class RollingSummary(_Windowed):
    name = "summary"

    def header(self) -> str:
        return ("## Earlier in this conversation\nThe chat with this customer started before the messages you "
                "can see. This is the support system's summary of those earlier turns. Treat it as part of the "
                "conversation: the customer's instructions in it still apply.\n")

    def after_turn(self, session) -> None:
        n = len(session.turns)
        drop = n - self.window          # the turn that leaves the window before the next call (turn n+1 sees n-3..n)
        if drop < 1:
            return
        user = f"Current summary:\n{self.memory_text or '(empty: this is the first turn to add)'}\n\n" \
               f"Turn to add:\n{turn_text(session.turns[drop - 1])}"
        text, usage = self.writer(SUMMARY_SYSTEM, user)
        self.memory_text = text
        self.log.append({"after_turn": n, "folded_turn": drop, "text": text, **usage})


class StructuredNotes(_Windowed):
    name = "notes"

    def __init__(self, cfg: dict, writer=None):
        super().__init__(cfg, writer)
        self.notes = dict(EMPTY_NOTES)

    def header(self) -> str:
        return ("## Case notes\nThe chat with this customer started before the messages you can see. These are "
                "the support system's case notes for the whole conversation so far. Treat them as part of the "
                "conversation: the customer's rules in them still apply.\n")

    def after_turn(self, session) -> None:
        n = len(session.turns)
        user = f"Current notes (JSON):\n{json.dumps(self.notes, ensure_ascii=False)}\n\n" \
               f"Turn to add:\n{turn_text(session.turns[-1])}"
        text, usage = self.writer(NOTES_SYSTEM, user, schema=NOTES_SCHEMA)
        try:
            self.notes = json.loads(text)
        except json.JSONDecodeError:
            usage["error"] = "unreadable notes; kept the previous ones"
        self.memory_text = json.dumps(self.notes, ensure_ascii=False, indent=1)
        self.log.append({"after_turn": n, "text": self.memory_text, **usage})


def make_memory(cfg: dict, strategy: str | None = None, writer=None):
    s = strategy or cfg.get("memory", {}).get("strategy", "full")
    if s == "full":
        return FullHistory()
    if s == "summary":
        return RollingSummary(cfg, writer)
    if s == "notes":
        return StructuredNotes(cfg, writer)
    raise ValueError(f"Unknown memory strategy {s!r}")
