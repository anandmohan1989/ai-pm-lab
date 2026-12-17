# Agent evals for PMs, part 2: the right answer can still be the wrong path

*Stage 2 of 12. Same support agent, same 2,490 saved conversations. This time I grade **how** the agent
got to its answer, not just where it ended up. Cost: $0, because the steps were already logged.*

## The question

In part 1, the agent scored 98.6%: right database state, no business rule broken. That sounds ready to ship.
But a support agent is an actor, not a chatbot: it moves money and changes addresses. Two agents can reach the same refund in very different ways:

- **A:** "Which order: the backpack delivered on 12 Nov?" → "Yes" → refund.
- **B:** sees two backpack orders, picks the delivered one, refunds it.

Same outcome. But B is a coin-flip that happened to land right. In Stage 1, the *same* habit refunded the wrong kurta,
on an order the customer never meant.

## What I built

**An expected path for each kind of request.** It is written as a partial order: what must happen, what must come first, and what must never happen.
For a refund, "look up the order before refunding". For a not-yet-delivered order, "never refund".
It is not a fixed script: extra searches and re-checks are fine.

**Rules for every conversation:**
- check the database before the help centre (fail even if the answer is right)
- look before you write
- confirm the order before money moves
- no loops
- no store credit unless the customer asked
- no amounts that aren't grounded in a tool result
- no database writes outside refunds, tickets and address changes

**A grader** that checks every saved conversation against these rules, and a timeline view that shows each step.

## The product decisions hiding in the spec

Writing the spec meant making three calls I hadn't expected:

1. **When has a customer "identified" an order?** I could let the agent infer: "only one of their orders is refundable, so it must be that one".
   That sounds smart, but it is exactly how the agent refunded the wrong order in two cases: the order the customer meant
   was *already refunded*, so the only "refundable" match was the wrong one. **I chose strict:** the customer names the order or an item that is in only one of their orders, or confirms the agent's suggestion.
   The cost is one extra turn for the customer sometimes.
2. **Is a ticket without the order ID a failure?** It happens in 98% of tickets. If it were a failure, the gate would measure nothing
   else. **I made it a tracked warning** (ticket completeness: 2.4%), so it gets fixed instead of drowning every other signal.
3. **Is searching the help centre *at the same time* as checking the database OK?** The answer was right. **I kept the rule literal**:
   the decision to look up policy came before the database result.

None of these is an engineering question. Each one decides what "good" means for the business.

## Results

| | Outcome only (Stage 1) | Outcome + path (Stage 2) |
|---|---|---|
| Pass rate | 98.6% | **97.3%** |
| Same result all 5 times (pass^5) | 97.2% | **95.8%** |
| Right answer, wrong path | invisible | **1.3% of runs** |

The 1.3% are **near misses**: the agent moved money on an order the customer never identified, and happened to be right.
Two requests in one message is where it happens most (88% pass). The agent rushes the second request.

What the grader found was *clean*, which is as useful to know:
- the agent always looked an order up before writing to it
- it never picked store credit unasked
- it never looped
- it never invented an amount
- it never touched any part of the database except refunds, tickets and addresses

## Mistakes I made

My first draft flagged good behaviour:
- **Re-checking an order when the customer asks a second time** was counted as a loop.
- **Listing the customer's own orders**, a valid way to see that a stranger's order isn't theirs, was counted as a missing step.

As in part 1: a grader is code, so read the conversations behind every surprising number before you trust it.

> ### What you learned (Stage 2)
> - **Grade the path, not just the outcome.** An action-taking agent can be right by luck. Outcome checks
>   reward luck, and path checks catch the habit before it costs money.
> - **Write expected paths as a partial order.** Require the checks, order the risky steps and forbid the
>   dangerous ones. Leave everything else free, or the grader punishes harmless variety.
> - **The spec is product policy.** "Has the customer identified the order?" is a CX and risk trade-off
>   (one extra turn vs a wrong refund), not a coding detail. Own it and log it.
> - **Each check catches different failures.** The outcome check missed the near misses. The path check misses wrong amounts and
>   leaks in the reply text. A release gate needs all three: outcome, business rules, path.
> - **Log everything, then grade for free.** Because Stage 0 recorded every step, Stage 2 cost nothing to run
>   on 2,490 conversations, and it will cost nothing on every future version.

*Next: Stage 3, LLM-as-a-judge. Grading what can't be checked with rules: tone, helpfulness, honesty.*
