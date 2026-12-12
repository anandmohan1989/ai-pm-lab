"""Domain knowledge between speech-to-text and the LLM.

The pipeline's weak spot: each relay runner only sees the text the previous
one wrote. Whisper may write "order 1, 2, 3, 4" and the LLM then sees four
numbers. Because we *know* order numbers are 4 digits, we can repair that,
and we can notice when a turn ends half-way through one.

Both rules are deliberately simple and deterministic, so they are easy to test
and to reason about (unlike a prompt instruction, which the LLM may or may not
follow). Their weakness is the flip side: they only know what we wrote down.
"""
from __future__ import annotations

import re

WORD_DIGITS = {"zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
               "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9"}
_TOKEN = re.compile(r"\d+|[A-Za-z']+")
_SEP = re.compile(r"^[\s,.\-–…]*$")          # what may sit between spoken digits
_UNFINISHED_WORDS = {"is", "the", "a", "an", "and", "but", "so", "because", "um", "uh",
                     "my", "to", "of", "for", "like", "was", "with", "that"}


def _digits(word: str) -> str | None:
    return word if word.isdigit() else WORD_DIGITS.get(word.lower())


def _digit_runs(text: str):
    """Yield (start, end, digits, n_tokens) for runs like '1, 2, 3, 4' or 'one two'."""
    toks = list(_TOKEN.finditer(text))
    i = 0
    while i < len(toks):
        d = _digits(toks[i].group())
        if d is None:
            i += 1
            continue
        j, digits = i, d
        while j + 1 < len(toks):
            nxt = _digits(toks[j + 1].group())
            if nxt is None or not _SEP.match(text[toks[j].end():toks[j + 1].start()]):
                break
            digits += nxt
            j += 1
        yield toks[i].start(), toks[j].end(), digits, j - i + 1
        i = j + 1


def join_order_numbers(text: str, n_digits: int = 4) -> str:
    """'order number 1, 2, 3, 4' -> 'order number 1234' (only when the pieces add up to
    exactly n_digits; a single already-whole number like '1632' is left alone)."""
    out, last = [], 0
    for start, end, digits, n_tokens in _digit_runs(text):
        if n_tokens >= 2 and len(digits) == n_digits:
            out += [text[last:start], digits]
            last = end
    return "".join(out) + text[last:]


def unfinished_reason(text: str, n_digits: int = 4) -> str | None:
    """Return why this transcript sounds cut off mid-turn, or None if it sounds complete."""
    t = text.strip()
    if not t:
        return None
    if t.endswith(("...", "…")):
        return "trailing off"
    runs = list(_digit_runs(t))
    if runs:
        start, end, digits, _ = runs[-1]
        tail = t[end:].strip(" .,?!")
        before = t[:start].lower().split()[-3:]
        if not tail and len(digits) < n_digits and any(w.strip(",.") in ("order", "number") for w in before):
            return f"partial order number ({len(digits)} of {n_digits} digits)"
    words = re.findall(r"[A-Za-z']+", t.lower())
    if words and words[-1] in _UNFINISHED_WORDS and not t.endswith("?"):
        return f"ends with “{words[-1]}”"
    return None


# ---- backchannels: short "I'm listening" sounds said while the AI talks ---------------
BACKCHANNEL_WORDS = {
    "mm", "mmm", "mhm", "mmhm", "mm-hm", "mm-hmm", "hm", "hmm", "uh-huh", "uhhuh", "uh", "huh",
    "ok", "okay", "yeah", "yep", "yes", "yup", "right", "sure", "alright", "got", "it", "i", "see",
    "wow", "oh", "interesting", "cool", "nice", "great", "fine", "true", "exactly", "really",
    "haan", "han", "haa", "ha", "hā", "accha", "acha", "achha", "achchha", "theek", "thik", "hai", "ji", "bilkul",
    "हाँ", "हां", "हा", "अच्छा", "ठीक", "है", "जी", "बिल्कुल",
}


def is_backchannel(text: str, max_words: int = 4) -> bool:
    """True if what the user said over the AI is only listening noises ("mm-hm", "okay",
    "haan", "got it"), so the AI should keep talking. Anything else ("wait", "stop", a
    question) is a real interruption. Empty text (a cough, noise) counts as backchannel."""
    words = re.findall(r"[\w\u0900-\u097F'-]+", text.lower().replace("।", " ").replace("॥", " "))
    words = [w.strip("-'") for w in words if w.strip("-'")]
    return len(words) <= max_words and all(w in BACKCHANNEL_WORDS for w in words)


# Words that mean "stop / let me speak", in English and Hindi/Hinglish.
INTERRUPT_WORDS = {
    "wait", "stop", "hold", "sorry", "no", "nope", "actually", "but", "excuse", "pause", "listen",
    "hang", "one", "sec", "second", "minute", "what", "why", "how", "when", "where", "who", "which",
    "ruko", "ruk", "rukiye", "suno", "suniye", "bas", "nahi", "nahin", "arre", "ek", "kya", "kab", "kyun", "kaise",
    "रुको", "रुकिए", "सुनो", "बस", "नहीं", "क्या", "कब", "क्यों", "कैसे",
}


def keep_talking(text: str, max_words: int = 3) -> bool:
    """Decide what a short sound said over the AI means. Stop only if it sounds like an
    interruption: a stop/question word, a question mark, or more than `max_words` words
    that aren't all listening words. Otherwise (mm-hm, okay, haan, or a garbled short
    sound like Whisper's "Mom." for "Mm-hm") keep talking."""
    if is_backchannel(text):
        return True
    words = re.findall(r"[\w\u0900-\u097F'-]+", text.lower().replace("।", " ").replace("॥", " "))
    if "?" in text or any(w.strip("-'") in INTERRUPT_WORDS for w in words):
        return False
    return len(words) <= max_words
