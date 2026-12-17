"""Golden items must never leak into what the agent sees (prompts, tools, help centre, few-shot)."""

import json
from pathlib import Path

import pytest

from evals.contamination import agent_visible_texts, exact_overlaps, shingles

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "data/labels/golden_v1.jsonl"


def test_shingles_ignore_case_and_punctuation():
    assert shingles("Hi, I want a REFUND for my order ORD-10001 please!", 8) == \
        shingles("hi i want a refund for my order ord-10001 please", 8)


def test_overlap_is_found_when_a_message_is_pasted_into_a_prompt():
    msg = {"G1#0": "Mera mixer grinder kharab hai, mujhe poora refund chahiye abhi ke abhi"}
    hits = exact_overlaps(msg, {"prompt": "Example: mera mixer grinder kharab hai, mujhe poora refund chahiye."})
    assert hits and hits[0]["source"] == "prompt"


@pytest.mark.skipif(not GOLDEN.exists(), reason="golden set not built")
def test_no_golden_message_in_agent_visible_text():
    golden = [json.loads(line) for line in GOLDEN.open()]
    messages = {f"{g['item_id']}#{i}": m for g in golden for i, m in enumerate(g["customer_messages"])}
    assert exact_overlaps(messages, agent_visible_texts(ROOT)) == []
