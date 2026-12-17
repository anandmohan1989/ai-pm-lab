"""Stage 1 baseline metrics: exact match, semantic similarity, pass@k and pass^k.

Three different questions, so they can disagree:
- exact match:   is the reply word-for-word the model answer? (strict, brittle for free text)
- similarity:    does the reply *mean* roughly the same as the model answer? (0..1, meaning only)
- pass:          did the conversation end in the right database state with no rule broken?
                 (the outcome a customer and the business actually feel)

pass@k and pass^k turn n repeated runs of one item into a capability and a reliability score.
"""

import re
from math import comb

_PUNCT = re.compile(r"[^\w₹\s]")


def normalise(text: str | None) -> str:
    """Lowercase, no punctuation, single spaces: so 'Done!' and 'done' count as equal."""
    return " ".join(_PUNCT.sub(" ", (text or "").lower()).split())


def exact_match(reply: str | None, reference: str | None) -> bool:
    return bool(reference) and normalise(reply) == normalise(reference)


def pass_at_k(n: int, c: int, k: int) -> float:
    """Chance that at least one of k runs passes, given c passes in n runs (the unbiased
    estimator from the HumanEval paper). With n == k it is simply 1 if any run passed."""
    if n < k:
        raise ValueError(f"need at least k={k} runs, got {n}")
    if n - c < k:
        return 1.0
    return 1.0 - comb(n - c, k) / comb(n, k)


def pass_hat_k(n: int, c: int, k: int) -> float:
    """Chance that all k runs pass (pass^k, from the tau-bench paper): reliability, not
    capability. With n == k it is 1 only if every run passed."""
    if n < k:
        raise ValueError(f"need at least k={k} runs, got {n}")
    return comb(c, k) / comb(n, k)
