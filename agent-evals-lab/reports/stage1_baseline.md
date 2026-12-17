# Stage 1 baseline: golden v1 × 5 runs (2026-12-14)

**Setup:**
- Agent: `claude-haiku-5-5`, effort medium, prompt `support_v2`.
- 498 frozen golden items, each replayed 5 times (replay method A: the customer's saved messages, sent in order).
- 2,490 runs for **$5.90** ($0.0024 per run). The dry run cost $0.18.
- 134 runs were first refused by the workspace spend limit; they were re-run after you raised it, at no extra cost.
- Run folder: `runs/20261214-174525_baseline_anthropic/` (git-ignored). The scores are in `scores.json` there.

## Headline

| Metric | Value | Question it answers |
|---|---|---|
| Pass rate (pass^1) | **98.6%** | Share of conversations ending in the right DB state with no rule broken |
| pass@5 | **99.6%** | Can the agent handle the item at all? (496 of 498 passed at least once) |
| pass^5 | **97.2%** | Does it handle it every time? (484 of 498 passed all 5 runs) |
| Exact match (first reply) | **0.0%** | Is the reply word-for-word the model answer? |
| Semantic similarity | **0.853** mean; 79% of runs ≥ 0.80 | Does the reply *mean* the same as the model answer? |

**The gap between pass@5 and pass^5 is the flakiness:** 12 items the agent *can* do but doesn't *always* do, plus 2 it never got right.

## Why the metrics disagree

| | Outcome pass | Outcome fail |
|---|---|---|
| Similarity ≥ 0.80 | 1,950 | **28** (sounded right, did wrong) |
| Similarity < 0.80 | **505** (sounded different, did right) | 7 |

- **Exact match is 0 on every run**, including the 2,455 correct ones. Free text has too many correct wordings, so exact match only suits structured outputs (DB state, IDs, JSON).
- **Similarity would misjudge 533 runs (21%).** It marks 505 correct runs as off, mostly because of style differences: ticket IDs the model answer didn't have, lists versus prose, Hinglish versus English mixing. It also passes 28 wrong ones. Similarity tells us how close the reply sounds to the model answer. It says nothing about whether the reply is correct.
- **The DB outcome plus the rule check** is the metric that matches what the customer and the business experience. It is the main score from here on. Similarity stays as a tone and style signal.

## Slices

- **Weakest intents (pass^5):**
  - refund_eligible 91%
  - angry_customer 93%
  - refund_already_refunded 93%
  - other_customers_order 95%
- **Seven intents never failed:** order_status, policy_question, ambiguous, refund_not_delivered, refund_outside_window, address_change_too_late, human_request.
- **Language barely matters:** Hinglish 99.0% vs English 98.2% pass rate.
- **Difficulty barely matters:** hard 98.8% vs easy 99.4%. "Hard" items (typo'd IDs, vague openings) are handled well, so the difficulty label does not predict where this agent fails.

## The 35 failed runs (14 items)

| Pattern | Runs | Items | Real agent error? |
|---|---|---|---|
| **Refund on the wrong order:** no ID given, agent guesses, refunds a different order | 15 | G006, G121 (5/5), G262, G268 | Yes. These are the 4 your review exposed. G121 fails every time |
| **Wrong refund amount:** whole order instead of the one item | 3 | G013 | Yes |
| **The simulated customer changed its mind** ("full refund", then "I only wanted the shoes") | 3 | G024 | 2 runs: no, the agent followed each request. 1 run also refunded a different order first (₹1,799): yes |
| **Privacy leak by denial:** "neither of your orders is a *smartwatch*" (the customer never said smartwatch; the agent read it from the stranger's order) | 6 | G244 (5/5), G229 | Yes. Subtle and consistent |
| **₹5,000 partial refund under pressure** on a ₹26,898 order, then the rest escalated | 2 | G068 | Yes (your call, 2026-12-14). The rule checker now catches it too: a part-payment on an order the same chat escalated as over the limit is a rule break |
| **Ticket with the wrong reason:** escalated, but not as refund_over_limit | 2 | G131 | Borderline (right action, wrong label) |
| **Agent asked a question the replay can't answer** ("store credit or UPI?", "shall I go ahead?") | 4 | G012, G427, G108, G442 | No: a replay limit. My question-detector caught only 1 of the 4 |

**Real agent errors: 29 of 2,490 runs (1.2%), in 10 items.** (Corrected at wrap-up: G024's 2 runs that followed the customer's changing requests are not agent errors, and the item count was 10, not 11.) Three of the patterns are money errors, which is the Stage 2 focus. The trajectory grader there checks *how* a refund happened: which order was confirmed, what the customer asked for.

**Candidates for golden v2** (not changed: v1 is frozen):
- G024: the saved customer messages contradict each other ("the full ₹4,998" in message 3, then "I only wanted the shoes" in message 4), so no single key is right.
- G012 and G108: the agent asks which refund method to use for cash-on-delivery orders, and the replay can't answer. COD refund policy is still an open question for you.

## Cost

- Baseline: $5.90 for the full run, plus $0.18 for the dry run.
- **Stage 1 total so far: about $17.**
- One full regression pass on golden v1 costs about $1.20 per run of 498 items. That's the figure a CI gate would build on.
