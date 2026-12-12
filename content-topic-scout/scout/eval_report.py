"""Step 5, piece 3: the report card. Turns eval results into one table.

One file   -> how often each check passed, per scenario and overall, plus cost.
Two files  -> before vs after, check by check. This is what Step 7 uses to
              decide whether a change (new prompt, cheaper model...) helped.

Run with:  uv run python -m scout.eval_report                       # the newest eval
           uv run python -m scout.eval_report evals/results/A.json  # a specific one
           uv run python -m scout.eval_report BEFORE.json AFTER.json
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

RESULTS_DIR = Path(__file__).parent.parent / "evals" / "results"
MIN_RUNS = 3  # below this, a change of one run is as likely luck as a real difference
JUDGE_ROW = "judge 👍 topics"  # [Step 6] quality, not a rule: never expected to be 100%


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def tally(results: list[dict]) -> dict:
    """check name -> scenario -> [passed, applicable]. 'skip' counts as neither."""
    table = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    for r in results:
        for c in r["checks"]:
            if c["status"] == "skip":
                continue
            for key in (r["scenario"], "ALL"):
                table[c["name"]][key][1] += 1
                table[c["name"]][key][0] += c["status"] == "pass"
        # [Step 6] Not pass/fail per run: the share of TOPICS the judge would give 👍.
        for v in r.get("judge", []):
            if "verdict" in v:
                for key in (r["scenario"], "ALL"):
                    table[JUDGE_ROW][key][1] += 1
                    table[JUDGE_ROW][key][0] += v["verdict"] == "up"
    return table


def rate(cell: list[int]) -> str:
    passed, n = cell
    return f"{passed}/{n} {passed / n:>4.0%}" if n else "-"


def header(path: Path, data: dict) -> str:
    runs = data["results"]
    failed = sum("error" in r for r in runs)
    return (f"{path.stem}  {data['prompt_version']}  {data['model']}  "
            f"{len(runs)} runs ({len(data['scenarios'])} scenarios × {data['repeats']})"
            + (f"  ⚠ {failed} run(s) crashed" if failed else ""))


def cost_line(runs: list[dict]) -> str:
    costs = [r["cost_usd"] for r in runs if "cost_usd" in r]
    if not costs:
        return "cost: -"
    judge = sum(r.get("judge_cost_usd", 0) for r in runs)
    return (f"cost: agent total ${sum(costs):.2f}  avg ${sum(costs) / len(costs):.3f}  "
            f"min ${min(costs):.3f}  max ${max(costs):.3f}" + (f"  | judge ${judge:.3f}" if judge else ""))


def report(path: Path) -> None:
    data = load(path)
    table = tally(data["results"])
    cols = data["scenarios"] + ["ALL"]
    print(header(path, data))
    print()
    print(f"  {'check':<22}" + "".join(f"{c:>16}" for c in cols))
    for check, cells in table.items():
        mark = "  " if cells["ALL"][0] == cells["ALL"][1] or check == JUDGE_ROW else "❌"
        print(f"{mark}{check:<22}" + "".join(f"{rate(cells[c]) if c in cells else '-':>16}" for c in cols))
    print()
    print(cost_line(data["results"]))
    for r in data["results"]:
        if "error" in r:
            print(f"crashed: {r['scenario']} #{r['attempt']}: {r['error']}")
    if len(data["results"]) < MIN_RUNS:
        print(f"note: only {len(data['results'])} runs. Read single failures as hints, not verdicts.")


def compare(before_path: Path, after_path: Path) -> None:
    before, after = load(before_path), load(after_path)
    tb, ta = tally(before["results"]), tally(after["results"])
    print("BEFORE " + header(before_path, before))
    print("AFTER  " + header(after_path, after))
    if before["scenarios"] != after["scenarios"]:
        print("⚠ different scenarios: this is not a fair comparison")
    print()
    print(f"  {'check':<22}{'before':>14}{'after':>14}   change")
    for check in dict.fromkeys(list(tb) + list(ta)):  # every check from either file, in order
        b, a = tb[check]["ALL"], ta[check]["ALL"]
        if not b[1] or not a[1]:
            verdict = "new" if not b[1] else "gone"
        else:
            diff = a[0] / a[1] - b[0] / b[1]
            verdict = "▲ better" if diff > 0 else "▼ WORSE" if diff < 0 else "="
        print(f"  {check:<22}{rate(b):>14}{rate(a):>14}   {verdict}")
    print()
    print("before " + cost_line(before["results"]))
    print("after  " + cost_line(after["results"]))
    if min(len(before["results"]), len(after["results"])) < MIN_RUNS:
        print(f"note: fewer than {MIN_RUNS} runs on one side. A one-run difference may be luck: use --repeats.")


if __name__ == "__main__":
    paths = [Path(p) for p in sys.argv[1:]]
    if not paths:
        files = sorted(RESULTS_DIR.glob("*.json"))
        if not files:
            sys.exit("No eval results yet. Run: uv run python -m scout.run_evals")
        paths = [files[-1]]
    if len(paths) == 1:
        report(paths[0])
    else:
        compare(paths[0], paths[1])
