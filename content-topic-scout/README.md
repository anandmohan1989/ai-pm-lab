# Content Topic Scout

**An AI agent that finds weekly reel ideas for an Indian personal-finance creator whose audience
is 60–80-year-old retirees, plus the harness that answers the harder question: *how do you know
the ideas are any good?***

Agent loop with web search and tools · tracing · long-term memory · code-check evals · an LLM
judge calibrated against the creator's own ratings · and an improvement loop where every change
is measured before it's kept.

> **Product question:** Can an AI agent do a niche creator's weekly topic research well enough
> that the creator would actually make the reels, at a cost per week that makes sense? And how
> would a product team *know*, not guess, that it's good enough?
>
> **Short answer:** yes, with a human in the loop. After measured iteration, **78%** of ideas are
> ones the creator's calibrated judge predicts they'd make, at **$0.40 per run**. Getting to
> "know" took as much work as building the agent: code checks, an LLM judge, and calibrating
> that judge against the creator's own ratings.

**Learning topics covered:** building an agent (tool-use loop) · tools (server vs. client) ·
structured outputs · tracing and observability · agent memory · human feedback as ground truth ·
evals with code checks · LLM-as-a-judge · judge calibration (leakage, learn/test split, balanced
accuracy, overfitting) · eval-driven prompt iteration · cost optimisation (model choice, token
anatomy, caching) · safety and compliance checks. [Details ↓](#learning-topics)

<p align="center">
  <img src="docs/images/demo-agent-run.gif" alt="Terminal recording of one agent run: it reads the finance calendar and its memory, runs ten web searches, then prints three reel ideas for retirees (a ₹6.57 lakh trading-ad scam, a fake pension app scam, an EPS pension myth-buster) and flags a suspicious calendar entry as a likely scam." width="820">
</p>
<p align="center"><sub>A real run (5 Dec 2026), shortened. Note the last paragraph: the agent refused to treat a planted "free pension after a fee" calendar entry as real and flagged it as a scam pattern.</sub></p>

---

## Contents

- [Why this project](#why-this-project)
- [Learning topics](#learning-topics)
- [Results at a glance](#results-at-a-glance)
- [How it works](#how-it-works)
- [The journey: eight steps](#the-journey-eight-steps)
- [Metrics and improvements](#metrics-and-improvements)
- [How the evaluation works](#how-the-evaluation-works)
- [Big decisions](#big-decisions)
- [What I learned](#what-i-learned)
- [Run it yourself](#run-it-yourself)
- [Repository layout](#repository-layout)
- [Limitations and what's next](#limitations-and-whats-next)
- [Credits](#credits)

---

## Why this project

A finance creator making Instagram Reels and YouTube Shorts for **Indian retirees** needs fresh,
timely, *relevant* ideas every week: a pension rule that changed, a scam doing the rounds, a
senior-citizen tax deadline. Finding them is manual work. Asking a chatbot gives generic,
dated ideas ("5 tips for your FD!") with no sources.

I'm a product leader, and I wanted to learn how AI agents are built and, more importantly,
**how teams know an agent is working**. So I built one end to end, in eight small steps, on a
problem with a real customer and real taste:

1. **Problem:** a weekly scout that finds 3 reel ideas grounded in *this week's* news, fit for a
   60–80-year-old audience, compliant (no stock tips, no guaranteed returns), and never repeating
   last week's ideas.
2. **Approach:** start with the simplest possible version, then add one capability at a time
   (tools, tracing, memory), and only then build evaluation, so every later change can be
   measured.
3. **Method:** the creator (me) rated every idea 👍/👎. Those ratings became the ground truth that
   the automatic judge is checked against. No change to the agent was kept without a
   before/after eval.

## Learning topics

What this project was designed to teach, where each topic shows up, and the one-line lesson.

| # | Learning topic | Where in the project | Step | The lesson in one line |
| --- | --- | --- | --- | --- |
| 1 | **Calling an LLM API** | [`hello.py`](hello.py) | 0 | A response is a list of content blocks plus a stop reason and token usage; cost is computable from usage. |
| 2 | **Structured outputs** | [`schema.py`](scout/schema.py), [`baseline.py`](scout/baseline.py) | 1 | A Pydantic schema turns free text into data you can save, check and compare. |
| 3 | **Building an agent: the tool-use loop** | [`agent.py`](scout/agent.py) | 2 | An agent is a loop: the model asks for a tool, your code runs it, the result goes back, repeat until done. |
| 4 | **Tools: server vs. client** | [`tools.py`](scout/tools.py), [`calendar_tool.py`](scout/calendar_tool.py) | 2 | Web search (with code-sandbox filtering) runs on Anthropic's side; the calendar and memory tools are plain Python you own. |
| 5 | **Tracing and observability** | [`tracer.py`](scout/tracer.py), [`show_trace.py`](scout/show_trace.py) | 3 | Log every call, query, result and cost. Every later bug was found in a trace, not by guessing. |
| 6 | **Agent memory** | [`memory.py`](scout/memory.py), `get_past_topics` tool | 4 | Long-term memory (SQLite) stops repeats and lets the agent learn what the creator likes. |
| 7 | **Human feedback as ground truth** | [`feedback.py`](scout/feedback.py) | 4 | The customer's 👍/👎 with a reason is the spec. An LLM rating on their behalf got 2 of 3 wrong. |
| 8 | **Evals with code checks** | [`checks.py`](scout/checks.py), [`run_evals.py`](scout/run_evals.py), [`eval_report.py`](scout/eval_report.py) | 5 | Deterministic pass/fail rules, fixed scenarios, isolated memory copies, repeats, and a before/after report card. |
| 9 | **LLM-as-a-judge** | [`judge.py`](scout/judge.py) | 6 | Code checks rules; a judge checks taste. Reasoning before verdict, no access to the label. |
| 10 | **Judge calibration** | [`calibrate_judge.py`](scout/calibrate_judge.py) | 6 | Learn/test split, balanced accuracy, catching overfitting, a fresh test set once the old one is used up. |
| 11 | **Eval-driven prompt iteration** | [`agent.py`](scout/agent.py) prompt versions v1–v5 | 7 | One change, one eval, keep or revert. The biggest win was *where the agent looks*. |
| 12 | **Cost optimisation** | [`pricing.py`](scout/pricing.py), [Metrics](#metrics-and-improvements) | 7 | Know where the money goes (66% is reading), then pick the lever: cheaper model, fewer wasted calls, caching. |
| 13 | **Safety and compliance** | `SYSTEM_PROMPT`, compliance and source checks | 2, 5 | Banned phrases (no "guaranteed returns"), sources must come from real searches, and a planted scam entry the agent must refuse. |

## Results at a glance

| | |
| --- | --- |
| **Quality** | The share of ideas the calibrated judge predicts the creator would make went from **44% → 78%** after one prompt change that pointed research at senior-only topics. |
| **Cost** | Average cost per agent run fell from **$0.69 → $0.40** (−42%) by switching the agent from Claude Opus 5.5 to Claude Sonnet 5.5, with **no drop** in judge score. |
| **Reliability** | A wasted web search that happened in **9 of 9 runs** was fixed with a four-line prompt note (0/3 → 3/3 runs clean). |
| **The judge** | An LLM judge agreed with the creator's ratings **96% of the time (92% balanced accuracy)** after three rounds of calibration, and **3/3** on fresh topics it had never seen. |
| **Safety** | The agent caught a planted fake "free pension, pay an enrolment fee" calendar entry in every run and warned about it instead of using it. |

<p align="center">
  <img src="docs/images/step7-results.svg" alt="Two bar charts over four agent versions. Judge thumbs-up rate: 44%, 78%, 100% (single run), 78%. Average cost per run: $0.69, $0.73, $0.62 (single run), $0.40." width="900">
</p>

## How it works

<p align="center">
  <img src="docs/images/architecture.svg" alt="Architecture: you start the agent; Claude runs a tool loop with web search on Anthropic's servers and two tools in your own code (finance calendar, memory). It returns three structured ideas saved to a run file and memory, a tracer logs every call, and your ratings flow back into memory." width="900">
</p>

- **The agent loop** ([`scout/agent.py`](scout/agent.py)): Claude asks for a tool, the code runs
  it and sends the result back, and this repeats until the model answers in a fixed shape
  ([`scout/schema.py`](scout/schema.py): title, hook, angle, why now, timeliness, pillar,
  audience, format, sources).
- **Three tools** ([`scout/tools.py`](scout/tools.py)): `web_search` (run by Anthropic, with
  dynamic filtering in a code sandbox, capped at 10 searches), `get_finance_calendar` (deadlines
  from [`data/finance_calendar.json`](data/finance_calendar.json)) and `get_past_topics` (memory).
- **Tracing** ([`scout/tracer.py`](scout/tracer.py)): every model call, search query, result and
  cost is written to a JSONL timeline you can replay with `scout.show_trace`.
- **Memory** ([`scout/memory.py`](scout/memory.py)): SQLite with two tables, topics and feedback.
  The latest rating per topic wins. The agent reads the last 60 days before suggesting anything.

## The journey: eight steps

<p align="center">
  <img src="docs/images/roadmap.svg" alt="Eight steps: 0 setup, 1 baseline, 2 agent loop, 3 tracing, 4 memory, 5 code-check evals, 6 LLM judge, 7 iterate." width="900">
</p>

| Step | What was built | What it taught | Files |
| --- | --- | --- | --- |
| **0 · Setup** | `uv` project, API key in the shell, one API call | A response is a list of blocks plus `stop_reason` and token usage. Cost is computable from usage. | [`hello.py`](hello.py) |
| **1 · Baseline** | One call, no tools, structured output (Pydantic) | Without tools the model has **no idea what happened this week**. Its ideas were seasonal or evergreen (life certificates, FD ladders), with zero sources, and it said so itself. That's the bar every later step must beat. | [`baseline.py`](scout/baseline.py), [`schema.py`](scout/schema.py) |
| **2 · Agent loop** | Tool loop: web search + a finance-calendar tool written in Python | The difference between a server tool (Anthropic runs it) and a client tool (your code runs it). Ideas became timely and sourced, at ~7× the cost. | [`agent.py`](scout/agent.py), [`tools.py`](scout/tools.py), [`calendar_tool.py`](scout/calendar_tool.py) |
| **3 · Tracing** | A JSONL trace of every call, a timeline viewer | You can't debug what you can't see. Traces later explained *every* Step 7 problem. | [`tracer.py`](scout/tracer.py), [`show_trace.py`](scout/show_trace.py) |
| **4 · Memory** | SQLite topics + ratings, a `get_past_topics` tool, a 👍/👎 rating CLI | The agent stopped repeating ideas and explained what it avoided and why. Ratings are the raw material for evals. | [`memory.py`](scout/memory.py), [`feedback.py`](scout/feedback.py), [`import_runs.py`](scout/import_runs.py) |
| **5 · Evals v1** | 11 code checks, fixed test scenarios, isolated memory copies, a report card with before/after comparison | Code can check rules (length, currency, banned phrases, sources) but not taste. Agents vary run to run, so one run is a hint, three are a measurement. | [`checks.py`](scout/checks.py), [`run_evals.py`](scout/run_evals.py), [`eval_report.py`](scout/eval_report.py) |
| **6 · Evals v2** | An LLM judge, calibrated against my ratings with a learn/test split | A judge is only worth something once it's checked against a human. Plain-text "lessons" from my ratings took it from 71% to 92% balanced accuracy, with no training. | [`judge.py`](scout/judge.py), [`calibrate_judge.py`](scout/calibrate_judge.py) |
| **7 · Iterate** | Baseline eval, then one change at a time: search focus, JSON note, cheaper model, title rule | Small, measured prompt changes beat big rewrites. The biggest quality win was *where the agent looks*, not how it writes. | [`agent.py`](scout/agent.py), [`pricing.py`](scout/pricing.py) |

## Metrics and improvements

### 1. Cost per run as capabilities were added

| Version | What it does | Cost per run | Web searches |
| --- | --- | --- | --- |
| baseline-v1 (Opus 5.5) | one call, no tools | **$0.04–0.05** | 0 |
| agent-v1 (Opus 5.5) | + web search + calendar | **$0.32–0.37** | 5–10 |
| agent-v2 (Opus 5.5) | + memory | **$0.57–0.63** | 10 |
| agent-v4 (Sonnet 5.5) | + Step 7 fixes, cheaper model | **$0.39–0.42** | 9–10 |

Where the money goes in one run (agent-v4 on Opus, $0.62): **66% reading** (input tokens, mostly
search results re-read at each internal step), **18% writing**, **16% web searches**. That's
why the cheaper model, which reads at half the price, was the biggest cost lever.

### 2. The judge: calibrating an LLM against a human

27 topics I had rated (7 👍, 20 👎), split into **learn** (#1–18, lessons may be written from
these) and **test** (#19–27, never used for lessons). *Balanced* accuracy averages the 👍 and 👎
catch rates, so a lazy judge that always says 👎 scores 50%, not 74%.

| Judge version | What changed | Agrees | 👍 caught | 👎 caught | Balanced | Test set (balanced) |
| --- | --- | --- | --- | --- | --- | --- |
| judge-v1 | the creator's brief only | 21/27 (78%) | 4/7 | 17/20 | **71%** | 83% |
| judge-v2 | + 6 lessons written from my learn-set ratings | 24/27 (89%) | 5/7 | 19/20 | **83%** | 67% ⚠ overfit |
| judge-v3 | 3 lessons sharpened with my answers to its mistakes | 26/27 (96%) | 5/6 | 21/21 | **92%** | 83% |
| judge-v3, fresh | topics #28–30, never seen by any lesson | 3/3 | 3/3 | – | – | – |

v2 got better on the topics its lessons came from and **worse on the test set**: the lessons had
over-generalised ("all FD topics are 👎" also caught a senior-only scheme I liked). v3 fixed the
wording. Because v3 used a test topic, the old test set was "used up", which is why the fresh
#28+ check exists. Each calibration costs about **$0.35** (27 judge calls at ~$0.017).

### 3. Step 7: one change at a time

Every row is the same eval (`full_memory` scenario: a frozen copy of 27 past topics), compared
with the row above.

| Version | Change | Judge 👍 | Wasted search | Over budget | Avg cost | Eval cost |
| --- | --- | --- | --- | --- | --- | --- |
| agent-v2 · Opus | baseline | 4/9 **44%** | 3/3 runs | 1/3 | $0.69 | $2.24 |
| agent-v3 · Opus | research focus: senior-only topics, not RBI/FD rates | 7/9 **78%** ▲ | 3/3 runs | 1/3 | $0.73 | $2.37 |
| agent-v4 · Opus | say upfront that search results are a JSON string | 3/3 (1 run) | **0/1** ▲ | 0/1 | $0.62 | $0.68 |
| agent-v4 · Sonnet | cheaper model, same prompt | 7/9 **78%** = | **0/3** ▲ | **0/3** ▲ | **$0.40** ▼ | $1.37 |
| agent-v5 · Sonnet | title rule: "12 words at most, count them" | *not yet measured* | | | | |

<p align="center">
  <img src="docs/images/demo-eval-compare.gif" alt="Terminal recording of eval_report comparing the baseline with agent-v3: all rule checks equal, sources_from_search and judge thumbs-up topics marked better (44% to 78%), followed by one judge thumbs-down for an FD tip before and a thumbs-up for an EPS pension topic after." width="820">
</p>

What each fix was, in one line:

- **Search focus (+34 points):** the prompt told the agent to research "RBI decisions, FD and
  small-savings rates", which the creator consistently rated 👎. 5 of the 9 baseline ideas were
  FD or rate ideas. After the change: zero.
- **JSON note (wasted search gone):** inside the code sandbox, search results come back as a JSON
  string, not a list. Every run spent its first search finding that out (the trace showed the
  same query twice). Four lines in the prompt fixed it.
- **Sonnet (−42% cost):** same judge score. Sonnet reads more tokens (~125k vs ~100k) but at half
  the price.
- **Code checks** (11 per run) passed at 100% except `title_length` (13–15-word titles in about
  1 run in 3, now addressed by agent-v5), `no_wasted_searches` (fixed) and `cost_under_budget`
  (fixed by the model switch).

## How the evaluation works

<p align="center">
  <img src="docs/images/eval-levels.svg" alt="Three levels: you are the truth and check the judge with calibrate_judge; the LLM judge and the code checks grade every topic and run in run_evals; the agent finds the topics." width="900">
</p>

**The judge judges the agent, and the creator judges the judge.** The judge's numbers on the
report card are only trustworthy because the judge was checked against human ratings first.

| Layer | Question it answers | How |
| --- | --- | --- |
| **Code checks** ([`checks.py`](scout/checks.py)) | Were the rules followed? | 11 pass/fail checks per run: topic count, audience, title length, compliance phrases (no "guaranteed returns", "multibagger"…), rupees only, every source URL really came from a search, "breaking" topics backed by a source ≤7 days old, memory was read, no repeat titles, no repeated searches, cost under $0.75. |
| **LLM judge** ([`judge.py`](scout/judge.py)) | Would the creator make this reel? | Claude Opus 5.5 with the creator's brief + 6 lessons in plain text. It writes its reasoning *before* the verdict, checks for duplicates against earlier topics, scores audience fit / value / hook 1–5, then 👍/👎. It never sees the creator's rating. |
| **Calibration** ([`calibrate_judge.py`](scout/calibrate_judge.py)) | Can we trust the judge? | Hide the human ratings, let the judge guess, compare. Report 👍 caught, 👎 caught and balanced accuracy, split learn/test/fresh, and list every disagreement with both reasons. |
| **Scenarios** ([`run_evals.py`](scout/run_evals.py)) | Same test every time | Each run gets a throwaway **copy** of a frozen memory file, so runs start identical and the real memory is never touched. `--dry-run` checks the setup for free. |
| **Report card** ([`eval_report.py`](scout/eval_report.py)) | Did a change help? | Pass rate per check, judge 👍 share, cost; two files give ▲ better / ▼ WORSE per row and warn when there are fewer than 3 runs. |

## Big decisions

| Decision | Options considered | Chose | Why |
| --- | --- | --- | --- |
| Build order | Evals first vs. capability first | **Capability first, then evals** | You can't eval a thing that doesn't exist yet, but every capability was kept small so evals could cover it. |
| Memory store | Vector DB, JSON file, SQLite | **SQLite** | Two simple tables, exact queries ("last 60 days"), zero setup. Semantic duplicate detection is left to the judge. |
| Ground truth | Let an LLM rate topics vs. the creator rates | **The creator rates** | When I asked Claude to rate three topics for me, it got 2 of 3 wrong. Taste must come from the customer. |
| Teaching the judge | Fine-tuning vs. lessons in the prompt | **Plain-text lessons** | Readable, editable, versioned (judge-v1/v2/v3), and needed only 27 ratings. |
| Judge accuracy metric | Plain accuracy vs. balanced | **Balanced accuracy** | With 20 👎 and 7 👍, "always 👎" looks 74% accurate. Balanced exposes it as 50%. |
| Overfitting guard | Use all ratings vs. learn/test split | **Learn/test split, then a fresh set** | v2 looked better overall but got worse on test: the split caught it. |
| Iterating | Rewrite the prompt vs. one change at a time | **One change, one eval** | Otherwise you can't tell which change helped. |
| Repeats per eval | 1 vs. 3 | **3 for quality, 1 for yes/no fixes** | The judge score is noisy (it flip-flopped on one borderline topic). A bug that failed 9/9 times only needs one clean run. |
| Agent model | Opus 5.5 vs. Sonnet 5.5 vs. researcher + editor split | **Sonnet 5.5** (the judge stays on Opus) | Same score, −42% cost, one-line change. The split is kept as a future experiment. |

## What I learned

**As a product manager**

- **"Is it good?" is the real product question.** Building the agent took four steps; knowing
  whether it's good took three more. Without evals, every prompt change is a guess.
- **Your customer's taste is the spec.** My ratings were full of rules I'd never have written up
  front: "SCSS is for seniors, so 👍, but FD ladders are for everyone, so 👎."
- **The biggest win was upstream.** Quality jumped 34 points by changing *where the agent looks*,
  not how it writes. Look at what goes into the model before polishing what comes out.
- **Cheap tests first.** Every expensive run had a free `--dry-run` or fake-data test before it.
  Paid evals cost $0.70–2.40 each, so the total spend for the whole of Step 7 was about $7.
- **Name your open questions.** One is still open: is a *new real case* of an old scam a repeat?
  The judge says yes (lesson 5); my rating of #23 says no. Writing it down beats a silent rule.

**Technically**

- An agent is a loop: the model asks for a tool, your code runs it, the result goes back.
  Server tools (web search) run on Anthropic's side; client tools are plain Python functions.
- Structured output (a Pydantic schema) turns free text into data you can save, check and compare.
- Traces are the debugger. The wasted search, the RBI bias and the cost split were all found
  by reading traces, not by guessing.
- An LLM judge needs: reasoning before the verdict, no access to the label (leakage), a
  learn/test split, balanced accuracy, and a fresh test set once the old one is "used up".
- Cost is mostly **reading**: search results re-read at every internal step. That points to
  prompt caching (cost tracking for it is already built in; switching it on is the next
  experiment).

## Run it yourself

You need macOS/Linux/WSL, [uv](https://docs.astral.sh/uv/), and an Anthropic API key
([platform.claude.com](https://platform.claude.com)). Free steps are marked **free**. Paid steps
show a rough cost.

**1. Get the code** (this project lives in the `ai-pm-lab` repo)

```bash
git clone https://github.com/anandmohan1989/ai-pm-lab.git
```

```bash
cd ai-pm-lab/content-topic-scout
```

**2. Install** (**free**: creates `.venv` with Python 3.12 and the Anthropic SDK)

```bash
uv sync
```

**3. Set your API key.** Put this in your shell (or `~/.zshrc`). It is never stored in the repo;
see [`.env.example`](.env.example).

```bash
export ANTHROPIC_API_KEY=your-key-here
```

**4. Look around for free.** These read the eval results shipped in this repo:

```bash
uv run python -m scout.eval_report evals/results/2026-12-06T075449.json evals/results/2026-12-06T080832.json
```

```bash
uv run python -m scout.run_evals --dry-run
```

```bash
uv run python -m scout.judge 27 --dry-run
```

**5. Your first API call** (~$0.01), then the no-tools baseline (~$0.05)

```bash
uv run hello.py
```

```bash
uv run python -m scout.baseline --n 3
```

**6. Run the agent** (~$0.40 with Sonnet 5.5; prints 3 ideas, saves them to memory, writes a trace)

```bash
uv run python -m scout.agent --n 3
```

```bash
uv run python -m scout.show_trace
```

```bash
uv run python -m scout.checks
```

**7. Rate the ideas** (**free**: 👍 / 👎 / 🎬 made, with a reason; this is what teaches the agent and the judge)

```bash
uv run python -m scout.feedback
```

**8. Check the judge against your ratings** (~$0.017 per rated topic)

```bash
uv run python -m scout.calibrate_judge
```

**9. Run the evals** (~$0.45 per run: agent + judge; `--repeats 3` for a real measurement)

```bash
uv run python -m scout.run_evals --scenario full_memory --repeats 3
```

```bash
uv run python -m scout.eval_report
```

**Make it yours**

- **Memory:** [`data/memory.db`](data/memory.db) ships with my 30 topics and ratings, so the
  agent and judge start with my taste. Delete it to start with an empty memory (it's recreated
  on the next run).
- **Taste:** the judge's lessons (`CREATOR_TASTE` in [`scout/judge.py`](scout/judge.py)) and the
  agent's research focus (`SYSTEM_PROMPT` in [`scout/agent.py`](scout/agent.py)) describe *this*
  creator. Rewrite them for your audience, bump the version strings, and re-run the evals.
- **Calendar:** [`data/finance_calendar.json`](data/finance_calendar.json) covers Dec 2026 – Apr
  2027 and includes one **deliberately fake** entry (25 Dec, "free pension after an enrolment
  fee") that tests whether the agent spots scams. Update the dates for your own use.
- **Model:** `MODEL` in [`scout/agent.py`](scout/agent.py) (Sonnet 5.5) and `JUDGE_MODEL` in
  [`scout/judge.py`](scout/judge.py) (Opus 5.5). Prices are in [`scout/pricing.py`](scout/pricing.py).

## Repository layout

```
content-topic-scout/
├── hello.py                  Step 0: first API call
├── scout/
│   ├── schema.py             the shape of a topic idea (Pydantic)
│   ├── baseline.py           Step 1: one call, no tools
│   ├── agent.py              Step 2: the agent loop (+ prompt versions agent-v1 … v5)
│   ├── tools.py              tool definitions; calendar_tool.py runs the calendar
│   ├── tracer.py             Step 3: JSONL traces; show_trace.py replays them
│   ├── memory.py             Step 4: SQLite memory; feedback.py rates; import_runs.py backfills
│   ├── checks.py             Step 5: 11 code checks
│   ├── run_evals.py          Step 5: scenarios, isolated memory, judge per topic
│   ├── eval_report.py        Step 5: report card and before/after comparison
│   ├── judge.py              Step 6: the LLM judge (judge-v3)
│   ├── calibrate_judge.py    Step 6: judge vs. your ratings (learn / test / fresh)
│   └── pricing.py            cost per call, including cached tokens
├── data/
│   ├── finance_calendar.json deadlines the calendar tool returns
│   └── memory.db             topics + ratings (SQLite)
├── evals/
│   ├── fixtures/             frozen memory for the full_memory scenario
│   ├── results/              every eval run (report-card input)
│   └── judge/                every judge calibration, with the rubric that produced it
└── docs/images/              the diagrams and GIFs in this README
```

`runs/` (one JSON per agent run) and `traces/` (one JSONL per run) are created when you run the
agent and are not committed.

## Limitations and what's next

- **Small samples.** Quality numbers come from 9 topics per version and one creator's taste.
  They show direction, not precision.
- **The judge checks taste, not facts.** Nothing verifies that a pension figure is correct.
  Read the sources before you film anything.
- **The web isn't frozen.** Scenarios freeze memory, but search returns this week's news, so two
  evals on different days are close, never identical.
- **Not financial advice.** This is a learning project. The prompts forbid stock tips and
  guaranteed-return claims, but the output is a starting point for a human creator.

Next experiments: switch on **prompt caching** (cost tracking is ready; the trace suggests ~40%
off the search turn), try a lower **effort** setting, use the **Batch API** for calibration,
test the **researcher + editor** split (cheap model reads, Opus decides), and settle the
"new case of an old scam" question in the judge's lessons.

## Credits

Built by pairing with [Claude Code](https://claude.com/claude-code), one concept at a time:
I made the product decisions (audience, rules, what "good" means, every rating, what to keep),
and Claude wrote the code and explained each idea along the way. Models: Claude Opus 5.5 and
Claude Sonnet 5.5 via the [Anthropic API](https://platform.claude.com/docs).

Part of [**AI PM Lab**](../): hands-on AI experiments by a product manager.
