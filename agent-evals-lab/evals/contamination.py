"""Contamination checks: does a golden test item appear in anything the agent sees?

If a golden customer message (or something very close to it) is in the system prompt, a tool
description, a help-centre article or a few-shot example, the agent can "remember" the answer and
the score is fake. Two tests:
  - exact: any run of N words (default 8) shared with a source text
  - near:  embedding similarity of a message to any sentence of a source text >= a threshold
"""

import json
import re
from pathlib import Path

WORD = re.compile(r"[\w₹']+", re.U)


def shingles(text: str, n: int = 8) -> set[tuple[str, ...]]:
    words = WORD.findall(text.lower())
    return {tuple(words[i:i + n]) for i in range(len(words) - n + 1)}


def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if len(s.split()) >= 4]


def agent_visible_texts(root: Path) -> dict[str, str]:
    """Everything the support agent is shown, keyed by where it comes from."""
    from mock_world.tools import TOOL_SCHEMAS
    texts = {f"prompt:{p.name}": p.read_text() for p in sorted((root / "src/support_agent/prompts").glob("*.md"))}
    texts["tools"] = json.dumps(TOOL_SCHEMAS, ensure_ascii=False)
    for a in json.loads((root / "data/world/help_center.json").read_text()):
        texts[f"help:{a['article_id']}"] = f"{a['title']}. {a['body']}"
    fewshot = root / "data/labels/fewshot"          # any future few-shot examples go here
    if fewshot.exists():
        texts.update({f"fewshot:{p.name}": p.read_text() for p in sorted(fewshot.glob("*"))})
    return texts


def exact_overlaps(messages: dict[str, str], sources: dict[str, str], n: int = 8) -> list[dict]:
    src = {name: shingles(t, n) for name, t in sources.items()}
    hits = []
    for mid, text in messages.items():
        for name, sh in src.items():
            common = shingles(text, n) & sh
            if common:
                hits.append({"message": mid, "source": name, "shared": " ".join(next(iter(common)))})
    return hits
