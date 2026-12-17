"""PII scrubbing, pass 2: people's names, found by an LLM (Claude Haiku).

Regular expressions can't recognise names ("Riya", "Harpreet ji", "meri behen Kavya"), so a
model reads each conversation (already regex-scrubbed) and lists the people's names in it.
Every occurrence of those names is then replaced with [NAME]. The model only finds names; the
replacing is plain code, so the model can't rewrite or drop anything else.
"""

import json
import re
import time

from common.pricing import cost_usd

SYSTEM = """You find people's names in customer-support chat logs from an Indian online store, \
so they can be removed for privacy. The chats are in English or Hinglish.

List every PERSON's name that appears in the chat, exactly as written (first names, surnames, \
full names, nicknames), e.g. "Riya", "Harpreet Singh", "Kavya". Include names of family or \
friends the customer mentions.
Do NOT list: the store or brand ("Saathi", "Saathi Store"), cities, states, streets, products, \
honorifics on their own ("ji", "sir", "bhai"), tags in brackets like [EMAIL], or order IDs."""

SCHEMA = {
    "type": "object",
    "properties": {"names": {"type": "array", "items": {"type": "string"}}},
    "required": ["names"],
    "additionalProperties": False,
}
NOT_NAMES = {"saathi", "saathi store", "store", "ji", "sir", "madam", "bhai", "didi", "team"}


def _places() -> set[str]:
    """City and street names of the fake world: the model sometimes lists "Pune" as a person."""
    from mock_world.build import CITIES, STREETS
    from simulator.fake_pii import _CITIES, _STREETS
    words = {c[0] for c in CITIES} | {c[0] for c in _CITIES} | set(STREETS) | set(_STREETS)
    return {w.lower() for w in words}


NOT_NAMES |= _places()


def chat_text(conv: dict) -> str:
    return "\n".join(f"{'CUSTOMER' if t['role'] == 'customer' else 'AGENT'}: {t['text']}"
                     for t in conv["transcript"])


class NameFinder:
    def __init__(self, model: str, effort: str = "low"):
        import anthropic
        self.client = anthropic.Anthropic()
        self.model, self.effort = model, effort

    def __call__(self, conv: dict) -> dict:
        t0 = time.perf_counter()
        resp = self.client.messages.create(
            model=self.model, max_tokens=2000, system=SYSTEM,
            messages=[{"role": "user", "content": chat_text(conv)}],
            output_config={"effort": self.effort, "format": {"type": "json_schema", "schema": SCHEMA}})
        text = next((b.text for b in resp.content if b.type == "text"), '{"names": []}')
        names = json.loads(text)["names"] if resp.stop_reason == "end_turn" else []
        u = resp.usage
        return {"conversation_id": conv["conversation_id"], "names": names,
                "stop_reason": resp.stop_reason, "input_tokens": u.input_tokens,
                "output_tokens": u.output_tokens,
                "cost_usd": cost_usd(resp.model, u.input_tokens, u.output_tokens),
                "latency_ms": round((time.perf_counter() - t0) * 1000)}


def name_pattern(names: list[str]) -> re.Pattern | None:
    """One regex for all names, longest first, so "Riya Verma" is replaced before "Riya"."""
    parts = set()
    for n in names:
        n = n.strip()
        if len(n) < 2 or n.lower() in NOT_NAMES or n.startswith("["):
            continue
        parts.add(n)
        parts.update(w for w in n.split() if len(w) >= 3 and w.lower() not in NOT_NAMES)
    if not parts:
        return None
    alts = "|".join(re.escape(p) for p in sorted(parts, key=len, reverse=True))
    return re.compile(rf"\b(?:{alts})\b", re.I)


def apply_names(conv: dict, names: list[str]) -> dict:
    pat = name_pattern(names)
    if pat is None:
        return conv
    sub = lambda s: pat.sub("[NAME]", s or "")  # noqa: E731
    out = dict(conv)
    out["transcript"] = [{**t, "text": sub(t["text"])} for t in conv["transcript"]]
    traj = dict(conv["trajectory"])
    traj["turns"] = [{**t, "user": sub(t["user"]), "reply": sub(t["reply"])} for t in traj["turns"]]
    out["trajectory"] = traj
    return out
