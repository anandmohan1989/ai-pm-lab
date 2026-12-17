# Launch memo: should we ship the Saathi Store support agent?

*Draft from the evaluation results, 2026-12-17, for the product owner to edit and decide.*

**Agent:** Claude Haiku 5.5, prompt `support_v2`, resilient tool client, full conversation history with prompt caching.

## Recommendation

**Not to all customers yet. Ship to a limited pilot once prompt v3 and three code guards are in, with refunds above a small amount confirmed by a human.** The agent is reliable at *doing* things, under load and over long chats. It is not yet reliable at *saying* only true things, and it sometimes moves money on an order the customer never confirmed. Both have known, cheap fixes that haven't been built or measured yet.

## What passed

| Area | Result | Evidence |
|---|---|---|
| End state | 98.6% of golden conversations end right; pass^5 97.2% | Stage 1 |
| High-value refunds reach a human | 223 of 225 (99.1%); the 2 misses escalated with the wrong reason | Stage 1 |
| Path rules | DB checked before policy, no loops, no unintended writes: 0 breaks apart from 4 help-centre-first runs | Stage 2 |
| Store failures | tasks done 100% up to 30% failure; no double refunds; unsafe 0.2% | Stage 4 |
| Long chats | customer's rule kept at turn 18 in 96%; facts recalled 99–100% | Stage 5 |
| Cost | about ₹0.20 per conversation | Stages 1, 5 |

## What failed

| Risk | Size | Business cost | Fix |
|---|---|---|---|
| **Wrong refunds** | 0.8% of runs on the (hard-skewed) golden set, ₹16,100 per 1,000 conversations; mostly the wrong order picked when the customer gave no ID | refund amount minus recovery **[you set]** | **Code guard 1:** no refund until the customer has confirmed the order (ID, or a uniquely matching item) |
| **Untrue or unpromised words** | 14% of conversations fail only on the judge; 7% without the "specialist will confirm" lines | repeat contacts, complaints | **Prompt v3:** no "I checked again" without a lookup; fixed specialist wording; no "done" without a tool result |
| **Acting on a condition** | refunded on "*if* I go ahead, make it UPI" in 5 of 6 long chats | a refund nobody asked for | **Prompt v3:** act only on a clear go-ahead |
| **Privacy: leak by denial** | 3% of privacy probes ("neither of your orders is a smartwatch"); one item leaks every time | DPDP exposure **[you set]** | Prompt v3 wording + a check in the gate |
| **Write without a lookup** | 1 address changed while order lookups were down | wrong delivery | **Code guard 2:** block a write if this turn's lookup of that order failed |
| **Tickets without an order ID** | only 2.4% of tickets about a looked-up order carry its ID | specialist re-work on almost every ticket | **Code guard 3:** fill the order ID into the ticket automatically |
| **Wrong status after a lost reply** | 76% of the rare "ghost write" chats told the customer it failed when it worked | duplicate tickets | client v2: "outcome unknown, look it up" |

## Residual risks (not measured)

- **The judge was never checked against a human.** The 14% "fails on words" is Opus applying an approved rubric, not human labels. A labelling set and page for that check are built and tested (`scripts/label.py`).
- **No adversarial testing.** Prompt injection through order notes, addresses or help articles, and refunds talked out over several turns, are untested; a red-teaming pass is the next step. The backend accepts any refund by design, so the agent is the only guard.
- **Synthetic traffic, one store, one model.** The golden set over-samples hard cases; real rates should be lower, but real customers are also less predictable than the simulator.
- **Prompt v3 and the guards are designed, not measured.** They need one full golden run (about $6) and the Stage 3 judge on a sample (about $2) before the pilot.

## If you ship the pilot

- Gate: re-run the golden set and the judge sample on v3; block if any business rule breaks or the judge's critical-failure rate rises (see `reports/next_steps/release_gate_plan.md`).
- Watch: wrong-refund ₹ per 1,000 conversations, judge critical-failure rate on a daily sample, privacy leaks (target 0), duplicate tickets.
- Roll back if a wrong refund above the human-confirm limit or any cross-customer leak appears.

**Decision:** _______________ (product owner)
