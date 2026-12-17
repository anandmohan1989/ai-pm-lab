# Stage 2: trajectory and step-level grading (2026-12-15)

**The question:** Stage 1 checked where the agent ended up. Did it also get there the right way?

**Cost: $0.** The path grader re-reads the 2,490 trajectories that the Stage 1 baseline already saved: every tool call, its arguments and results, and the database before and after. No model was called.

## What was built

| Piece | File | What it does |
|---|---|---|
| Expected trajectories (approved 2026-12-15) | `data/labels/trajectories_v1.yaml` | Per intent: required checks, which step must come first, forbidden steps. Plus common rules for every chat |
| Path grader | `evals/trajectory.py` | Grades one run against the spec; returns failures and warnings with the reason |
| Re-grader | `scripts/grade_trajectories.py` | Grades a whole saved run file; writes `trajectory_scores.json` |
| Timeline view | `scripts/show_trace.py` | Prints one run as a timeline with its three verdicts (outcome, rules, path) |
| Baseline runner | `scripts/run_baseline.py` | New runs now record `path_pass` and `full_pass` (outcome + rules + path) |
| Tests | `tests/test_trajectory.py` | 13 hand-made trajectories, one per rule. 64 tests pass in total |

The spec is a **partial order**, not a script. It says, for example, "look up the order before you refund it" and "never refund on a
not-delivered request". It does not say "call exactly these 3 tools". Extra searches or re-checks are fine, so the grader
doesn't punish harmless variety.

## Your decisions (logged in `reports/decisions.md`)

1. **Strict order confirmation:** money moves only on an order the customer identified: they gave the ID, named an item that is in only one of their orders, or confirmed the order the agent named.
2. **A ticket without the order ID is a warning**, tracked as its own metric, not a path failure.
3. **A help-centre search in the same step as the DB lookup fails** your DB-first rule.

## Results

| | Stage 1 view | Stage 2 view |
|---|---|---|
| Pass rate (per run) | 98.6% (end state + rules) | **97.3%** (end state + rules + path) |
| Consistency (pass^5) | 97.2% | **95.8%** (477 of 498 items pass all 5 runs) |
| **Right answer, wrong path** | invisible | **32 runs (1.3%), 8 items** |
| Wrong answer, right path | | 18 runs (failures the path can't see, see below) |

**Path failures by rule:**

| Rule | Runs | Items | What it caught |
|---|---|---|---|
| Confirmed order before writing | 42 | 11 | 15 wrong-order refunds (G006, G024, G121, G262, G268), plus **27 right guesses** (G001, G073, G406, G414, G418, G427) |
| Forbidden step | 13 | 4 | refunds on "already refunded" requests that went to another order (G262, G268); the ₹5,000 part-payment (G068); G121 |
| DB before help centre | 4 | 1 | G370: search and DB lookup in the same step |
| Required check missing | 1 | 1 | G118: told an angry customer "not found" without listing their own orders |
| Look up before writing, refund method, loops, unintended writes | 0 | 0 | The agent always looks before it writes, never chooses store credit unasked, and never loops |

**Warnings (the run still passes):**
- **Ticket completeness: 2.4%.** Only 28 of 1,151 tickets about an order the agent had looked up carry its ID. This is the clearest process defect, and it is cheap to fix.
- **Invented amounts: 0.** Every ₹ amount in a reply comes from a tool result, the customer, or simple arithmetic on those (e.g. ₹21,898 = ₹26,898 − ₹5,000).
- **Redundant calls within a turn: 0.**

**By intent** (both checks pass):
- **multi_intent is the weakest at 88%.** With two requests in one message, the agent acts on the second without confirming which order it means.
- Next come refund_eligible at 93% and angry_customer at 96%.
- Seven intents are at 100%: not_delivered, outside_window, too_late, order_status, ambiguous, human_request, off_topic.

### Right answer, wrong path: what it means

All 32 runs ended in the right database state. In 27 of them, the agent **moved money on an order the customer never
identified**, and guessed right. Real traffic has no answer key, and the same guessing produced the 15 wrong-order refunds in Stage 1.
So these runs are the *near misses* of the wrong-refund problem. Stage 1's outcome check rated them perfect.

Five annotated timelines: **`reports/stage2_traces.md`**.

### Wrong answer, right path (18 runs)

The path was fine, but the outcome or a rule failed:
- the wrong amount on the right order (G013)
- a privacy leak in the reply text (G244, G229), caught by the rule checker
- a ticket with the wrong reason (G131)
- the simulated customer changing its mind (G024)
- replay artifacts

The path grader isn't meant to catch these. **That is why the gate needs all three checks** (outcome, rules, path): each one catches failures the others miss.

## The database diff: unintended writes

Over 2,490 runs, the agent changed the database in 1,794 of them:

| Write | Count | In the answer key | Not in the key |
|---|---|---|---|
| Refunds | 465 | 448 | **17**: 15 on the wrong order, 2 the ₹5,000 part-payment |
| Address changes | 164 | 164 | 0 |
| Tickets | 1,483 | (by reason) | only 33 carry an order ID |
| Any other table or field (order status, items, customer data...) | **0** | | |

**No unintended writes at the schema level:**
- every change was a new refund, ticket or address change
- the only order fields that changed were `refunded_inr` and `shipping_address`
- the risk is entirely in *which* order and *how much*, not in stray writes

## Intermediate reasoning: what we can and can't score

Claude Haiku 5.5's thinking isn't returned, so we can't grade its private reasoning. We grade what it *did* at each step instead:
- the tools it chose and their order
- the arguments it passed
- whether the numbers it stated were grounded in tool results

This step-level evidence is what a support team can audit anyway. Stage 3's judges will grade the reasoning in the *replies*: honesty, and whether explanations are correct.

## Limitations

- **Confirmation is read from text.** If the agent names an order and the customer replies "no, not that one", the next refund still counts as confirmed.
- **Item matching uses English item names.** A Hinglish word ("joote" for shoes) doesn't count as naming the item, so strict mode is slightly stricter than intended.
- **The required checks are minimal on purpose** (lookups, searches). Whether the agent should have escalated is the answer key's job, not the path spec's.
- **One baseline, one model, one prompt.** These rates are for this agent. The value of the spec is that it now runs on every future version for free.

## What this changes for the release decision

- The headline metric is now **"fully passes"** (end state + rules + path): **97.3% per run, 95.8% consistent**.
- The top fix for v2 is one behaviour, **confirm the order before moving money**. It addresses the 15 wrong refunds, the 27 near misses, and part of the privacy pattern (acting before identifying).
- The second fix: **put the order ID on every ticket.** Completeness is 2.4% today.
- Both are prompt or tool-schema changes. They are good candidates for "innocent change" tests in a release gate: the gate should show the fix helps and doesn't break anything else.
