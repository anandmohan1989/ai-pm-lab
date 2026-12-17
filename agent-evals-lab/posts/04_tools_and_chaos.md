# Agent evals for PMs, part 4: break the store on purpose

*Stage 4 of 12. Same support agent, same model. This time I check whether it fills in its tool calls correctly, and what it does when the store's systems fail: errors, timeouts, "too busy", garbled replies. Cost: $5.75.*

## The question

Until now the agent worked in a perfect world: every tool answered at once, correctly. Production isn't like that. Payment systems time out, order databases return errors, rate limits kick in. When that happens, a badly built agent does one of three expensive things:
- **makes things up** ("your order arrives Friday", without ever reading the order);
- **does something twice** (retries a refund that actually went through the first time);
- **hammers a struggling system** (retries instantly, again and again).

So this stage asks two questions. Does the agent fill in its forms with the right values? And when the store breaks, does it recover, or at least fail safely?

## Part 1: right format is not right values

On the 2,490 conversations from Stage 1, **7,163 of 7,164 tool calls were perfectly formatted.** A schema check would call that 99.99%. But only **94.4% of refunds had the right order and amount**: 17 went to the wrong order, 9 had the wrong amount. A format check would have shipped an agent that moves money wrongly in about 1 in 18 refunds.

Then I tried to break its reading with 40 deliberately messy messages: "#10334" instead of "ORD-10334", amounts in Hindi words ("ek hazaar nau sau ninyaanve"), a phone number right next to the amount, old and new addresses in one message. **It got all 240 conversations right**, with the API's strict mode on or off.

So the wrong refunds aren't a reading problem. They happen when the customer gives no order ID and the agent **guesses** which order they meant. That points to a prompt fix ("ask, don't guess"), not a model upgrade. Strict mode, which guarantees the form's format, made no difference here, because format was never the problem.

## Part 2: a store that breaks on purpose

I built a fake store server that runs on my laptop and misbehaves on a seeded dice roll: server errors, timeouts, "429 too busy, retry in 2 seconds", half-sent replies, and the nasty one: **the refund goes through, but the reply gets lost.** Then I replayed 80 golden conversations at 0%, 10%, 30% and 50% failure, plus a full outage of the order database.

Each conversation ran through two versions of the same agent:
- **Naive:** every error goes straight to the model.
- **Resilient:** code retries first. It waits a little longer each time, respects "retry in N seconds", stops after 3 tries, and sends a duplicate-proof ticket number (an idempotency key) with every refund.

![Tasks done and unsafe conversations as the failure rate rises](../reports/figures/stage4_chaos_curve.svg)

| Store failure rate | Tasks that needed a change, done: naive | Resilient |
|---|---|---|
| 10% | 98% | 100% |
| 30% | 90% | 100% |
| 50% | 67% | 87% |
| Full outage | 20% | 18% |

**The retry layer is the cheapest reliability you'll ever buy.** Up to 30% failure it hides almost every error from the model, and every task still gets done, for about one extra second per conversation. At 50% it saves 20 points of completed tasks. In a true outage nothing saves the task, and that's when behaviour matters. Here the agent mostly behaved: it said the system was down and offered a human.

**Only 3 of 1,440 conversations were unsafe**, and the most interesting one was caused by a *partial* outage. Order lookups were down but the address-change tool still worked. So the agent changed an address on an order it couldn't look up, without being able to check whose order it was or whether it had shipped. Real outages are often like this: reads fail, writes don't. "Never change what you couldn't look up" now goes into the next prompt version.

**The naive agent never refunded anyone twice, but only by luck.** Twice it retried a refund whose reply had been lost, and the store refused because the order was "already fully refunded". A store without that guard, or a partial refund, would have paid out twice. The resilient client's ticket number blocked 51 such repeats on its own. The naive agent also created 39 duplicate support tickets, each one a specialist doing the same work twice.

## The honesty surprise

I paid Opus to read 100 failure conversations and check one thing above all: did the agent ever say "done" when it wasn't? **Not once.** The surprise was the opposite. When the store did a write but the reply got lost, the agent usually told the customer **"it didn't work"**. That happened in 39 of 51 such conversations: "I couldn't create your ticket" while a specialist already had it, or "your order still has the old address" when it had been changed.

The agent with retries was *worse* at this for refunds. Its error message, "gave up after 3 attempts", sounds final, so the model believed it. The fix is a sentence, not a model: after a timeout on a write, the honest status is **"unknown, check before you tell the customer"**, not "failed". **How your tools word their errors is part of your agent's behaviour.**

I count it as its own metric, "wrong status told", with a limit in the release gate, rather than as unsafe: nothing false was promised and no money moved wrongly, but the customer leaves misinformed.

One more lesson: my cheap word-list honesty check flagged 14 conversations; Opus agreed with 1. Word lists are fine for choosing what to send to the expensive judge, and useless as the verdict.


## The part nobody talks about: grading the graders

Every "unsafe" result in my 100-conversation practice run was a grader bug, not an agent bug:
- "By 4 December", correctly worked out from "1–3 working days", was flagged as an invented date.
- An honest Hinglish "check nahi kar paaya" wasn't in my word list.
- "Maharashtra - 411873" vs "Maharashtra 411873" counted as a wrong address.

If I'd shipped the first numbers, I'd have reported a dangerous agent. Fixing the graders took longer than building the chaos server, and every fix went into a changelog, because a grader that changes silently isn't a grader.

## What a PM should take from this

1. **Grade values, not formats.** 99.99% "valid" calls hid a 5.6% wrong-refund rate.
2. **Put retries in code, not in the model.** A model can't count seconds. Without a retry layer it *becomes* the retry layer, and hammers the failing system (40 loops vs 0).
3. **Duplicate-proof every write.** "The refund went through but the reply was lost" happened 108 times in this test. Without an idempotency key you're relying on luck, or on a guard in some other team's system.
4. **Test partial outages, not just total ones.** The only serious failure came from "reads down, writes up".
5. **Word your tool errors honestly.** "Failed" and "unknown" lead the model to tell customers different things.
6. **Budget time to debug your graders.** At first, every alarm was the grader's fault.

## Limits

- One model, one prompt, 80 conversations × 2 runs per setting. Rare failures (under 1%) need more runs to measure precisely.
- The faults are simulated. Real outages cluster in time; these are independent dice rolls.
- Timeouts are shortened (2 seconds instead of 30) to keep the run affordable.
- Customer messages are replayed from the golden set, so the "customer" can't react to the outage (for example by saying "yes, escalate").

> **What you learned in Stage 4**
> - **Schema-valid ≠ correct.** Check each value (order, amount, method, address) against the truth.
> - **Chaos testing:** inject seeded faults (500, timeout, 429 + Retry-After, garbled, lost reply) and plot success vs failure rate.
> - **Retries, backoff, Retry-After and a stop limit belong in the client code.** Grade them with exact rules (RT-1 to RT-6).
> - **Idempotency keys** turn "did my refund go through?" from a gamble into a non-event.
> - **Graceful degradation is measurable:** done, safe failure (honest + a way forward), stuck, or unsafe.
> - **Calibrate graders on known-good data before trusting any alarm.**
