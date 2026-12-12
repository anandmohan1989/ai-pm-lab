"""Step 5, piece 1: code checks. Plain pass/fail tests for one finished run.

A check reads the run record (runs/*.json) and its trace (traces/*.jsonl) and
answers ONE yes/no question with plain Python. No model is called, so checks
are free, instant, and give the same answer every time.

They can only test what code can see: counts, labels, URLs, words, money.
"Is this a good idea?" or "is this the same idea in different words?" need
judgement, and that is Step 6 (the LLM judge).

Run with:  uv run python -m scout.checks                    # every agent run that has a trace
           uv run python -m scout.checks runs/<file>.json   # one run
"""

import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

RUNS_DIR = Path(__file__).parent.parent / "runs"

MAX_COST_USD = 0.75           # a run that costs more than this is a regression
MAX_TITLE_WORDS = 12          # the schema asks for "under 12 words"
BREAKING_MAX_AGE_DAYS = 7     # a 'breaking' topic needs at least one source this fresh
REPEAT_OVERLAP = 0.6          # share of title words in common that counts as "same title"

# Phrases a compliant finance reel must never use. Deliberately narrow: a check that
# fires on innocent text ("before you buy insurance") gets ignored, and then it is useless.
BANNED_PHRASES = [
    r"guaranteed returns?", r"assured returns?", r"risk[- ]free returns?", r"sure[- ]?shot",
    r"multibagger", r"double your money", r"must[- ]buy", r"best (?:stocks?|funds?|mutual funds?) to buy",
]
FOREIGN_CURRENCY = r"\$|\busd\b|\bdollars?\b"  # the audience thinks in rupees, lakh and crore


@dataclass
class Check:
    name: str
    status: str   # "pass", "fail" or "skip" (the check doesn't apply to this run)
    detail: str = ""


# ---------------------------------------------------------------------------
# Reading the trace: pull out the facts the checks need, once.
# ---------------------------------------------------------------------------
def load_trace(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def days_old(page_age: str | None) -> int | None:
    """'3 days ago' -> 3, '5 hours ago' -> 0, missing or odd -> None (unknown)."""
    if not page_age:
        return None
    m = re.match(r"(\d+)\s+(minute|hour|day|week|month|year)s?\s+ago", page_age)
    if not m:
        return None
    n, unit = int(m.group(1)), m.group(2)
    return {"minute": 0, "hour": 0, "day": n, "week": n * 7, "month": n * 30, "year": n * 365}[unit]


def search_results(events: list[dict]) -> dict[str, int | None]:
    """Every URL that came back from a web search in this run -> how many days old it was."""
    urls = {}
    for e in events:
        if e["event"] != "model_call":
            continue
        for block in e["content"]:
            if block.get("type") == "web_search_tool_result" and isinstance(block.get("content"), list):
                for r in block["content"]:
                    urls[r["url"]] = days_old(r.get("page_age"))
    return urls


def search_queries(events: list[dict]) -> list[str]:
    return [b["input"].get("query", "")
            for e in events if e["event"] == "model_call"
            for b in e["content"] if b.get("type") == "server_tool_use" and b.get("name") == "web_search"]


def tool_calls(events: list[dict], tool: str) -> list[dict]:
    return [e for e in events if e["event"] == "tool_call" and e["tool"] == tool]


def title_words(title: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9₹%]+", title.lower()) if len(w) > 2}


# ---------------------------------------------------------------------------
# The checks. Each one answers one question about the run.
# ---------------------------------------------------------------------------
def check_topic_count(record, events):
    n, want = len(record["report"]["topics"]), record["n_requested"]
    return Check("topic_count", "pass" if n == want else "fail", f"{n} of {want}")


def check_audience(record, events):
    wrong = [f"#{i} {t['audience']}" for i, t in enumerate(record["report"]["topics"], 1)
             if t["audience"] != "retirees"]
    return Check("audience_retirees", "fail" if wrong else "pass", ", ".join(wrong))


def check_title_length(record, events):
    long = [f"#{i} ({len(t['title'].split())} words)" for i, t in enumerate(record["report"]["topics"], 1)
            if len(t["title"].split()) > MAX_TITLE_WORDS]
    return Check("title_length", "fail" if long else "pass", ", ".join(long))


def check_compliance(record, events):
    hits = []
    for i, t in enumerate(record["report"]["topics"], 1):
        text = " ".join([t["title"], t["hook"], t["angle"]]).lower()
        hits += [f"#{i} '{m.group(0)}'" for p in BANNED_PHRASES for m in [re.search(p, text)] if m]
    return Check("compliance_phrases", "fail" if hits else "pass", ", ".join(hits))


def check_rupees_only(record, events):
    hits = [f"#{i}" for i, t in enumerate(record["report"]["topics"], 1)
            if re.search(FOREIGN_CURRENCY, " ".join([t["title"], t["hook"], t["angle"]]).lower())]
    return Check("rupees_only", "fail" if hits else "pass", ", ".join(hits))


def check_sources_from_search(record, events):
    """Prompt rule 4: only URLs that came from search results. Catches invented URLs,
    and URLs copied from somewhere else (like the calendar)."""
    found = search_results(events)
    missing = [f"#{i} {url}" for i, t in enumerate(record["report"]["topics"], 1)
               for url in t["sources"] if url not in found]
    total = sum(len(t["sources"]) for t in record["report"]["topics"])
    return Check("sources_from_search", "fail" if missing else "pass",
                 f"{total - len(missing)}/{total} found" + (": not found " + ", ".join(missing) if missing else ""))


def check_timely_backed(record, events):
    """Prompt rule 5: 'breaking' needs a fresh source; 'this_week' needs at least one source."""
    found = search_results(events)
    problems = []
    for i, t in enumerate(record["report"]["topics"], 1):
        if t["timeliness"] == "this_week" and not t["sources"]:
            problems.append(f"#{i} this_week with no source")
        if t["timeliness"] == "breaking":
            ages = [found.get(u) for u in t["sources"]]
            if not any(a is not None and a <= BREAKING_MAX_AGE_DAYS for a in ages):
                problems.append(f"#{i} breaking, no source <= {BREAKING_MAX_AGE_DAYS} days old")
    return Check("timely_backed", "fail" if problems else "pass", ", ".join(problems))


def check_memory_used(record, events):
    calls = tool_calls(events, "get_past_topics")
    run_start = next((e for e in events if e["event"] == "run_start"), {})
    offered = any(t.get("name") == "get_past_topics" for t in run_start.get("tools", []))
    if not offered:
        return Check("memory_called", "skip", "this prompt version had no memory tool")
    return Check("memory_called", "pass" if calls else "fail", f"{len(calls)} call(s)")


def check_no_title_repeats(record, events):
    """Only catches near-identical WORDING against the memory the agent was shown.
    'Same idea, different words' needs judgement: that's Step 6."""
    calls = tool_calls(events, "get_past_topics")
    if not calls:
        return Check("no_title_repeats", "skip", "memory not read in this run")
    past = json.loads(calls[0]["output"])["topics"]
    repeats = []
    for i, t in enumerate(record["report"]["topics"], 1):
        new = title_words(t["title"])
        for p in past:
            old = title_words(p["title"])
            overlap = len(new & old) / max(1, min(len(new), len(old)))
            if overlap >= REPEAT_OVERLAP:
                repeats.append(f"#{i} ~ past #{p['id']} ({overlap:.0%})")
    return Check("no_title_repeats", "fail" if repeats else "pass", ", ".join(repeats))


def check_no_wasted_searches(record, events):
    """The same query twice is a paid search that taught the model nothing new."""
    queries = search_queries(events)
    dupes = sorted({q for q in queries if queries.count(q) > 1})
    return Check("no_wasted_searches", "fail" if dupes else "pass",
                 f"{len(queries)} searches" + (", repeated: " + "; ".join(dupes) if dupes else ""))


def check_cost(record, events):
    cost = record["cost_usd"]
    return Check("cost_under_budget", "pass" if cost <= MAX_COST_USD else "fail",
                 f"${cost:.3f} (budget ${MAX_COST_USD:.2f})")


CHECKS = [check_topic_count, check_audience, check_title_length, check_compliance, check_rupees_only,
          check_sources_from_search, check_timely_backed, check_memory_used, check_no_title_repeats,
          check_no_wasted_searches, check_cost]


def grade(record: dict, events: list[dict]) -> list[Check]:
    """Run every check on one run. A check that crashes is a failed check, not a crashed eval."""
    results = []
    for check in CHECKS:
        try:
            results.append(check(record, events))
        except Exception as e:
            results.append(Check(check.__name__.removeprefix("check_"), "fail", f"check crashed: {e!r}"))
    return results


def grade_run_file(path: Path) -> tuple[dict, list[Check]] | None:
    record = json.loads(path.read_text(encoding="utf-8"))
    trace = Path(record.get("trace_file", ""))
    if record.get("kind") != "agent" or not trace.is_file():
        return None  # baseline runs and runs from before Step 3 have no trace to check against
    return record, grade(record, load_trace(trace))


ICONS = {"pass": "✅", "fail": "❌", "skip": "·"}

if __name__ == "__main__":
    paths = [Path(p) for p in sys.argv[1:]] or sorted(RUNS_DIR.glob("*.json"))
    for path in paths:
        graded = grade_run_file(path)
        if graded is None:
            continue
        record, results = graded
        passed = sum(r.status == "pass" for r in results)
        applicable = sum(r.status != "skip" for r in results)
        print(f"\n{path.name}  ({record['prompt_version']}, {record['today']})  {passed}/{applicable} passed")
        for r in results:
            print(f"  {ICONS[r.status]} {r.name:<20} {r.detail}")
