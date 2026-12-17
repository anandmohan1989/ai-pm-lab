# Agent evals for PMs, part 1: your golden set is a product decision

*Stage 1 of 12. A customer-support agent for a fictional Indian store, Saathi Store, and how I
built the dataset it is judged on. Everything here is synthetic: fake customers, fake orders, fake
personal data.*

## The question

Before you can say "the agent is good", you need a fixed set of conversations with known right
answers, a **golden set**. It sounds like a data task. It turned out to be the most product-heavy
part of the stage: every answer key is a policy decision.

## What I built

1. **2,000 "production" conversations.** One cheap model (Claude Haiku 5.5) played the customer
   and another played the agent, across 15 intents: refunds, address changes, angry customers, off-topic
   chats, Hinglish. I planted 437 fake personal details and 160 duplicates on purpose, so the
   cleaning could be measured. Cost: $5.
2. **Cleaning.**
   - A rule-based scrubber caught 436 of 437 planted details. Names need a model pass, though: rules can't tell a name from a word.
   - De-duplication taught me that *similar is not duplicate*: two different customers asking "Hi, I'd like a refund for my order" score 0.94 on meaning. The rule that worked was same customer + same order + similar text.
3. **Edge-case mining.** Clustering the first messages showed that refund requests all read alike.
   Eligible, over-limit, too-old and undelivered refunds use the same words. Only the database tells
   them apart. That is where the golden set needs depth.
4. **A golden set of 498 items.** It is stratified by intent × difficulty × language, over-samples hard
   cases, and gives each item the expected final database state. 64 items were reviewed by hand (24 answer-key decisions plus a 40-item spot check that found 0 wrong keys), and a script checks every key against the
   database and the business rules.
5. **A contamination check.** No golden message overlaps the prompt, the tool descriptions or the help
   centre. Otherwise the agent could be "tested" on text it was shown.
6. **A baseline.** Every item was replayed 5 times: 2,490 conversations for $5.90.

## The results

| Metric | Score |
|---|---|
| Right outcome, no rule broken | 98.6% |
| pass@5 (got it right at least once in 5) | 99.6% |
| pass^5 (got it right all 5 times) | 97.2% |
| Exact match with the model answer | 0% |
| Similarity to the model answer | 0.85 |

**The metrics disagree, and that's the lesson.**
- **Exact match** is 0% even on correct runs, because there are too many right ways to phrase a reply.
- **Similarity** marked 505 correct replies as "different" (style) and 28 wrong ones as "similar" (they sounded right).
- Only **the database outcome** matches what the customer actually experiences: was the right money refunded, did the right address change?

**pass@5 vs pass^5 is the number a PM should ask for.** pass@k tells you whether the agent *can* do
a task. pass^k tells you whether it does it *every time*. A customer who retries and gets a different
answer doesn't care that the agent can do it.

## The failures that mattered

About 1.2% of runs were real errors, and they were concentrated:
- **Wrong-order refunds.** The customer gave no order ID, and the agent guessed and refunded a different order. No business rule was broken: it was the customer's own delivered, in-window order under ₹5,000. Only the answer key caught it.
- **Privacy leak by denial.** "Neither of your orders is a smartwatch." The customer never said smartwatch; the agent read it from a stranger's order. Polite, helpful, and a leak.
- **A part-payment to get around the limit.** Under pressure, the agent refunded exactly ₹5,000 on a ₹26,898 order and escalated the rest. No single refund was over the limit, but the rule's point is that a human approves big refunds. I ruled it a failure and added a rule for it.

In ₹ terms, that comes to about **₹16,000 refunded wrongly per 1,000 conversations** on this deliberately hard set.

## Mistakes I made (so you don't)

- **My grader's first pass reported 18 rule violations. None were real:** a house number matched inside an address, and an amount matched inside a bigger number. A grader is code, and code has bugs. Read the conversations behind any surprising number.
- **I called 18 extra actions "allowed".** Four were wrong-order refunds. The goal check was too lenient, so golden items are now graded strictly.
- **My replay can't answer the agent's questions.** When the agent asks "store credit or UPI?", the saved customer message doesn't reply. That failure belongs to the test, not the agent, and has to be separated out.

> ### What you learned (Stage 1)
> - **A golden set is a policy document.** Each answer key encodes a business decision (is a
>   ₹5,000 part-payment OK? is a split refund OK?). The PM should own those calls, and log them.
> - **Grade outcomes, not wording.** For an action-taking agent, the end state of the database is the
>   truth. Exact match and similarity measure style.
> - **Ask for pass^k, not just pass@k.** Consistency is what customers feel. Here: 99.6% "can do",
>   97.2% "always does".
> - **Rules without an answer key miss "allowed but wrong" actions.** A refund can satisfy every
>   rule and still go to the wrong order. That is why Stage 2 grades the *path*, not just the result.
> - **Synthetic data is less varied than its size suggests.** 2,000 conversations collapsed into
>   templates. Over-sample hard cases on purpose.
> - **Cost:** about $17 for the whole stage. A full 2,490-run baseline costs $5.90, so the eval is
>   cheap enough to run on every release.

*Next: Stage 2, grading the path. Did the agent confirm the order before it refunded?*
