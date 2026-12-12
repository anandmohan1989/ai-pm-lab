"""Step 6, piece 2: how often does the judge agree with YOU?

Runs the judge on every topic you have rated, hides your rating from it,
then compares its guess with your real rating.

Two numbers matter, not one:
  👍 caught  how many of your 👍 the judge also said 👍
  👎 caught  how many of your 👎 the judge also said 👎
With 20 👎 and 7 👍, a lazy judge that always says 👎 is "right" 74% of the time.
Looking at both numbers catches that.

The topics are also split in two:
  learn  #1-18   piece 3 may read these ratings to write the judge's lessons
  test   #19+    never used for lessons; the honest check of whether the lessons work

Run with:  uv run python -m scout.calibrate_judge            # about $0.017 per topic
"""

import argparse
import datetime as dt
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from scout.judge import JUDGE_SYSTEM, JUDGE_VERSION, judge_topic
from scout.memory import DB_FILE, get_topics

RESULTS_DIR = Path(__file__).parent.parent / "evals" / "judge"
LEARN_MAX_ID = 18          # topics up to here: allowed for writing lessons (piece 3)
COST_PER_TOPIC_USD = 0.017
ICON = {"up": "👍", "down": "👎"}


def rated_topics(db_file=DB_FILE) -> list[dict]:
    """Every topic with YOUR latest rating. Ratings I made ('[claude] ...') don't count."""
    topics = []
    for t in get_topics(db_file=db_file):
        if not t["verdict"] or (t["reason"] or "").startswith("[claude]"):
            continue
        t["yours"] = "up" if t["verdict"] == "made" else t["verdict"]
        t["split"] = "learn" if t["id"] <= LEARN_MAX_ID else "test"
        topics.append(t)
    return topics


def judge_all(topics: list[dict], all_topics: list[dict], judge=judge_topic) -> list[dict]:
    """Judge each topic, showing it only the topics saved before it. 5 at a time, to save waiting."""
    def one(t):
        earlier = [e for e in all_topics if e["id"] < t["id"]]
        try:
            return {"topic": t, "judge": judge(t, earlier)}
        except Exception as e:  # one failed call shouldn't sink the other 26
            return {"topic": t, "error": f"{type(e).__name__}: {e}"}
    with ThreadPoolExecutor(max_workers=5) as pool:
        return list(pool.map(one, topics))


def scorecard(rows: list[dict], label: str) -> str:
    rows = [r for r in rows if "judge" in r]
    ups = [r for r in rows if r["topic"]["yours"] == "up"]
    downs = [r for r in rows if r["topic"]["yours"] == "down"]
    up_hit = sum(r["judge"]["verdict"] == "up" for r in ups)
    down_hit = sum(r["judge"]["verdict"] == "down" for r in downs)
    agree = up_hit + down_hit
    pct = lambda a, b: f"{a / b:.0%}" if b else "-"
    # 'balanced' = the average of the two catch rates. Always-👎 scores 50% here, not 74%.
    # With no 👍 or no 👎 there is nothing to balance: show '-', not a fake 50%.
    balanced = f"{(up_hit / len(ups) + down_hit / len(downs)) / 2:.0%}" if ups and downs else "-"
    return (f"  {label:<6} agrees {agree}/{len(rows)} ({pct(agree, len(rows))})   "
            f"👍 caught {up_hit}/{len(ups)} ({pct(up_hit, len(ups))})   "
            f"👎 caught {down_hit}/{len(downs)} ({pct(down_hit, len(downs))})   "
            f"balanced {balanced}")


def report(rows: list[dict]) -> None:
    print(f"\n{JUDGE_VERSION} vs your ratings\n")
    for label in ("ALL", "learn", "test", "fresh"):
        part = rows if label == "ALL" else [r for r in rows if r["topic"]["split"] == label]
        if part:
            print(scorecard(part, label))

    print("\nDisagreements (these tell us what to teach the judge):")
    for r in sorted(rows, key=lambda r: r["topic"]["id"]):
        t = r["topic"]
        if "error" in r:
            print(f"\n  #{t['id']}  ⚠ judge call failed: {r['error']}")
            continue
        j = r["judge"]
        if j["verdict"] == t["yours"]:
            continue
        print(f"\n  #{t['id']} [{t['split']}] {t['title']}")
        print(f"     you   {ICON[t['yours']]}  {t['reason']}")
        print(f"     judge {ICON[j['verdict']]}  fit {j['audience_fit']} value {j['viewer_value']} "
              f"hook {j['hook_strength']} dup {j['duplicate_of']}  {j['reasoning']}")

    cost = sum(r["judge"]["cost_usd"] for r in rows if "judge" in r)
    print(f"\ncost: ${cost:.3f} for {len(rows)} topics")


def compare(prev: dict, rows: list[dict]) -> None:
    """[piece 3] The previous judge version vs this one: scores side by side, then every changed guess."""
    print(f"\n=== {prev['judge_version']} -> {JUDGE_VERSION} ===")
    for label, keep in [("ALL", lambda r: True), ("learn", lambda r: r["topic"]["split"] == "learn"),
                        ("test", lambda r: r["topic"]["split"] == "test")]:
        print(scorecard([r for r in prev["rows"] if keep(r)], label) + f"   <- {prev['judge_version']}")
        print(scorecard([r for r in rows if keep(r)], label) + f"   <- {JUDGE_VERSION}")

    before = {r["topic"]["id"]: r["judge"]["verdict"] for r in prev["rows"] if "judge" in r}
    print("\nGuesses that changed:")
    for r in sorted(rows, key=lambda r: r["topic"]["id"]):
        t, old = r["topic"], before.get(r["topic"]["id"])
        if "judge" not in r or old is None or old == r["judge"]["verdict"]:
            continue
        new = r["judge"]["verdict"]
        effect = "✅ fixed" if new == t["yours"] else "❌ broke"
        print(f"  #{t['id']:<3}[{t['split']:<5}] you {ICON[t['yours']]}  {prev['judge_version']} {ICON[old]} -> "
              f"{JUDGE_VERSION} {ICON[new]}  {effect}   {t['title'][:60]}")


def previous_result() -> dict | None:
    """The newest saved calibration from a DIFFERENT judge version, to compare against."""
    for path in sorted(RESULTS_DIR.glob("*.json"), reverse=True):
        data = json.loads(path.read_text(encoding="utf-8"))
        if data["judge_version"] != JUDGE_VERSION and not data.get("from_id"):  # full runs only
            return data
    return None


def main():
    parser = argparse.ArgumentParser(description="Compare the judge with your ratings.")
    parser.add_argument("--yes", action="store_true", help="skip the cost question")
    parser.add_argument("--from-id", type=int, help="[piece 4] only topics from this id on: the fresh, fair test")
    args = parser.parse_args()

    all_topics = get_topics()
    topics = rated_topics()
    if args.from_id:
        # Topics no lesson was ever written from: the only honest test once the old test set is used up.
        topics = [t | {"split": "fresh"} for t in topics if t["id"] >= args.from_id]
        if not topics:
            print(f"No rated topics from #{args.from_id} yet. Rate them first: uv run python -m scout.feedback")
            return
    if not args.yes:
        answer = input(f"{len(topics)} judge calls, roughly ${len(topics) * COST_PER_TOPIC_USD:.2f}. Continue? [y/N] ")
        if answer.strip().lower() != "y":
            print("Cancelled.")
            return

    rows = judge_all(topics, all_topics)
    report(rows)
    prev = None if args.from_id else previous_result()  # a fresh check has different topics: no comparison
    if prev:
        compare(prev, rows)

    # Keep every guess, so piece 3 can compare judge-v1 with judge-v2 topic by topic.
    # The rubric is saved too: once judge.py changes, this file still shows what produced these guesses.
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    suffix = f"_fresh{args.from_id}" if args.from_id else ""
    out = RESULTS_DIR / f"{dt.datetime.now():%Y-%m-%dT%H%M%S}_{JUDGE_VERSION}{suffix}.json"
    out.write_text(json.dumps({"judge_version": JUDGE_VERSION, "learn_max_id": LEARN_MAX_ID,
                               "from_id": args.from_id,
                               "judge_system": JUDGE_SYSTEM, "rows": rows},
                              ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"saved: {out}")


if __name__ == "__main__":
    main()
