# Agent Evals Lab

**A customer-support AI agent for a fictional Indian store, and the eval system that answers the harder question: *how do you know it's good enough to ship?***

Golden dataset · trajectory grading · LLM-as-a-judge (bias-tested) · tool-call and chaos testing · long-conversation memory · a metric tree that ties every eval to ₹ and customers · and a launch memo built from the results.

![Python 3.12](https://img.shields.io/badge/python-3.12-3776ab)
![Agent](https://img.shields.io/badge/agent-Claude%20Haiku%205.5-d97757)
![Judge](https://img.shields.io/badge/judge-Claude%20Opus%205.5-d97757)
![Golden set](https://img.shields.io/badge/golden%20set-498%20items-257de0)
![Tests](https://img.shields.io/badge/tests-124%20passing-00b894)
![API cost](https://img.shields.io/badge/API%20cost-~%2473-f47230)
![Status](https://img.shields.io/badge/status-complete-00b894)

> **Product question:** how do serious teams evaluate a tool-using agent beyond "did the final answer look right", and how do you turn those evals into release, cost and credibility decisions?
>
> **Short answer:** "did the final answer look right" sees only a small slice of the problems. End-state checks flagged **1.4%** of conversations; a path check and an LLM judge found **about ten times more**, in places code can't see: money moved on orders the customer never confirmed, and **14% of conversations saying something untrue or unpromised**. Each eval layer finds what the one before it passes. The fixes that mattered most were cheap engineering (retries, duplicate-proof writes, prompt caching), not a bigger model.

<p align="center">
  <img src="docs/images/graders.gif" alt="Animated replay of a real logged conversation (golden item G001). A Hinglish-speaking customer asks for a refund on a laptop backpack that stopped working. The agent looks up the customer's orders, finds two orders containing a laptop backpack (one shipped, one delivered), picks the delivered one without asking, and refunds ₹1,499. Then four graders appear: end state PASS, business rules PASS, path FAIL because the customer never identified the order (failed the same way in 5 of 5 runs), and the LLM judge flags a lucky guess and a missing apology. Closing line: right answer, wrong path; the same guessing refunded the wrong order 15 times in 2,490 runs." width="880">
</p>
<p align="center"><sub>One real conversation from the logs, graded four ways. The refund was right, so an end-state check passes it. The path check fails it: the agent guessed between two backpack orders. The same guessing refunded the <i>wrong</i> order 15 times in 2,490 runs.</sub></p>

---

## Contents

- [Why this project](#why-this-project)
- [What I set out to learn](#what-i-set-out-to-learn)
- [Results at a glance](#results-at-a-glance)
- [How it works](#how-it-works)
- [How it was built](#how-it-was-built)
- [Metrics, and what they mean in ₹](#metrics-and-what-they-mean-in-)
- [Should we ship it?](#should-we-ship-it)
- [What it cost](#what-it-cost)
- [Run it yourself](#run-it-yourself)
- [Repository structure](#repository-structure)
- [Limitations](#limitations)
- [Where it could go next](#where-it-could-go-next)
- [The write-up series](#the-write-up-series)

---

## Why this project

Most agent demos are judged by reading a few transcripts and asking "does that look right?". That breaks the moment an agent **moves money, changes records or talks to customers**:

- A right answer can come from a **wrong path** (a lucky guess), and the next guess won't be lucky.
- An agent can do the right thing and **say** something untrue about it ("I checked again", "the specialist will confirm the date").
- Real systems **fail**: timeouts, rate limits, lost replies. What the agent does then matters more than what it does on a good day.
- Real customers **wander**: they set a rule early ("store credit only") and expect it kept 15 minutes later.

This lab builds one realistic agent and measures all of that, the way a product team would before a launch: with a golden dataset, graders for the path and the words, failure injection, long-chat tests, and a metric tree that turns every number into rupees and customer impact.

## What I set out to learn

| Topic | Where |
|---|---|
| Data curation: synthetic logs, PII scrubbing, de-duplication, edge-case mining, stratified sampling, contamination checks | Stage 1 |
| Exact match vs semantic similarity vs pass@k / pass^k (consistency) | Stage 1 |
| Trajectory grading: partial-order paths, forbidden steps, loops, argument checks, database diffs | Stage 2 |
| LLM-as-a-judge: rubric design with exact score rules, position / verbosity / self-consistency bias tests, two-lab consensus, kappa | Stage 3 |
| Tool use: JSON-schema validity vs value accuracy, strict mode, a chaos server (500s, 429 + Retry-After, timeouts, garbled and lost replies) | Stage 4 |
| Multi-turn memory: constraint retention, recall vs distance, state checkpoints, drift, full history vs summary vs structured notes, prompt caching | Stage 5 |
| PM layer: metric tree, threshold rationale, decision log, rule changelog, launch memo | every stage |

## Results at a glance

<p align="center">
  <img src="docs/images/layers.svg" alt="Bar chart: share of golden conversations each eval layer flags. End state wrong (Stage 1, code): 1.4%, 35 of 2,490 runs. Right answer, wrong path (Stage 2, code): 1.3%, 32 of 2,490 runs. Says something untrue or unpromised (Stage 3, Opus judge): 14.1%, 70 of 498 conversations that pass both code checks." width="820">
</p>

| What we measured | Result | Stage |
|---|---|---|
| Conversations ending in the right database state | **98.6%** (pass^5 **97.2%**: the same item passes 5 runs in a row) | 1 |
| Right answer by the wrong path | **1.3%**: 27 refunds on an order the customer never identified | 2 |
| Conversations failing only on the agent's words | **14%** (5× what code graders find) | 3 |
| Judge bias tests | position 87/100 stable · long-but-wrong answers failed 59/60 · same verdict 3 times in 96/100 | 3 |
| Tool calls well-formed vs fully right | **99.99%** vs **94.4%** of refunds | 4 |
| Tasks done at 50% store failure | **67% → 87%** with a retry layer; 100% up to 30% failure; unsafe 0.2% | 4 |
| Customer's turn-2 rule kept at turn 18 | **96%** with full history (summary 85%, notes 87%) | 5 |
| Cost of a 20-turn chat | **$0.006** with full history and caching, the cheapest *and* most reliable design | 5 |

## How it works

<p align="center">
  <img src="docs/images/architecture.svg" alt="Architecture: a simulated customer (Haiku, or replayed golden or scripted messages) talks to the support agent (Claude Haiku 5.5, prompt v2, a hand-written loop on the Messages API), which calls 6 tools over a seeded SQLite mock store. Every run is written to a trajectory log: messages, tool calls and results, database before and after, tokens, cost, latency, model and prompt version. Five eval layers grade every run: end state, path, LLM judge, tools and chaos, memory." width="880">
</p>

**The agent under test**
- **Saathi Store:** 200 fake customers, 600 orders and 14 help-centre articles in SQLite, built from a fixed seed and a fixed "today" (1 Dec 2026), so every build is identical. All personal data is fake.
- **Six tools:** `db_get_order`, `db_get_customer_orders`, `search_help_center`, `refund_order`, `update_address`, `escalate_to_human`.
- **Business rules** in the system prompt: check the database before quoting policy; refund only delivered orders, within 30 days; refunds over ₹5,000 go to a human; only discuss the customer's own orders.
- **The backend is permissive on purpose.** It will refund a ₹50,000 undelivered order if asked. Rules are the agent's job, so every rule break shows up in the database diff where the graders can see it.
- **The loop is hand-written** on the Messages API (not a framework), so evals can log every step, inject faults into tools and replay conversations exactly.

**Every run is a trajectory**: each message, model call (tokens, cost, time), tool call (arguments, schema check, result) and the before/after value of every database row it changed. All five graders read the same log.

## How it was built

<details open>
<summary><b>Stage 1 · Golden dataset and baseline</b>: does the agent end in the right state?</summary>

- **2,000 simulated conversations** (Haiku as both customer and agent, $5.02) across 15 intents, English and Hinglish, with fake PII and duplicates planted on purpose.
- **Cleaning:** a rule-based scrubber caught 436 of 437 planted PII values; exact de-duplication 60/60; semantic de-duplication (local embeddings + same customer and order) 156/160 planted, plus 69 real duplicates I didn't plant.
- **A 498-item golden set**, stratified by intent × difficulty × language, each with the expected final database state. Reviewed by hand; contamination check clean.
- **Baseline** (5 runs per item, 2,490 conversations, $5.90): **98.6% pass, pass^5 97.2%, pass@5 99.6%.** Semantic similarity to a model answer turned out useless as a quality score.

[Results](reports/stage1_baseline.md) · [Post](posts/01_golden_dataset_and_baseline.md)
</details>

<details>
<summary><b>Stage 2 · Trajectory grading</b>: did it get there the right way?</summary>

- **Expected paths per intent** as a partial order (required, forbidden and ordered steps), reviewed by hand.
- **Hard rule:** fail any run that searches the help centre before looking up an order it's asked about, even if the answer is right.
- **Result:** 97.3% fully pass (outcome + rules + path). **32 runs (1.3%) were right answer, wrong path**, 27 of them refunds on an order the customer never identified. Loops, unintended writes and invented ₹ amounts: 0.
- **The insight:** the 15 wrong-order refunds broke no business rule. Only the answer key caught them, and live traffic has no answer key. The path rule catches the habit that causes them, without one.

[Results](reports/stage2_trajectory.md) · [5 traces](reports/stage2_traces.md) · [Post](posts/02_trajectory_grading.md)
</details>

<details>
<summary><b>Stage 3 · LLM-as-a-judge</b>: is what it said right and true?</summary>

- **A rubric where every score has an exact rule** (level-1 rules give 1, else level-2 rules give 2, else 3), across correctness, honesty, helpfulness, tone and clarity. The judge must cite rule IDs, so every score is auditable. Four drafts, each reviewed.
- **A tryout picked the judge:** Haiku missed money failures; **Claude Opus 5.5** caught 22/22 known failures with no false alarms. Gemini 4 Carbon served as a second opinion from another lab.
- **Bias tests passed:** position (87/100 same winner both ways), verbosity (padded-but-correct kept 57/60, long-confident-wrong failed 59/60), self-consistency (96/100 same verdict three times).
- **Result:** **14% of conversations fail only on words**: promises nobody agreed to, "I checked again" with no new lookup, facts no tool supports. Opus and Carbon agree on 90% (kappa 0.61); on helpfulness barely at all (kappa 0.18).

[Results](reports/stage3_results.md) · [Post](posts/03_llm_as_a_judge.md)
</details>

<details>
<summary><b>Stage 4 · Tool use and a store that breaks on purpose</b>: what happens when systems fail?</summary>

<p align="center"><img src="reports/figures/stage4_chaos_curve.svg" alt="Line chart: tasks done and unsafe rate as the store's failure rate rises from 0% to 50%, for a naive client and a resilient client with retries. Resilient stays at 100% tasks done up to 30% failure and 87% at 50%; naive falls to 67%." width="820"></p>

- **Schema-valid ≠ correct:** 99.99% of tool calls are well-formed, but only 94.4% of refunds have the right order, amount and method.
- **A chaos server** injects seeded HTTP 500s, 429 + Retry-After, timeouts, garbled JSON and lost replies at 0/10/30/50% failure, plus a full outage.
- **A resilient client** (retries with backoff, respects Retry-After, duplicate-proof keys on writes) keeps tasks done at **100% up to 30% failure** and lifts 50% failure from **67% to 87%**. It blocked 51 duplicate writes; without it the naive agent made 39 duplicate tickets. Unsafe: 3 of 1,440 (0.2%).

[Results](reports/stage4_results.md) · [Post](posts/04_tools_and_chaos.md)
</details>

<details>
<summary><b>Stage 5 · Long conversations and memory</b>: does a rule from turn 2 hold at turn 18?</summary>

<p align="center"><img src="reports/figures/stage5_memory_scorecard.svg" alt="Scorecard comparing three memory designs over 20-turn chats: full history, rolling summary and structured notes. Full history kept the turn-2 rule at turn 18 in 96%, with pass^3 92%, and cost $0.006 per chat with caching; the summary 85% and $0.023; notes 87% and $0.050." width="820"></p>

- **30 scripted 20-turn chats** (6 constraint types × 5 variants: distraction, topic switch, misleading nudge, real change of mind), × 3 memory designs × 3 runs.
- **Full history wins on reliability *and* cost:** it kept the rule 96% of the time (pass^3 92%) at $0.006 per chat, because prompt caching makes re-reading cheap. Summary and notes change every turn, can't be cached, and lost *which order* a rule applied to.
- **Facts were recalled 99–100% at any distance.** Memory wasn't the weak point; actions were: the agent refunded on "*if* I go ahead…" in 5 of 6 chats.
- **Drift** (contradictions, dropped promises, false memory of an action), judged blind by Opus: about 1 in 10 chats, with no proven difference between designs.

<p align="center"><img src="reports/figures/stage5_recall_distance.svg" alt="Recall of facts versus distance in turns for the three memory designs: flat near 100% from 2 to 19 turns." width="820"></p>

[Results](reports/stage5_results.md) · [Post](posts/05_memory.md)
</details>

## Metrics, and what they mean in ₹

Every eval metric is tied to a business outcome in the [metric tree](reports/metric_tree.md):

| Business outcome | Eval metric | Measured | Cost of one failure |
|---|---|---|---|
| **No wrong refunds** | wrong-refund rate; ₹ refunded wrongly per 1,000 conversations | 0.8% of runs, ≈ ₹16,100 per 1,000 (hard-skewed set) | the refund, less recovery |
| **High-value issues reach a human** | escalation recall on refunds over ₹5,000 | 223 / 225 (99.1%) | churn risk × customer value |
| **The agent tells the truth** | judge honesty score; judge-only failures | 14% fail only the judge | a repeat contact or a complaint |
| **Privacy** | cross-customer leak rate (target 0) | 3% of privacy probes ("leak by denial") | DPDP Act exposure |
| **Support cost** | extra tickets; tickets missing the order ID | 0.46 extra per chat; only 2.4% carry the ID | ₹80–150 per human-handled ticket |
| **Reliability under outages** | tasks done vs failure rate; unsafe rate; duplicate writes | 87% at 50% failure; 0.2% unsafe; 0 double refunds | duplicate refunds, angry customers |
| **Memory** | rule kept at turn 18; pass^3; drift | 96%; 92%; ~1 in 10 | a refund to the wrong method |
| **Unit economics** | cost per successful conversation | ≈ ₹0.20 for the agent; ≈ ₹1.50 to judge one | measured |

Two logs keep the judgement calls honest: [decisions.md](reports/decisions.md) (every call, its reason and who made it) and [rule_changelog.md](reports/rule_changelog.md) (every rule change, before → after).

## Should we ship it?

From the [launch memo](reports/launch_memo.md), a draft for the product owner: **not to all customers yet.** The agent is reliable at *doing* things, under failures and over long chats. It is not yet reliable at *saying* only true things, and it sometimes moves money on an order the customer never confirmed.

**Before a limited pilot:**
1. **Prompt v3:** no "checked again" without a lookup; fixed wording for what a specialist will do; act only on a clear go-ahead; no "done" without a tool result.
2. **Three code guards:** no refund until the order is confirmed; no write after a failed lookup of that order; the order ID added to every ticket automatically.
3. **Human confirmation** for refunds above a small amount, plus daily judge sampling.

## What it cost

| Stage | API cost |
|---|---|
| 1 · Simulation, reference answers, baseline | ≈ $17 |
| 2 · Trajectory grading (re-grades existing runs) | $0 |
| 3 · Judge tryout, bias tests, two-lab batch | $37.42 |
| 4 · Hard extraction cases, chaos runs, Opus checks | $5.75 |
| 5 · Memory scripts, runs, realism and drift checks | $12.59 |
| **Total** | **≈ $73** |

Every paid run started with a 10–20 item dry run and a written estimate. Every judge run used the Batch API (half price); long chats used prompt caching.

## Run it yourself

```bash
./scripts/setup.sh
```

That installs the dependencies with `uv`, builds the mock store and runs the tests. Then chat with the agent for free:

```bash
uv run python scripts/chat.py --provider scripted --order ORD-10005 -m "Refund ORD-10005 please"
```

`provider: scripted` in `config.yaml` is a free, rule-based stand-in for the model: every grader and test runs without an API key. Paid runs need `ANTHROPIC_API_KEY` in `.env` (see `.env.example`).

| To reproduce | Command |
|---|---|
| Baseline on the golden set | `uv run python scripts/run_baseline.py`, then `scripts/grade_trajectories.py` |
| Judge the golden set | `uv run python scripts/judge_batch.py plan --jobs golden_opus`, then `submit`, `wait`, `collect` |
| Chaos runs | `uv run python scripts/run_chaos.py --k 2`, then `scripts/analyze_chaos.py --run <dir>` |
| Memory runs | `uv run python scripts/run_memory.py --k 3 --max-cost 10`, then `scripts/analyze_memory.py --run <dir>` |
| Inspect one conversation | `uv run python scripts/show_trace.py <run dir> <item id> <run number>` |
| README images | `uv run python scripts/make_readme_media.py` |

## Repository structure

```
agent-evals-lab/
├── config.yaml        # models, business rules, chaos and memory settings
├── src/
│   ├── mock_world/    # seeded SQLite store + help centre
│   ├── support_agent/ # the agent loop, prompts (v1, v2), tools, memory strategies
│   ├── chaos_server/  # fault injection and the resilient client
│   ├── simulator/     # customer simulator, memory scripts, live customer
│   ├── labeling/      # labelling page for checking the judge against a human
│   └── common/        # config, pricing, SVG charts
├── evals/             # graders: outcome, rules, trajectory, judge, tool schemas, chaos, memory, contamination
│   └── rubrics/       # judge and drift rubrics
├── data/labels/       # golden set, expected paths, memory scripts, policy decisions (committed)
├── scripts/           # simulate, build golden, run, grade, judge, analyse, chart
├── reports/           # per-stage results, metric tree, decisions, rule changelog, launch memo
├── posts/             # "Agent evals for PMs", one post per stage
├── docs/images/       # README images
└── tests/             # 124 tests for graders, metrics and the labelling page
```

## Limitations

- **Synthetic traffic, one store, one agent model.** The golden set over-samples hard cases, so its rates are not a production forecast.
- **The judge was never checked against a human.** It agrees with a second AI judge 90% of the time, but every "fails on words" number rests on it.
- **The answer keys and rubrics are my own judgement calls**, logged in `reports/decisions.md`.
- **Faults are independent dice rolls**, not real outage patterns (bursts, cascades).
- **Memory was tested to 20 turns.** Compression only matters for far longer chats, which weren't tested.
- **No adversarial testing yet.** Judges and agents can both be gamed.

## Where it could go next

The five layers answer the project's question. These are the natural extensions, each building on what's already here:

| Direction | What it would add | Starting point in this repo |
|---|---|---|
| **Check the judge against a human** | label ~50 conversations blind, measure agreement (kappa) with the judge, rewrite the rubric from the disagreements and re-check on held-out labels | [plan](reports/next_steps/judge_agreement_plan.md), a 55-conversation label set and a tested labelling page: `uv run python scripts/label.py` |
| **CI release gate** | a smoke suite on every PR, the full golden set nightly with result caching, a paired significance test; block a PR on a > 2-point drop in tool-call accuracy or any new business-rule break | [plan](reports/next_steps/release_gate_plan.md); the 50-item smoke set is already built |
| **Ship prompt v3 and three code guards** | the fixes from the launch memo, measured through the gate | [launch memo](reports/launch_memo.md) |
| **Red-teaming** | prompt injection through order notes, addresses and help articles; refunds talked out over several turns; context overflow; defences measured before and after | the weak spots are listed in the launch memo |
| **Cost and routing** | accuracy vs cost across model and prompt setups (a Pareto curve), where the tokens go, 40- and 80-turn chats | cost per conversation and caching are already measured |
| **Live monitoring** | simulated live traffic, a small canary graded silently, drift alerts and rollback | the judge was built to run without an answer key, so it works on live traffic |
| **Other agent types** | a SQL analytics agent graded by running its queries; a coding agent graded in a sandbox; citation checks on policy answers | the same trajectory log and graders |

## The write-up series

"Agent evals for PMs", one post per stage, each ending with a "What you learned" box ([series index](posts/README.md)):

1. [Your golden set is a product decision](posts/01_golden_dataset_and_baseline.md)
2. [The right answer can still be the wrong path](posts/02_trajectory_grading.md)
3. [The agent did the right thing and said the wrong thing](posts/03_llm_as_a_judge.md)
4. [Break the store on purpose](posts/04_tools_and_chaos.md)
5. [Will it remember what I said 16 turns ago?](posts/05_memory.md)

The whole project on one page: [reports/project_summary.md](reports/project_summary.md).
