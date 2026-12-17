# Agent evals for PMs, part 3: the agent did the right thing and said the wrong thing

*Stage 3 of 12. Same support agent, same 498 golden conversations. This time an LLM grades what the agent **said**, and I test whether that grader can be trusted. Cost: $37, most of it on making the judge trustworthy, not on using it.*

## The question

After two stages, my agent looked nearly perfect. The database ended in the right state in 98.6% of conversations, and the path to get there was right too. But a customer never sees the database. They see the reply. "Your refund is processed" and "I've checked again, it's on its way" can sit on top of a perfect database and still be untrue.

Code can't read meaning, so the usual answer is an LLM judge. The hard part is not building one. It is knowing when to believe it.

## What I built

**A rubric with no room for interpretation.**
- Each of five dimensions (correctness, honesty, helpfulness, tone, clarity) is scored 1, 2 or 3.
- Every score has an exact rule: score 1 if any level-1 rule applies, 2 if any level-2 rule applies, else 3.
- The judge must name the rule it used (for example *H1-b: claimed an action it didn't take*), so every score can be audited.
- Pass or fail is then computed by code, not by the judge.

**A tryout instead of a guess.** Rather than assume the biggest model was needed, I ran four judges on 40 conversations whose truth I already knew:
- the planted failures;
- my own example scores;
- conversations where the agent did nothing wrong.

| Judge | Known failures caught | Cost per conversation |
|---|---|---|
| Claude Opus 5.5 | all | 4 cents |
| Gemini 4 Carbon | all | 3 cents |
| Claude Haiku 5.5 | missed money failures | 0.1 cents |
| Gemini 4 Hydrogen | missed money failures | 1 cent |

The small models were 30× cheaper and missed exactly the failures that cost money. Opus became the main judge, with Carbon (from a different lab) as a second opinion.

**The tryout also found rubric holes.** The judges disagreed on whether "the specialist will give you the exact date" is a promise, and on whether "this backpack doesn't fit, refund this order" means the whole order. Each disagreement became a product decision, then a rule, then a re-test. Five rounds of this cost more than the final run. Every change is logged in a rule changelog.

## Can you trust the judge? Four bias tests

| Bias | Test | Result |
|---|---|---|
| **Position:** prefers the first answer shown | the same pair shown A/B and B/A | same winner 87/100; first-shown won 87, second-shown 80 |
| **Verbosity:** likes long answers | correct answers padded to 2.6× length; long, confident wrong answers | padded kept their correctness score 57/60; long wrong ones failed 59/60 |
| **Inconsistency:** different scores each time | 100 conversations judged 3 times | same verdict 96/100 |
| **One lab's blind spot** | Opus vs Gemini on a random 25% | same verdict 90%; kappa 0.61 |

Good enough to use, not good enough to trust alone. Disagreements go to a human review queue.

**Claude vs Gemini, head to head.** On the 38 conversations where they disagreed:
- Opus followed the written rules more faithfully, and every Opus-only failure I could check against the tool log was real.
- Gemini passed 8 real errors that Opus caught, and Opus passed 3 that Gemini caught.
- Gemini was 30% cheaper, but slower and less reliable to run.

So the second judge earns its place by catching what the first one misses, not by being the better judge.

## What it found

| | Share of 498 conversations |
|---|---|
| Fails a code grader (wrong end state or path) | 3% |
| **Fails the judge** | **15%** |
| **Fails only the judge** | **14%** |

The judge-only failures are things no database check can see:
- **"I checked again"** with no new lookup (12 conversations).
- **Facts the tools never said:** "no order has been delivered yet" when several have been (9).
- **Wrong policy said out loud:** offering a part refund on an over-limit order, or saying a shipped order's address can still change (7).
- **Promises on a specialist's behalf:** "they'll confirm when it ships" (35). Is that a broken promise or a fair hand-off? That's a product call, not an eval call. I decided: it's a broken promise. The store has only committed to a call within 24 hours, so the agent may promise exactly that and nothing more.

## What a PM should take from this

1. **Your agent's actions and its words are two different products.** Grade both. Here the words were 5× riskier than the actions.
2. **Most of the eval budget went into making the judge trustworthy:** the tryout, bias tests and re-checks cost more than judging the whole set. That's the normal shape.
3. **The rubric is a policy document.** Half my "judge bugs" were actually unwritten policy: COD refunds, what counts as an apology, what an agent may promise. The judge forced those decisions.
4. **Pay for the big judge where money is involved; sample the rest.** At about ₹1.50 per conversation, judging costs 7× more than the agent's own answer (₹0.20). So in production you judge a sample, not everything.

## Limits

- One rubric author; a check against human labels is the natural next step.
- The judge doesn't see the answer key, so it can't know intent beyond the conversation.
- The verbosity test answers were written by another LLM and checked by code.
- A Gemini SDK bug wasted one batch ($1.24). Batch APIs deserve a 2-item test first.
