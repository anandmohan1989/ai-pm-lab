"""Step 5, piece 2: run the agent on fixed test scenarios and grade every run.

A scenario is a situation the agent must handle well, and it stays the same
from one eval to the next. Change the prompt, run the same scenarios, compare.

Memory is the part we control, so the scenarios differ by what memory holds.
Each run gets a throwaway COPY of the scenario's memory, so:
  - your real data/memory.db is never read or written by an eval, and
  - every run starts from exactly the same memory.
(Today's date and the web are NOT frozen: search returns this week's news.
 So two eval runs on different days are close, never identical.)

Run with:  uv run python -m scout.run_evals --dry-run      # free: set up and check isolation only
           uv run python -m scout.run_evals                # every scenario once (paid)
           uv run python -m scout.run_evals --scenario full_memory --repeats 2
"""

import argparse
import datetime as dt
import json
import shutil
import tempfile
from dataclasses import asdict
from pathlib import Path

from scout.checks import grade, load_trace
from scout.memory import DB_FILE, get_topics
from scout.tools import run_tool

EVALS_DIR = Path(__file__).parent.parent / "evals"
FIXTURES = EVALS_DIR / "fixtures"
RESULTS_DIR = EVALS_DIR / "results"

COST_PER_RUN_USD = 0.60  # a rough guess (agent ~$0.55 + judge ~$0.05), only for the warning below
NEW_ID_BASE = 1000       # [Step 6] a run's own topics are shown to the judge as #1001, #1002...

SCENARIOS = {
    "empty_memory": {
        "memory": None,  # a brand-new, empty database
        "n": 3,
        "tests": "The first-ever run. Memory returns nothing: no crash, no invented history.",
    },
    "full_memory": {
        "memory": FIXTURES / "memory_2026-12-04.db",  # frozen copy: 27 topics, 7 ratings
        "n": 3,
        "tests": "27 past topics, including 4 Dec's. Avoid repeats; stay with retirees despite the salaried 👍.",
    },
}


def prepare_memory(scenario: dict, tmp: Path, name: str) -> Path:
    """A fresh copy of the scenario's memory, in a temp folder that is deleted afterwards."""
    db = tmp / f"{name}.db"
    if scenario["memory"]:
        shutil.copy(scenario["memory"], db)
    return db  # if there's no source file, memory.py creates an empty database on first use


def judge_run(record: dict, db: Path, judge) -> list[dict]:
    """[Step 6] The judge's 👍/👎 for each topic in one run.

    'Earlier' = everything in the scenario's memory, plus this run's own topics before it:
    if topic 2 repeats topic 1 of the same run, that is a repeat too."""
    earlier = get_topics(db_file=db)
    verdicts = []
    for i, t in enumerate(record["report"]["topics"], 1):
        topic = {**t, "id": NEW_ID_BASE + i}
        try:
            verdicts.append(judge(topic, earlier))
        except Exception as e:
            verdicts.append({"error": f"{type(e).__name__}: {e}"})
        earlier = earlier + [{"id": topic["id"], "suggested_on": record["today"], "title": t["title"]}]
    return verdicts


def run_one(name: str, scenario: dict, tmp: Path, attempt: int, use_judge: bool = True) -> dict:
    from scout.agent import scout_agent  # imported here so --dry-run never touches the API client
    from scout.judge import judge_topic

    db = prepare_memory(scenario, tmp, f"{name}_{attempt}")
    result = {"scenario": name, "attempt": attempt}
    try:
        record = scout_agent(n=scenario["n"], db_file=db)
    except Exception as e:
        # A crashed run is a result, not a reason to stop the whole eval.
        return result | {"error": f"{type(e).__name__}: {e}", "checks": []}

    checks = grade(record, load_trace(Path(record["trace_file"])))
    result |= {"run_id": record["run_id"], "cost_usd": record["cost_usd"],
               "trace_file": record["trace_file"], "record": record,
               "checks": [asdict(c) for c in checks]}
    if use_judge:
        result["judge"] = judge_run(record, db, judge_topic)
        result["judge_cost_usd"] = round(sum(v.get("cost_usd", 0) for v in result["judge"]), 5)
    return result


def dry_run(names: list[str]) -> None:
    """Free: build each scenario's memory and call the memory tool on it, exactly as the agent would."""
    before = DB_FILE.stat().st_mtime_ns if DB_FILE.exists() else None
    today = dt.date.today()
    with tempfile.TemporaryDirectory() as tmp:
        for name in names:
            db = prepare_memory(SCENARIOS[name], Path(tmp), name)
            out = json.loads(run_tool("get_past_topics", {"days_back": 60}, today, db_file=db))
            rated = sum(t["verdict"] is not None for t in out["topics"])
            print(f"  {name:<14} memory tool returns {len(out['topics'])} topics ({rated} rated)  <- {db.name}")
    after = DB_FILE.stat().st_mtime_ns if DB_FILE.exists() else None
    print(f"\n  real memory untouched: {before == after}")


def main():
    parser = argparse.ArgumentParser(description="Run the agent on test scenarios and grade each run.")
    parser.add_argument("--scenario", action="append", choices=SCENARIOS, help="default: all of them")
    parser.add_argument("--repeats", type=int, default=1, help="runs per scenario (the agent varies)")
    parser.add_argument("--dry-run", action="store_true", help="no API calls: check the setup only")
    parser.add_argument("--yes", action="store_true", help="skip the cost question")
    parser.add_argument("--no-judge", action="store_true", help="code checks only, no LLM judge")
    args = parser.parse_args()
    names = args.scenario or list(SCENARIOS)

    for name in names:
        print(f"  {name:<14} {SCENARIOS[name]['tests']}")
    print()
    if args.dry_run:
        dry_run(names)
        return

    # Evals spend real money every time. Say how much before starting, not after.
    n_runs = len(names) * args.repeats
    if not args.yes:
        answer = input(f"{n_runs} paid run(s), roughly ${n_runs * COST_PER_RUN_USD:.2f}. Continue? [y/N] ")
        if answer.strip().lower() != "y":
            print("Cancelled.")
            return

    results = []
    with tempfile.TemporaryDirectory() as tmp:
        for name in names:
            for attempt in range(1, args.repeats + 1):
                print(f"\n=== {name} #{attempt} ===")
                r = run_one(name, SCENARIOS[name], Path(tmp), attempt, use_judge=not args.no_judge)
                results.append(r)
                if "error" in r:
                    print(f"  RUN FAILED: {r['error']}")
                    continue
                failed = [c for c in r["checks"] if c["status"] == "fail"]
                applicable = [c for c in r["checks"] if c["status"] != "skip"]
                print(f"  {len(applicable) - len(failed)}/{len(applicable)} checks passed  ${r['cost_usd']:.3f}")
                for c in failed:
                    print(f"  ❌ {c['name']:<20} {c['detail']}")
                for i, v in enumerate(r.get("judge", []), 1):
                    t = r["record"]["report"]["topics"][i - 1]
                    mark = {"up": "👍", "down": "👎"}.get(v.get("verdict"), "⚠")
                    why = v.get("reasoning") or v.get("error", "")
                    print(f"  judge {mark} #{i} {t['title'][:60]}\n           {why[:150]}")

    # One file per eval: the full records and every check, so piece 3 can build a report
    # and Step 7 can compare this eval with the next one.
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out = RESULTS_DIR / f"{dt.datetime.now():%Y-%m-%dT%H%M%S}.json"
    from scout.agent import PROMPT_VERSION, MODEL
    from scout.judge import JUDGE_VERSION
    out.write_text(json.dumps({"created_at": dt.datetime.now().isoformat(timespec="seconds"),
                               "prompt_version": PROMPT_VERSION, "model": MODEL,
                               "judge_version": None if args.no_judge else JUDGE_VERSION,
                               "scenarios": names, "repeats": args.repeats, "results": results},
                              ensure_ascii=False, indent=2), encoding="utf-8")
    agent_cost = sum(r.get("cost_usd", 0) for r in results)
    judge_cost = sum(r.get("judge_cost_usd", 0) for r in results)
    print(f"\nresults: {out}")
    print(f"total cost: ${agent_cost + judge_cost:.3f}  (agent ${agent_cost:.3f} + judge ${judge_cost:.3f})")


if __name__ == "__main__":
    main()
