"""PII pass 2: remove people's names with Claude Haiku (paid, about $0.0002 per conversation).

    uv run python scripts/scrub_names.py data/raw/<run folder> --limit 15    # dry run
    uv run python scripts/scrub_names.py data/raw/<run folder>               # all

Reads logs_scrubbed.jsonl (after the regex pass). Model answers are cached in names_found.jsonl,
so a rerun only pays for conversations not yet done. Writes logs_clean.jsonl and prints a report:
how often the customer's own name survives before and after, cost, and the names found.
"""

import argparse
import json
import re
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common.config import load_config
from evals.cleaning.names import NameFinder, apply_names

p = argparse.ArgumentParser()
p.add_argument("run_dir", type=Path)
p.add_argument("--limit", type=int)
p.add_argument("--workers", type=int, default=8)
p.add_argument("--max-cost", type=float, default=1.0)
args = p.parse_args()

cfg = load_config()
logs = [json.loads(line) for line in (args.run_dir / "logs_scrubbed.jsonl").open()]
logs.sort(key=lambda c: c["conversation_id"])
if args.limit:
    logs = logs[:args.limit]
key = {json.loads(line)["conversation_id"]: json.loads(line) for line in (args.run_dir / "answer_key.jsonl").open()}

cache_path = args.run_dir / "names_found.jsonl"
cache = {}
if cache_path.exists():
    cache = {json.loads(line)["conversation_id"]: json.loads(line) for line in cache_path.open()}
todo = [c for c in logs if c["conversation_id"] not in cache]
print(f"{len(logs)} conversations, {len(todo)} need the model ({cfg['simulator']['model']}), "
      f"{len(logs) - len(todo)} cached. Cost cap ${args.max_cost:.2f}")

finder = NameFinder(cfg["simulator"]["model"], effort="low")
lock, spent = threading.Lock(), [0.0]


def job(conv):
    if spent[0] >= args.max_cost:
        return None
    try:
        res = finder(conv)
    except Exception as e:  # one failure must not stop the batch; it is simply not cached
        print(f"   {conv['conversation_id']}: {type(e).__name__}: {e}")
        return None
    with lock:
        spent[0] += res["cost_usd"]
        with cache_path.open("a") as fh:
            fh.write(json.dumps(res, ensure_ascii=False) + "\n")
        cache[res["conversation_id"]] = res
    return res


with ThreadPoolExecutor(args.workers) as pool:
    list(pool.map(job, todo))

done = [c for c in logs if c["conversation_id"] in cache]
clean = [apply_names(c, cache[c["conversation_id"]]["names"]) for c in done]
if not args.limit:
    with (args.run_dir / "logs_clean.jsonl").open("w") as fh:
        for c in clean:
            fh.write(json.dumps(c, ensure_ascii=False) + "\n")


def own_name_visible(conv):
    first = key[conv["conversation_id"]]["scenario"]["customer_name"].split()[0]
    # whole word only: "Riya" must not match inside "shukriya"
    return re.search(rf"\b{re.escape(first)}\b", " ".join(t["text"] for t in conv["transcript"]), re.I) is not None


before = sum(own_name_visible(c) for c in done)
after = sum(own_name_visible(c) for c in clean)
calls = [cache[c["conversation_id"]] for c in done]
names = Counter(n for r in calls for n in r["names"])
cost_done = sum(r["cost_usd"] for r in calls)
report = {
    "conversations": len(done), "customer_first_name_visible_before": before,
    "customer_first_name_visible_after": after, "cost_usd_this_set": round(cost_done, 4),
    "cost_per_conversation": round(cost_done / max(len(done), 1), 6),
    "projected_cost_all": round(cost_done / max(len(done), 1) * 2160, 3),
    "input_tokens": sum(r["input_tokens"] for r in calls), "output_tokens": sum(r["output_tokens"] for r in calls),
    "not_end_turn": Counter(r["stop_reason"] for r in calls if r["stop_reason"] != "end_turn"),
    "distinct_names": len(names), "most_common_names": names.most_common(40),
}
(args.run_dir / ("names_report_dryrun.json" if args.limit else "names_report.json")).write_text(
    json.dumps(report, indent=1, ensure_ascii=False))
print(json.dumps(report, indent=1, ensure_ascii=False))
