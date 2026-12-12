"""Step 6, piece 1: the LLM judge. A second model call that rates ONE topic 👍 or 👎.

The code checks (Step 5) answer questions code can see. The judge answers the
question code can't: "would this creator want to make this reel?"

Rubric v1 is written from the creator's BRIEF only (the audience and the rules
we gave the agent), not from your ratings. Piece 2 measures how far that brief
is from your real taste. That gap is the point of this step.
Rubric v2 (piece 3) adds CREATOR_TASTE: lessons you approved, written from your
ratings of the learn set (#1-18) only.

Run with:  uv run python -m scout.judge 27 --dry-run   # free: show exactly what the judge would read
           uv run python -m scout.judge 27             # judge topic #27 (about $0.03)
"""

import argparse
import json
from typing import Literal, Optional

import anthropic
from pydantic import BaseModel, Field

from scout.memory import DB_FILE, get_topics
from scout.pricing import cache_tokens, cost_usd

JUDGE_MODEL = "claude-opus-5-5"
JUDGE_VERSION = "judge-v3"  # v2: + CREATOR_TASTE lessons. v3: lessons 1, 4, 5 sharpened by you. Change the rubric, change the version.
JUDGE_EFFORT = "medium"     # how hard it thinks; a knob to try in Step 7


class JudgeVerdict(BaseModel):
    # Field order matters: the model writes these in order, so it reasons BEFORE it decides.
    duplicate_of: Optional[int] = Field(
        description="The id of an EARLIER topic that is the same core idea (even if worded differently), or null.")
    reasoning: str = Field(description="2-4 sentences: the main reasons for your verdict.")
    audience_fit: int = Field(description="1-5: how directly this matters to a 60-80 year old retiree.")
    viewer_value: int = Field(description="1-5: how much the viewer learns, avoids or saves.")
    hook_strength: int = Field(description="1-5: would this audience stop scrolling in the first 3 seconds?")
    verdict: Literal["up", "down"] = Field(description="Your prediction of the creator's rating.")


# Rubric v1: ONLY what the creator's brief says. Nothing learned from the ratings yet.
JUDGE_BRIEF = """You review reel topic ideas for an Indian personal-finance creator before they
decide which to make. Predict the creator's rating: 'up' (worth making) or 'down' (not).

The creator's brief:
- Short-form videos (Instagram Reels, YouTube Shorts), 30-60 seconds.
- Audience: Indians aged 60-80, mostly retirees, in tier 1 and tier 2 cities. They know what a
  SIP and an EMI are, but not the details. Rupees, lakh and crore.
- A good topic is ONE specific idea, with a clear payoff (the viewer learns, avoids or saves
  something), timely when possible, and compliant (no stock or fund tips, no guaranteed returns).

How to judge:
1. Duplicates: compare with the EARLIER topics listed. If one is the same core idea, even in
   different words or from a different angle on the same news, it is a duplicate: verdict 'down'.
   Only earlier topics count; the first time an idea appears it is not a duplicate.
2. Score audience fit, viewer value and hook strength from 1 to 5.
3. Verdict 'up' only if it is not a duplicate and this creator would genuinely want to make it.
   Be strict: most suggested ideas are not worth a reel."""

# [v2] Lessons written from YOUR ratings of topics #1-18 only (the 'learn' set), approved by you.
# [v3] Lessons 1, 4 and 5 rewritten from your answers about #12, #13, #15 and #27. Because #27 is a
# test topic, the #19-27 test set is now USED UP: the next fair test is topics you haven't rated yet.
CREATOR_TASTE = """
What this creator likes and dislikes (learned from their past ratings; these override
your own assumptions about what retirees want):
1. Up: things made specially for senior citizens. Pension rules, senior-citizen tax rules,
   and schemes only seniors can use (like SCSS) are informative for this audience even
   without a deadline or a clear action.
2. Up: scams targeting seniors are always worth a reel. Seniors get scammed because of
   digital-literacy gaps. Say 'up' even if the suggested framing needs adapting to older viewers.
3. Down: topics for working people. Salaried tax (advance tax for salaried people, fixing or
   filing an ITR, old vs new regime), loans and EMIs, credit cards and no-cost EMI: retirees
   mostly don't use these and aren't very tech savvy.
4. Down: interest-rate news and general FD tips. This audience doesn't actively track RBI
   decisions, and FDs are a common instrument for everyone, not senior-specific (FD ladders,
   when to renew). This does NOT cover senior-only schemes: see lesson 1.
5. Duplicates: if an earlier topic covered the same core idea or the same deadline, it is a
   repeat ('down'), even if it was aimed at a different audience, worded differently, or
   took a different angle.
6. Down: not engaging. Dry process topics with no story or surprise."""

JUDGE_SYSTEM = JUDGE_BRIEF + "\n" + CREATOR_TASTE


def build_message(topic: dict, earlier: list[dict]) -> str:
    """What the judge reads: the earlier topics (for duplicates), then the one topic to judge."""
    earlier_lines = "\n".join(f"#{t['id']} ({t['suggested_on']}) {t['title']}" for t in earlier) or "(none)"
    shown = {k: topic.get(k) for k in ("title", "hook", "angle", "why_now", "timeliness", "pillar", "audience", "format")}
    return (f"EARLIER topics already suggested to this creator:\n{earlier_lines}\n\n"
            f"Topic to judge (#{topic.get('id', 'new')}):\n{json.dumps(shown, ensure_ascii=False, indent=2)}")


def judge_topic(topic: dict, earlier: list[dict], client: anthropic.Anthropic | None = None) -> dict:
    client = client or anthropic.Anthropic()
    response = client.messages.parse(
        model=JUDGE_MODEL,
        max_tokens=4000,
        system=JUDGE_SYSTEM,
        messages=[{"role": "user", "content": build_message(topic, earlier)}],
        output_format=JudgeVerdict,
        output_config={"effort": JUDGE_EFFORT},
    )
    usage = response.usage
    return {
        **response.parsed_output.model_dump(),
        "judge_version": JUDGE_VERSION,
        "model_used": response.model,
        "cost_usd": round(cost_usd(response.model, usage.input_tokens, usage.output_tokens, 0,
                           *cache_tokens(usage)), 5),
    }


def earlier_topics(topic_id: int, db_file=DB_FILE) -> list[dict]:
    """For a topic in memory, 'earlier' means everything saved before it (a smaller id).
    That is how you rated: the first life-certificate topic was fine, the later ones were repeats."""
    return [t for t in get_topics(db_file=db_file) if t["id"] < topic_id]


def main():
    parser = argparse.ArgumentParser(description="Judge one topic from memory.")
    parser.add_argument("topic_id", type=int)
    parser.add_argument("--dry-run", action="store_true", help="show the judge's input, no API call")
    args = parser.parse_args()

    topics = {t["id"]: t for t in get_topics()}
    topic = topics[args.topic_id]
    earlier = earlier_topics(args.topic_id)

    if args.dry_run:
        print("=== SYSTEM ===\n" + JUDGE_SYSTEM + "\n\n=== USER ===\n" + build_message(topic, earlier))
        return

    result = judge_topic(topic, earlier)
    icon = {"up": "👍", "down": "👎"}
    print(f"#{topic['id']} {topic['title']}")
    print(f"  judge: {icon[result['verdict']]}  fit {result['audience_fit']}  value {result['viewer_value']}  "
          f"hook {result['hook_strength']}  duplicate_of {result['duplicate_of']}")
    print(f"  why:   {result['reasoning']}")
    if topic["verdict"]:
        yours = "up" if topic["verdict"] == "made" else topic["verdict"]  # 'made' is the strongest 👍
        agree = "✅ agrees" if yours == result["verdict"] else "❌ disagrees"
        print(f"  you:   {icon.get(topic['verdict'], topic['verdict'])}  {topic['reason']}   -> {agree}")
    print(f"  cost:  ${result['cost_usd']:.4f}  ({result['model_used']}, {JUDGE_VERSION})")


if __name__ == "__main__":
    main()
