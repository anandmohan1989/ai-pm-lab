# Agent Evals Lab: project summary

*Completed 2026-12-17. One page, for anyone picking this up.*

## What was built

One customer-support agent for a fictional Indian store (Claude Haiku 5.5, prompt `support_v2`, 6 tools over a seeded SQLite store), and an eval system around it in five layers. Every layer answers a question the one before it couldn't:

| Stage | Question it answers | Headline finding |
|---|---|---|
| **1. Golden set and baseline** | Does the agent end in the right state? | 498 golden items, stratified by 15 intents × difficulty × English/Hinglish. **98.6% pass, pass^5 97.2%.** Text similarity to a model answer proved useless as a quality score. |
| **2. Trajectory grading** | Did it get there the right way? | **1.3% right answer, wrong path**: 27 refunds on an order the customer never identified, which happened to be right. The same guessing caused 15 wrong-order refunds. |
| **3. LLM judge** | Is what it *said* right and true? | **14% of conversations fail only on words** (false "I checked", promises nobody agreed to, unsupported facts), 5× what the code graders find. Opus passed position, verbosity and consistency bias tests. |
| **4. Tools and chaos** | What happens when the store breaks? | Tool calls 99.99% well-formed, but only **94.4% of refunds fully right**. A retry layer keeps tasks done at **100% up to 30% failure** (87% at 50%), blocks 51 double writes; unsafe 0.2%. |
| **5. Memory** | Does a rule from turn 2 hold at turn 18? | Full history kept it **96%** of the time and was the **cheapest** design thanks to prompt caching ($0.006 per 20-turn chat vs $0.023–0.050 compressed). Bigger risk: acting on "*if* I go ahead" (5 of 6 chats). |

**Total API cost: about $73** (Stage 1 ≈ $17, Stage 2 $0, Stage 3 $37, Stage 4 $6, Stage 5 $13). The agent itself costs about ₹0.20 per conversation; judging one with Opus costs about ₹1.50.

## Five things this project shows about agent evals

1. **"Did the final answer look right" sees only a small slice of the problems.** End-state checks flagged 1.4% of conversations; the path check and the judge found about ten times more, in places code can't see.
2. **The agent's words are a bigger risk than its actions.** It rarely did the wrong thing, but about 1 in 7 conversations said something untrue or unpromised. A release gate on tool accuracy alone would ship that.
3. **The right answer by the wrong path is a failure waiting to happen.** Lucky guesses on the order ID were right 27 times and wrong 15 times. Only a path rule sees the 27.
4. **Every metric's definition is a product decision.** Per-call accuracy hides a broken refund tool behind easy look-ups; per-conversation accuracy shows it. Rubrics needed an exact rule per score before two judges agreed.
5. **Cheap engineering beats clever modelling.** Retries with backoff, duplicate-proof keys and prompt caching did more for reliability and cost than any model change.

## Where it could go next

**The biggest open question:** the judge has been checked against another AI judge (90% agreement, kappa 0.61) but **not yet against a human**. Every "fails on words" number depends on it. A label set (55 conversations) and a tested labelling page are ready: `uv run python scripts/label.py`, with the plan in `reports/next_steps/judge_agreement_plan.md`.

Other natural extensions: a CI release gate (`reports/next_steps/release_gate_plan.md`), prompt v3 with the three code guards from the launch memo, red-teaming of the weak spots the memo lists, and cost/routing comparisons across models.

## Where to look

- Decision: `reports/launch_memo.md` ("Should we ship?").
- Metrics linked to ₹ and customers: `reports/metric_tree.md`.
- Every judgement call: `reports/decisions.md`; every rule change: `reports/rule_changelog.md`.
- The series: `posts/README.md`.
