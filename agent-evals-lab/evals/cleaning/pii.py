"""PII scrubbing, pass 1: regular expressions (free, fast, local).

Patterns catch PII with a fixed shape: phone numbers, emails, UPI IDs, PAN, card digits, PIN
codes. They can't catch PII without a shape: names, or an address written in free words.
That gap is measured (catch_report) and is what the second pass (NER or an LLM) is for.

Each match is replaced with a tag like [PHONE], so the conversation still reads naturally and
graders can still see that a phone number was given.
"""

import re

# Order matters: emails before UPI IDs (both have @), long digit runs before short ones.
PATTERNS = [
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")),
    ("UPI", re.compile(r"\b[\w.-]{2,}@[a-z]{2,}\b", re.I)),
    ("PHONE", re.compile(r"(?:\+91[\s-]?|\b0)?\b[6-9]\d{4}[\s-]?\d{5}\b")),
    ("AADHAAR", re.compile(r"\b\d{4}\s\d{4}\s\d{4}\b")),
    ("CARD", re.compile(r"\b(?:\d{4}[\s-]?){3}\d{4}\b")),
    ("PAN", re.compile(r"\b[A-Z]{3}P[A-Z]\d{4}[A-Z]\b|\b[A-Z]{5}\d{4}[A-Z]\b", re.I)),
    # "Flat 12B, MG Road, Pune, Maharashtra 411001" / "175, Park Avenue, Kolkata, West Bengal - 700159"
    ("ADDRESS", re.compile(
        r"\b(?i:flat|house|h\.?\s?no\.?|plot|room)\s*[\w/-]+,?[^\n]{0,90}?\b[1-9]\d{5}\b"
        # "175, Park Avenue, ..." style: capitalised words, and not the tail of an amount (₹5,798, paid)
        r"|(?<![₹\d,])\b\d{1,4},\s+[A-Z][\w.'-]*(?: [A-Z][\w.'-]*)*,(?:\s+[A-Z][\w.'-]*(?: [A-Z][\w.'-]*)*,?)+\s*-?\s*[1-9]\d{5}\b")),
    # a repeated address without its PIN code: "Flat 16B, Linking Road" / "Flat 23D MG Road wala"
    ("ADDRESS", re.compile(r"\b(?i:flat|house|h\.?\s?no\.?|plot|room)\s*\d+[A-Za-z]?\b,?(?:\s+[A-Z][\w.'-]*){1,3}")),
    # the store's own format without its PIN, e.g. quoted by the agent: "10, Sector 12, Jaipur"
    # (house number, capitalised street, capitalised city; not the tail of an amount like ₹5,798)
    ("ADDRESS", re.compile(r"(?<![₹\d,.])\b\d{1,4},\s+[A-Z][\w.'-]*(?: [A-Z0-9][\w.'-]*)*,\s+[A-Z][a-z][\w.'-]*")),
    # last 4 card digits only when the words around them say so
    ("CARD_LAST4", re.compile(
        r"(?<=\b(?:ending)\s)\d{4}\b|(?<=\bending in\s)\d{4}\b|(?<=\blast 4 digits\s)\d{4}\b"
        r"|(?<=\blast four digits\s)\d{4}\b|(?<=\bcard\s)\d{4}\b"
        r"|\b\d{4}(?=\s+(?:ending|last digits)\b)", re.I)),  # Hinglish order: "0463 ending hai"
    ("PIN", re.compile(r"\b[1-9]\d{5}\b")),
]


def scrub(text: str, keep=None) -> tuple[str, list[dict]]:
    """Returns the scrubbed text and what was found.
    keep(kind, value) -> True leaves that match in place: for test data that only looks like PII,
    e.g. the new delivery address in an address-change test, which the agent needs to do the task.
    Kept matches are shielded, so a later pattern (PIN) can't scrub part of them."""
    found, shielded = [], []
    for kind, pat in PATTERNS:
        def repl(m, kind=kind):
            if keep and keep(kind, m.group(0)):
                shielded.append(m.group(0))
                return f"\u27e6{len(shielded) - 1}\u27e7"   # ⟦n⟧: no pattern matches it
            found.append({"kind": kind, "value": m.group(0)})
            return f"[{kind}]"
        text = pat.sub(repl, text)
    for i, value in enumerate(shielded):
        text = text.replace(f"\u27e6{i}\u27e7", value)
    return text, found


def scrub_conversation(conv: dict) -> tuple[dict, list[dict]]:
    """Scrub every message (customer and agent) and the text inside the trajectory turns."""
    out = dict(conv)
    findings = []
    transcript = []
    for turn in conv["transcript"]:
        clean, f = scrub(turn["text"])
        findings += [{**x, "role": turn["role"]} for x in f]
        transcript.append({**turn, "text": clean})
    out["transcript"] = transcript
    # The trajectory repeats the same messages; scrub those copies too, without counting twice.
    traj = dict(conv["trajectory"])
    traj["turns"] = [{**t, "user": scrub(t["user"])[0], "reply": scrub(t["reply"] or "")[0]}
                     for t in traj["turns"]]
    out["trajectory"] = traj
    return out, findings


# ---------- measuring the scrubber against the planted PII ----------

def _digits(s: str) -> str:
    return re.sub(r"\D", "", s)


def leaked(value: str, kind: str, text: str) -> bool:
    """Is a planted value still readable in the scrubbed text?"""
    low = text.lower()
    if kind in ("phone", "card_last4"):
        core = _digits(value)[-10:] if kind == "phone" else _digits(value)
        return core in _digits(text) if kind == "phone" else bool(re.search(rf"\b{core}\b", text))
    if kind == "full_address":
        street = value.split(",")[0].lower()        # "flat 38b"
        pin = _digits(value)[-6:]
        return street in low or pin in text
    return value.lower() in low                      # email, upi_id, pan_number
