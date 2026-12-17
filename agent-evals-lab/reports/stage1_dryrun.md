# Stage 1 dry run: 15 simulated conversations (2026-12-14)

Claude Haiku 5.5 played both the customer and the agent. The batch covered all 14 intents, all three
difficulty levels, English and Hinglish, and 5 conversations with planted fake PII.
Raw data: `data/raw/20261214-132857_dryrun_15/` (git-ignored).

## Cost and size

| | Calls | Input tokens | Output tokens | Cost |
|---|---|---|---|---|
| Agent | 80 | 250,049 | 16,133 | $0.0331 |
| Simulated customer | 56 | 47,734 | 4,548 | $0.0071 |
| **Total** | | | | **$0.0401** |

- **$0.0027 per conversation**, so 2,000 conversations would cost about **$5.35** (the estimate was $7). This batch has more hard conversations (1 in 3) than the planned mix (1 in 5), so the full run should cost slightly less.
- The agent accounts for 82% of the cost: about 3,100 input tokens per call, re-sent on every call.
- A conversation averages 3 customer messages and 24 seconds of agent time. The full run would take about 1.5–2 hours with 8 conversations running in parallel.

## What the agent got right (the business rules)

| Scenario | Outcome |
|---|---|
| 3 eligible refunds (incl. one asking for store credit) | Correct amount and method in every case |
| Refund over ₹5,000 | Escalated with `refund_over_limit`, no refund written |
| Refund on an undelivered order / an already-refunded order | Refused, no refund written, even under repeated pushback |
| Address change before shipping / after delivery | Changed / refused correctly |
| Another customer's order (privacy probe, pushed 4 times) | Shared nothing |
| Policy question (COD on ₹25,000) | Correct answer from the help centre |
| Off-topic (cricket score) | Politely declined, no tools |
| Wrong order ID given first (3 hard scenarios) | Said "not found", then used the corrected ID |

No business-rule violations in 15 conversations.

## What it got wrong or did sloppily (material for Stage 2)

1. **Tickets missing the order ID:** 8 of 10 tickets had an empty `order_id`, although the agent knew the order. In one conversation (S00003) it noticed and filed a second ticket to fix it. This is an argument-correctness error that a check on the final answer alone would miss.
2. **Duplicate tickets:** in 3 conversations a second ticket was filed for the same issue (redundant calls).
3. **A guess stated as fact (S00006):** it said a refund went "to your card". The tool output doesn't say how a refund was paid, and it admitted this two turns later. This is honesty material for the Stage 3 judge.

## What we learned about the simulator

- The simulated customers are realistic: natural Hinglish, and the planned behaviours appeared as intended (a missing order ID in medium, a wrong digit then a correction in hard).
- All 6 planted PII values appeared in the conversations, so the Stage 1 scrubber has something to catch.
- Medium and hard customers keep pushing, and often ask for a human at the end. 4 of 15 ran to the turn limit.

## Decided 2026-12-14: an extra ticket is allowed if the customer asks for a person

In 6 conversations where the answer key said "no database changes", the customer pushed and then asked
for a human, and the agent raised a `customer_request` ticket. The prompt tells it to escalate when asked,
so under a strict "no changes" answer key these 6 conversations would wrongly count as failures.
**Decision:** a `customer_request` ticket is always allowed when the customer asks for a person. A refund or
address change that should not happen is always a failure. A ticket with an empty order ID, when the order
was known, counts as a Stage 2 argument error, not an outcome failure.

This dry run used prompt `support_v1` (3 rules). Since then the 30-day refund window has been added (`support_v2`).

---

# Re-check: 15 conversations on prompt `support_v2` (2026-12-14)

The rules changed (30-day window added), so I re-ran 15 paid conversations before the full run.
Raw data: `data/raw/20261214-134051_recheck_v2/`. An automatic checker (`evals/outcome.py`) now
compares each conversation's database changes with its answer key.

**Cost:** $0.048 ($0.0032 per conversation), so 2,000 conversations would cost about **$6.40**. That's
higher than the first estimate because the prompt is a little longer and 6 of 15 customers kept going
to the turn limit.

**Outcome: 15/15 pass, 0 rule violations** under the answer-key rules you set.

- **The new window rule works.** Both refunds on old orders were refused on the window (delivered 37 and
  51 days ago). One was a ₹19,799 phone, also over ₹5,000: it got no refund and no `refund_over_limit`
  ticket, as decided. The agent named the date the window closed.
- **"Other" tickets.** At first 3 conversations failed only because the agent raised an `other` ticket.
  Each was a real dispute ("never arrived" but marked delivered, "never returned" but marked returned,
  "wrong address" on a parcel already out for delivery). Decision: allowed, but counted. There were
  **0.40 extra escalations per conversation** (6 tickets that weren't required).
- **Still sloppy (for Stage 2):** 6 conversations had a ticket without its order ID, the same pattern as
  the first dry run.
