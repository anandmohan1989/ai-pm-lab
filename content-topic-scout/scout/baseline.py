"""Step 1: the baseline. One call, structured output, no tools, no memory.

This is the "dumbest thing that could work". Every later step (agent, memory)
has to beat it on the evals, or it isn't worth its extra cost.

Run with:  uv run python -m scout.baseline
           uv run python -m scout.baseline --n 3
"""

import argparse
import datetime as dt
import json
import uuid
from pathlib import Path

import anthropic

from scout.pricing import cost_usd
from scout.schema import ScoutReport

MODEL = "claude-opus-5-5"
PROMPT_VERSION = "baseline-v2"  # change this every time you edit the prompt, so evals can compare versions
RUNS_DIR = Path("runs")

SYSTEM_PROMPT = """You are a content topic scout for an Indian personal-finance creator who makes
short-form videos (Instagram Reels and YouTube Shorts, 30-60 seconds).

Audience: Indians aged 60-80, mostly retirees, in tier 1 and tier 2 cities. They know what
a SIP and an EMI are, but not the details. Use rupees, lakh and crore, never dollars.

A good topic:
- is ONE specific idea that fits in a 30-60 second reel, not a whole subject ("ELSS lock-in vs PPF lock-in", not "tax saving")
- has a clear payoff: the viewer learns, avoids or saves something
- is timely when possible: deadlines, RBI or SEBI changes, budget news, seasonal money events
- stays compliant: no stock or fund tips, no "buy X", no guaranteed returns

You have no internet access in this setup. Do not invent news, numbers or URLs.
If you are not sure something happened recently, mark the topic as seasonal or evergreen
instead of pretending it is breaking news, and leave sources empty."""


def build_user_message(today: dt.date, n: int) -> str:
    # The model does not know today's date unless you tell it.
    return f"Today is {today:%A, %d %B %Y}. Suggest {n} reel topic ideas for this week."


def scout(n: int = 5, today: dt.date | None = None) -> dict:
    """Make one call and return a run record: the topics plus everything needed to evaluate them later."""
    today = today or dt.date.today()
    client = anthropic.Anthropic()

    # messages.parse() sends the Pydantic model as a JSON schema and validates the reply against it.
    # It is on client.beta here only because of the server-side fallback (the last two arguments):
    # if Opus 5.5 declines a request, the API retries on another model instead of failing.
    response = client.beta.messages.parse(
        model=MODEL,
        max_tokens=16000,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": build_user_message(today, n)}],
        output_format=ScoutReport,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )

    if response.stop_reason == "refusal":
        raise RuntimeError(f"The model declined the request: {response.stop_details}")
    if response.stop_reason == "max_tokens":
        raise RuntimeError("The reply was cut off at max_tokens. Raise max_tokens or ask for fewer topics.")

    report: ScoutReport = response.parsed_output
    if len(report.topics) != n:
        print(f"warning: asked for {n} topics, got {len(report.topics)}")

    return {
        "run_id": uuid.uuid4().hex[:8],
        "created_at": dt.datetime.now().isoformat(timespec="seconds"),
        "kind": "baseline",
        "prompt_version": PROMPT_VERSION,
        "model_requested": MODEL,
        "model_used": response.model,  # differs from MODEL only if a fallback answered
        "today": today.isoformat(),
        "n_requested": n,
        "usage": {
            "input_tokens": response.usage.input_tokens,
            "output_tokens": response.usage.output_tokens,
        },
        "cost_usd": round(cost_usd(response.model, response.usage.input_tokens, response.usage.output_tokens), 5),
        "report": report.model_dump(),
    }


def save_run(record: dict) -> Path:
    """Every run is saved. These files become eval data in Step 5."""
    RUNS_DIR.mkdir(exist_ok=True)
    path = RUNS_DIR / f"{record['created_at'].replace(':', '')}_{record['kind']}_{record['run_id']}.json"
    path.write_text(json.dumps(record, indent=2, ensure_ascii=False))
    return path


def print_report(record: dict) -> None:
    for i, t in enumerate(record["report"]["topics"], 1):
        print(f"\n{i}. {t['title']}")
        print(f"   hook:   {t['hook']}")
        print(f"   angle:  {t['angle']}")
        print(f"   why now: {t['why_now']}")
        print(f"   [{t['timeliness']} | {t['pillar']} | {t['audience']} | {t['format']}]  sources: {len(t['sources'])}")
    print(f"\nnotes: {record['report']['notes']}")
    u = record["usage"]
    print(f"\nmodel: {record['model_used']}  |  tokens: {u['input_tokens']} in, {u['output_tokens']} out  |  cost: ${record['cost_usd']:.4f}")


def main():
    parser = argparse.ArgumentParser(description="Baseline topic scout: one call, no tools, no memory.")
    parser.add_argument("--n", type=int, default=5, help="number of topics")
    args = parser.parse_args()

    record = scout(n=args.n)
    print_report(record)
    print(f"saved: {save_run(record)}")


if __name__ == "__main__":
    main()
