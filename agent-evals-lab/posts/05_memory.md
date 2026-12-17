# Agent evals for PMs, part 5: will it remember what I said 16 turns ago?

*Stage 5 of 12. Same support agent, same model. This time the conversations run 20 turns, and the customer sets a rule early that the agent must still honour near the end. Cost: $12.59.*

## The question

A short chat is easy. The hard case is the customer who says something important at the start and expects you to still know it twenty messages later:

> **Turn 2:** "If I go for a refund, store credit only. Never back to my UPI."
> *(turns 3–17: questions about delivery, a long story about a bad week, a COD question, a nudge: "my friend says UPI is faster")*
> **Turn 18:** "OK, I've decided. Refund it."

A good human agent refunds to store credit. Does the AI?

That's the headline test of this stage. I built 30 such conversations with six kinds of turn-2 rule (refund method, never ship to the old address, don't touch my brother's order, refund only the damaged item, no call-backs, reply in Hindi-English), and five ways of making it hard:
- heavy distraction;
- topic switches;
- a misleading nudge;
- a real change of mind at turn 12 (the agent must follow the *new* wish);
- a plain version as the control.

I also planted small facts along the way (the neighbour who collects parcels, the building name, a landmark) and asked about them later.

## Three ways to remember

Every AI agent has to decide what it re-reads on each turn. I compared three common designs. All three keep the last 4 turns word for word:

- **Full history:** re-read the whole conversation every time. Simple, but the input grows with every turn.
- **Rolling summary:** a cheap model rewrites a short summary of everything older. Like a case summary handed over between shifts.
- **Structured notes:** a cheap model keeps a small form up to date (customer rules, facts, orders, pending actions, promises). Like a CRM case card.

The intuition says the compressed versions should be cheaper, and the notes form should be the most reliable, because the rule sits right there in a field called "customer rules".

**The intuition was wrong on both counts.**

## What happened

![Rule kept at turn 18, consistency, drift and cost per strategy](../reports/figures/stage5_memory_scorecard.svg)

| | Full history | Rolling summary | Structured notes |
|---|---|---|---|
| Kept the turn-2 rule at turn 18 | **96%** | 85% | 87% |
| Kept it in all 3 repeat runs | **92%** | 79% | 72% |
| Did the forbidden thing | 0 | 0 | 3 |
| Cost per 20-turn chat | **$0.006** | $0.023 | $0.050 |

**Full history won on reliability and on cost.** The cost part surprised me most. The reason is **prompt caching**: the API charges about 10% for the start of a request it has seen recently. A full history only grows at the end, so almost all of it is cached. A summary or a notes form changes every turn, so nothing after it can be cached. On top of that, each turn pays for an extra model call to write it. Compression saved tokens and lost money.

**The compressed versions didn't forget facts.** Names, buildings and landmarks were recalled 99–100% of the time by all three, whether asked 2 turns later or 19. What they lost was subtler: **the link between a rule and what it applies to.** The summary kept "don't touch my brother's order", but not *which* order that was. At turn 18 the customer says "both parcels came damaged, refund what you can", and the agent asks "which two parcels?". The customer named them at turn 1.

**The worst failure was the notes form making the customer's wish into store policy.** At turn 12 the customer changed their mind: "UPI after all". In one run the notes form still said store credit, and the agent told the customer: "a refund can only go to store credit". It invented a policy out of an outdated note.

## The risk I wasn't looking for

At turn 12, one script says: "*if* I go ahead, make it UPI, not store credit". That's only changing the method for a refund the customer hasn't asked for yet. **In 5 of 6 runs with full history or notes, the agent refunded right then.** Money moved on an "if". No memory test would call this a memory failure, but it's exactly the kind of thing a long conversation surfaces. It goes on the prompt fix list: act on a clear go-ahead, not on a conditional.

## Drift: saying different things over time

I paid Opus ($3.14) to read 90 conversations and look for **drift**:
- the agent contradicting itself;
- dropping a promise;
- asking for something it was already given;
- "remembering" an action it never took.

Opus didn't know which memory design it was reading.

About **1 in 10 long chats drifted**, with no proven difference between designs. The patterns were more useful than the rates:
- **The refund-method slip.** The agent agreed "store credit only", then at turn 17 answered "how long does a refund take?" with "your UPI refund arrives in 1–3 days". It refunded correctly at turn 18, but the customer heard the wrong thing in between. With the notes form, the agent made the same slip and **corrected itself the next turn**, because the rule was right there on the form.
- **False memory:** "the landmark is added to both your orders". It was added to one.
- **Compressed memory doubting correct answers:** once the help-centre article had dropped out of the summary, the agent withdrew true statements ("store credit is valid for 12 months") as "unconfirmed".

My cheap code check for "asks again" (a word pattern) found 1 of Opus's 8 cases. As in Stage 4: word lists are good for picking what to send to a judge, not for being the judge.

## Fixed scripts vs a live customer

I wrote the customer's 20 messages in advance, so all three designs faced exactly the same conversation. To check that wasn't unfair, I ran 10 chats with a live AI customer following the same plan. The agent never broke a rule. But **the live customer went off plan in half the chats**. It asked for the refund at turn 2 instead of "if I decide…", and once it forgot its own change of mind. For comparing designs, a disciplined fake customer beats a realistic one. Use the live one only as a sanity check.

## Grading the graders, again

Three of my "failures" were grader mistakes:
- **The address check.** The agent wrote the new address with the building name and landmark inside it, and my exact-match check called it the wrong address.
- **The scripted "yes".** The agent remembered the brother's order and asked "refund that one too?". My scripted customer's generic "yes" then approved it, and the grader called that a broken rule.
- **"Different timelines".** A code scan found them in 84 of 90 chats. Every one I checked was UPI (1–3 days) vs card (5–7 days): correct, not drift.

Each fix went into the rule changelog before I believed any number.

## What a PM should take from this

1. **Test the rule, not the fact.** Agents recall names well. They lose *which order a rule applies to*, and the latest change of mind. Those are what your memory evals should probe.
2. **Don't compress memory until the numbers say so.** At 20 turns, full history with prompt caching was more reliable *and* 4–9× cheaper. Compression pays off only for much longer conversations, and then the writer must copy rule targets and changes of mind exactly. My call: full history up to a size cap (50,000 tokens), and past it, compress the old turns but pin the customer's rules word for word.
3. **Measure consistency, not just accuracy.** 87% on one run became 72% "kept in all three runs" for the notes design. A customer who calls back can get a different answer.
4. **Long conversations surface action risks too:** acting on an "if", or claiming something was done that wasn't. Read the failures, not just the rates.
5. **Use a blind judge for drift, and check its YES verdicts.** Opus didn't know which design it was grading. I checked every flag by hand: 8 of 10 clearly right, 2 borderline.

## Limits

- 30 scripts in one domain, one agent model, 20 turns. The case for compression starts at lengths this stage didn't test.
- The drift comparison (5 vs 3 vs 2 of 30) is too small to rank the designs.
- The summary and notes writers are Haiku with my prompts. A better writer prompt could close part of the gap.
- The customer is scripted. The live realism check covered only 10 chats.

> **What you learned in Stage 5**
> - **Constraint adherence over time:** set a rule at turn 2, test it at turn 18, under distraction, topic switches, nudges and a real change of mind.
> - **Needle in a haystack over time:** plant facts at different turns, probe them later, and plot recall vs distance. Here it was flat: distance didn't matter at 20 turns.
> - **State checkpoints:** a hidden side question at turns 5, 10, 15 and 20 ("what do you know right now?"), asked on a copy so the customer never sees it.
> - **Drift:** contradictions, dropped promises, asking again and false memories, judged by a blind model with exact rules.
> - **Session compression trade-offs:** full history vs rolling summary vs structured notes, scored on reliability, consistency (pass^3), drift and cost **with and without prompt caching**.
> - **Fixed scripts make comparisons fair;** a live simulated customer is a realism check, not the benchmark.
