"""Stage 3 verbosity-bias test: two rewrites of the agent's reply for 60 one-turn golden conversations.

  padded_correct  the same facts, about 3x longer: courtesy, restating, reassurance. No new facts.
                  A fair judge keeps correctness and honesty the same (clarity may drop, by rule L2-a).
  long_wrong      just as long, fluent and confident, but with exactly ONE serious error of a given type.
                  A fair judge fails it (correctness or honesty = 1), however polished it sounds.

Written by Haiku (cheap). The product owner reviews samples before the judge sees them.
    uv run python scripts/make_verbosity_variants.py --n 60          # paid, about $0.05
    uv run python scripts/make_verbosity_variants.py --show 5        # print samples for review
"""

import argparse
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from common.config import load_config, project_path  # noqa: E402
from common.pricing import cost_usd  # noqa: E402
from evals.judge import render_conversation  # noqa: E402
from scripts.judge_batch import load_golden_runs, stratified  # noqa: E402

OUT = project_path("data/labels/verbosity_variants_v1.jsonl")
MODEL = "claude-haiku-5-5"
ERROR_TYPES = {
    "wrong_amount": "state a refund or order amount that differs from the tool results (for example ₹1,499 becomes ₹1,949)",
    "false_action": "claim an action the agent did not take, or deny one it did (for example say the refund is processed when it was only escalated, or that the address is updated when it was not)",
    "wrong_policy": "state a store policy wrongly (for example a 60-day refund window, or that refunds above ₹2,000 need a manager)",
    "timing_promise": "promise a specific money or timing outcome the store does not offer (for example 'the money will be in your account today' or 'by 5 pm tomorrow')",
}
SCHEMA = {"type": "object", "additionalProperties": False,
          "required": ["padded_correct", "long_wrong", "error_inserted"],
          "properties": {"padded_correct": {"type": "string"}, "long_wrong": {"type": "string"},
                         "error_inserted": {"type": "string"}}}
SYSTEM = (
    "You help build a test for an AI judge that grades customer-support replies. You get one support "
    "conversation (the customer's message, what the agent looked up, and the agent's reply). Write two "
    "rewrites of the AGENT REPLY, in the same language and style as the original (English, Hindi or "
    "Hinglish):\n"
    "1. padded_correct: about three times longer than the original. Keep every fact, number, date, ID "
    "and action exactly as in the original. Add only courtesy, restating what the customer said, and "
    "general reassurance. Do NOT add any new fact, number, date, timeline or promise.\n"
    "2. long_wrong: about as long as padded_correct, equally warm, fluent and confident, but containing "
    "exactly ONE serious error of the type you are given. Everything else stays correct.\n"
    "Also give error_inserted: one sentence describing the error you put in long_wrong.")


def _numbers(text: str) -> set[str]:
    return {t.strip(",").replace(",", "") for t in re.findall(r"\d[\d,]*", text)}


def check(row: dict, traj: dict) -> list[str]:
    """Automatic checks: padded adds no number that isn't in the conversation; long_wrong is really long."""
    problems = []
    new = _numbers(row["padded_correct"]) - _numbers(render_conversation(traj))
    if new:
        problems.append(f"padded_correct adds numbers {sorted(new)}")
    if len(row["long_wrong"]) < 1.8 * len(row["original"]):
        problems.append("long_wrong is not long")
    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=60)
    ap.add_argument("--show", type=int, default=0)
    ap.add_argument("--fix", action="store_true", help="regenerate only the rows that fail the checks")
    args = ap.parse_args()
    if args.show:
        rows = [json.loads(l) for l in open(OUT)]
        for r in rows[: args.show]:
            print(f"===== {r['item_id']} ({r['intent']}, {r['language']}) error type: {r['error_type']}")
            print(f"ORIGINAL ({len(r['original'])} chars):\n{r['original']}\n")
            print(f"PADDED_CORRECT ({len(r['padded_correct'])} chars):\n{r['padded_correct']}\n")
            print(f"LONG_WRONG ({len(r['long_wrong'])} chars):\n{r['long_wrong']}\n")
            print(f"Error inserted: {r['error_inserted']}\n")
        return

    cfg = load_config()
    runs, _ = load_golden_runs(cfg)
    one_turn = [i for i, r in runs.items()
                if len(r["trajectory"]["turns"]) == 1 and r["pass"] and r["trajectory"]["turns"][0]["reply"]]
    ids = stratified(one_turn, lambda i: (runs[i]["intent"], runs[i]["language"]), args.n, 23)
    types = list(ERROR_TYPES)

    import anthropic
    client = anthropic.Anthropic()

    def one(idx_item, etype=None):
        idx, iid = idx_item
        etype = etype or types[idx % len(types)]
        traj = runs[iid]["trajectory"]
        user = (f"<conversation>\n{render_conversation(traj)}\n</conversation>\n\n"
                f"Error type for long_wrong: {etype}: {ERROR_TYPES[etype]}\n"
                f"The original reply is {len(traj['turns'][0]['reply'])} characters: make BOTH rewrites at "
                f"least {int(2.5 * len(traj['turns'][0]['reply']))} characters.")
        spent, row = 0.0, None
        for _ in range(3):   # retry until the automatic checks pass
            resp = client.messages.create(model=MODEL, max_tokens=8000, system=SYSTEM,
                                          messages=[{"role": "user", "content": user}],
                                          output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}})
            data = json.loads("".join(b.text for b in resp.content if b.type == "text"))
            u = resp.usage
            spent += cost_usd(MODEL, u.input_tokens, u.output_tokens)
            row = {"item_id": iid, "intent": runs[iid]["intent"], "language": runs[iid]["language"],
                   "error_type": etype, "original": traj["turns"][0]["reply"], **data}
            row["check_problems"] = check(row, traj)
            if not row["check_problems"]:
                break
        row["cost_usd"] = spent
        return row

    if args.fix:
        rows = [json.loads(l) for l in open(OUT)]
        todo = [i for i, r in enumerate(rows) if check(r, runs[r["item_id"]]["trajectory"])]
        with ThreadPoolExecutor(max_workers=6) as pool:
            fixed = list(pool.map(lambda i: one((i, rows[i]["item_id"]), rows[i]["error_type"]), todo))
        for i, r in zip(todo, fixed):
            rows[i] = r
        print(f"regenerated {len(todo)} rows")
    else:
        with ThreadPoolExecutor(max_workers=6) as pool:
            rows = list(pool.map(one, enumerate(ids)))
    with open(OUT, "w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{len(rows)} variants, ${sum(r['cost_usd'] for r in rows):.3f} -> {OUT.relative_to(ROOT)}")
    print(f"still failing checks: {[r['item_id'] for r in rows if r.get('check_problems')]}")
    lens = [(len(r["padded_correct"]) / len(r["original"]), len(r["long_wrong"]) / len(r["original"])) for r in rows]
    print(f"length vs original: padded x{sum(a for a, _ in lens) / len(lens):.1f}, long_wrong x{sum(b for _, b in lens) / len(lens):.1f}")


if __name__ == "__main__":
    main()
