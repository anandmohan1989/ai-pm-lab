"""System prompts are versioned files: prompts/<version>.md. A trajectory records the version
and a hash of the exact text, so a score can always be traced to the prompt that produced it."""

import hashlib
from pathlib import Path

PROMPTS_DIR = Path(__file__).parent / "prompts"


def load_prompt(version: str) -> str:
    return (PROMPTS_DIR / f"{version}.md").read_text()


def render_prompt(version: str, *, today: str, customer_id: str, customer_name: str,
                  refund_threshold: int, refund_window_days: int | None = None) -> str:
    # Older prompt versions simply don't use the newer fields (format ignores unused ones).
    return load_prompt(version).format(today=today, customer_id=customer_id,
                                       customer_name=customer_name,
                                       refund_threshold=f"{refund_threshold:,}",
                                       refund_window_days=refund_window_days)


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:12]
