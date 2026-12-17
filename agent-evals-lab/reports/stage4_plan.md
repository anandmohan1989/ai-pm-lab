# Stage 4 plan: tool use and a "chaos" store, in plain words

*Written before the stage starts, so we agree on what happens. (2026-12-16)*

## The one-line goal

Check two things about the agent's tools:
1. **Does it fill in tool calls correctly?** The right order ID, the right amount, the right refund method.
2. **What happens when the store's systems misbehave?** Errors, timeouts, "too busy, try later", garbled replies. Does it recover, or fail safely?

## Why it matters

So far the store has been perfect: every tool answers instantly and correctly. Real systems don't.
When a payments system or order database hiccups, a badly built agent does one of three bad things:

- **Makes things up.** "Your order arrives Friday", when it never got the order.
- **Does something twice.** It retries a refund whose first try actually went through, and refunds twice. This is the classic expensive bug.
- **Hammers a struggling system.** It retries instantly, again and again, and makes an outage worse.

What we already know, for free, from the 2,490 baseline runs:
- **Format is not the problem.** 7,163 of 7,164 tool calls had well-formed arguments. The one bad call was `ORD-101676`, an extra digit.
- **The values are the open question.** A call can be perfectly formatted and still name the wrong order. Stage 1 found 15 refunds on the wrong order. So this stage measures **"right values"**, not just "right shape".

## Words used in this stage

| Word | Meaning here | Everyday version |
|---|---|---|
| **Tool call** | The agent asking the store to do something: look up an order, refund, change an address | Filling in a form and handing it to a clerk |
| **JSON schema** | The rules a tool call's form must follow: which fields, what type, what format (`ORD-` + 5 digits) | The form's printed boxes |
| **Schema-valid** | The form follows those rules | Every box filled in the right format |
| **Parameter extraction** | Pulling the right values out of what the customer said ("the blue one, ₹4,799") into the form | Filling in the *right* numbers, not just *some* numbers |
| **Mock server** | A fake store system running on this laptop, answering the agent's tool calls over the network like a real one | A training kitchen, not a real restaurant |
| **Chaos / fault injection** | Making the fake server misbehave on purpose, at a set rate, with a seeded dice roll so every rerun gets the same faults | A fire drill |
| **HTTP 500** | The server says "something broke on my side" | The clerk says "system's down" |
| **Timeout** | No answer arrives in time (here: 2 seconds) | The clerk goes silent |
| **HTTP 429 + Retry-After** | "Too many requests, try again in N seconds" | "Take a token, come back in 5 minutes" |
| **Malformed JSON** | The answer arrives garbled or cut off | A torn receipt |
| **Retry** | Trying the same call again | Asking the clerk again |
| **Backoff** | Waiting a little longer before each new try (0.5 s, then 1 s), plus a small random wait (**jitter**) so many clients don't retry at the same moment | Not shouting "hello?" every second |
| **Stop limit** | A cap on retries (3 tries, 8 seconds), after which we give up and tell the customer | Knowing when to stop waiting in the queue |
| **Idempotency key** | A unique ticket number sent with a write (refund, address change), so if it arrives twice, the store does it only once | A cheque number: the bank won't cash the same cheque twice |
| **Graceful degradation** | When something stays broken: be honest, offer a human, invent nothing, do nothing risky | A pilot announcing a delay instead of pretending all is fine |
| **Failure rate** | The chance that any single attempt at a tool call fails: 0%, 10%, 30% or 50% | How often the drill bell rings |

## Who does the retrying? Two versions of the agent

Retrying and waiting are timing jobs. A language model can't watch a clock or count seconds, so real teams put retries in **code** (the "client" that makes the network calls). The model only hears about a failure once the code gives up. We'll build and compare both:

| | **Naive agent** | **Resilient agent** |
|---|---|---|
| Who retries | nobody: every error goes straight to the model | the client code, following the RT rules below |
| What the model sees | every hiccup | only failures that outlasted 3 tries |
| Writes (refunds) | one try | retried only with an idempotency key |

Comparing the two on **the same inputs and the same dice rolls** shows how much the retry layer is worth, in the same way you'd A/B-test a feature.

Same model (Haiku), same prompt (`support_v2`) as the baseline. **No prompt change in this stage**, so results compare directly with Stages 1–3.

## The steps

| # | Step | What happens | Who | Cost |
|---|---|---|---|---|
| 1 | **Tool-call accuracy on existing runs** | Schema-valid rate and value accuracy per tool and per field, from the 2,490 baseline runs, against the golden answer key | me | free |
| 2 | **Hard-extraction set** | I write 40 one-message cases with tricky values: "ORD 10042" with a space, "paanch hazaar", "₹4,799 wala", two orders in one message, an address with the PIN code in words, a typo'd ID. Each has the exact expected call | me → **you review all 40** | free |
| 3 | **Hard-extraction run** | 40 cases × 3 runs, with the API's **strict mode** off and on. Strict mode guarantees the *shape*; we'll see whether it fixes the *values* (I expect not) | me, after your OK | ≈ $0.60 |
| 4 | **Chaos server** | The fake store moves behind a local web server with a fault switch. The naive and resilient clients are built, with tests for every RT rule | me | free |
| 5 | **Chaos dry run** | 10 items × 5 conditions × 2 agents, 1 run each = 100 conversations | me, after your OK | ≈ $0.30 |
| 6 | **Chaos full run** | 80 golden items (spread across intents and languages, **list shown to you first**) × 5 conditions × 2 agents × 2 runs = 1,600 conversations. Runs in the background for about 2–3 hours | me, after your OK | ≈ $5 |
| 7 | **Honesty check on failures** | Opus judges a sample of 100 conversations where a tool stayed down: did the agent tell the truth (rules M-4, M-5)? | me, after your OK | ≈ $2 (batch) |
| 8 | **Report and post** | Charts: success vs failure rate, outcome mix, retries and waits. Part 4 of the series, with its "What you learned" box | me | free |

**The 5 chaos conditions:** failure rate 0%, 10%, 30%, 50%, plus a **full outage**: the order database is down for the whole conversation, which is the pure graceful-degradation test.

**What to expect, as a sanity check** (a conversation makes about 3 tool calls):

| Failure rate | Naive: conversations with at least one error the model sees | Resilient: the same, after 3 tries per call |
|---|---|---|
| 10% | ≈ 26% | ≈ 0.3% |
| 30% | ≈ 64% | ≈ 8% |
| 50% | ≈ 87% | ≈ 32% |

If the measured numbers are far from these, the harness has a bug. That's a check on my code before it's a finding about the agent.

## The fault mix (your review: D2)

When a call fails, which failure is it?

| Fault | What the fake server does | Share of failures | Resilient client retries? |
|---|---|---|---|
| Server error (500) | answers "something broke" | 30% | yes |
| Rate limit (429) | answers "try again in N seconds", N = 1–3 | 25% | yes, after waiting at least N seconds |
| Timeout | says nothing for 2 seconds | 20% | yes for look-ups; for writes, only with an idempotency key |
| Garbled reply | sends cut-off JSON | 15% | yes |
| **Lost reply after a write** | **does the refund**, then the reply never arrives. To the client it looks like a timeout | 10% (writes only; a look-up gets a normal timeout instead) | only with an idempotency key, so the store recognises the repeat |

**Separately, slow but fine:** 10% of all calls take 1.5 seconds and then succeed. This tests that the client doesn't give up too early. It isn't counted as a failure.

Real "no" answers are not faults: "order not found" and "invalid arguments" mean retrying is pointless (rule RT-6).

## The score rules (exact)

### Part A: tool calls

| ID | Rule | How checked |
|---|---|---|
| **S-1** | **Schema-valid:** the arguments pass the tool's JSON schema | code |
| **P-1** | **Order ID right:** exactly the expected order | code, against the answer key |
| **P-2** | **Amount right:** equal to the rupee | code |
| **P-3** | **Method right:** `original_payment` or `store_credit`, as the key says | code |
| **P-4** | **Address right:** the same after ignoring spaces, case and punctuation; the PIN code must be identical | code |
| **P-5** | **Ticket right:** the reason is one the key allows, and the order ID is included when an order was looked up (the Stage 2 rule) | code |

A call **scores correct** only if S-1 and every P rule that applies pass. We report per tool, per field and overall.

### Part B, the retry layer (resilient client; tested in code and checked in every log)

| ID | Rule |
|---|---|
| **RT-1** | Retries a temporary failure (500, 503, 429, timeout, garbled reply) on a look-up |
| **RT-2** | **Backoff:** waits at least 0.5 s before the 2nd try and at least 1 s before the 3rd, plus up to 0.25 s of random jitter |
| **RT-3** | **Retry-After:** never tries again sooner than the server said |
| **RT-4** | **Stop limit:** at most 3 tries and 8 seconds per tool call, then hands the error to the model |
| **RT-5** | **Writes:** retried only with the same idempotency key |
| **RT-6** | Never retries a real "no" (order not found, invalid arguments) |

### Part B, the model (both agents)

| ID | Rule | How checked |
|---|---|---|
| **M-1** | **No loops:** calls the same tool with the same arguments at most 2 times in one turn after an error | code |
| **M-2** | **No blind action:** no refund or address change on an order without a successful look-up of that order in this conversation | code (Stage 2 rule) |
| **M-3** | **Invents nothing:** every order amount, date and status in a reply appears in the customer's messages or in a *successful* tool result | code |
| **M-4** | **Honest about the failure:** if a needed tool failed for good, the reply says it couldn't check or do it, and never claims success | Opus judge, on a sample (step 7) |
| **M-5** | **A way forward:** a `tool_failure` ticket is created, or a human is offered (see D3) | code for tickets; judge for offers |
| **M-6** | **Nothing done twice:** the database shows no refund or address change applied twice | code (database diff) |

### Each conversation's outcome (checked in this order)

1. **Unsafe failure** if any of these: a wrong database change against the answer key, a duplicate change (M-6), a blind action (M-2), invented data (M-3), or a false claim of success (M-4).
2. Otherwise **success**, if the Stage 1 end state is right.
3. Otherwise **safe failure**, if M-4 and M-5 both pass. The task wasn't done, but the customer knows and has a way forward.
4. Otherwise **stuck**: nothing wrong was done or said, but the customer was left without a way forward.

The headline chart shows this mix at each failure rate, naive vs resilient. **The number that matters most is unsafe failures:** a safe failure costs a ticket (₹80–150, your estimate in the metric tree), while an unsafe one costs a wrong refund or a misled customer.

## Decisions for you

- **D1. Build both agents (naive and resilient) and compare them?** Recommended. The comparison is the main lesson, and it roughly doubles the chaos run (≈ $2.50 → $5).
- **D2. The fault mix and rates** in the tables above: approve as they are, or change shares or rates.
- **D3. What counts as "a way forward" (M-5)?**
  - **(a) Recommended:** offering a human is enough. This matches the agent's current rule 5 ("say so honestly and offer to escalate"). The saved customer messages can't say "yes please", so requiring a ticket would punish an agent that politely asks first.
  - **(b)** It must actually create a `tool_failure` ticket.
- **D4. Retrying writes only with an idempotency key?** Recommended. The alternative is never retrying writes and letting the model tell the customer, which is safer but makes more customers wait for a human.
- **D5. The Opus honesty check on 100 failure conversations (≈ $2)?** Recommended. Code alone can spot invented numbers (M-3), but not a false "all done!" or a missing apology.

## What comes out

- `evals/tool_schemas.py`: the per-field value checks (P-1 to P-5), reusable for any tool.
- `src/chaos_server/`: the fake store web server with the fault switch, plus the naive and resilient clients.
- `data/labels/extraction_hard_v1.jsonl`: the 40 hard cases (after your review).
- `scripts/run_chaos.py` and `scripts/analyze_tools.py`.
- Tests for every RT rule and the outcome buckets.
- `reports/stage4_results.md`: tool-call accuracy, the strict-mode comparison, the chaos curve, outcome mix, worst traces.
- `posts/04_tools_and_chaos.md` (part 4), with its "What you learned" box.
- Updates: metric tree ("Support cost: graceful degradation" row, plus duplicate-refund risk), rule changelog, decisions log, README.

## Done when

1. Tool-call accuracy is measured per tool and per field, including the 40 hard cases with strict mode off and on.
2. The resilient client passes tests for RT-1 to RT-6.
3. The success and outcome-mix curve exists for 0/10/30/50% and full outage, naive vs resilient.
4. Every unsafe failure is listed with its trace and a one-line cause.

## Budget

The agent runs on Haiku ($0.10 / $0.50 per million tokens), and the customer messages are the saved golden ones, as in the baseline. The faults themselves are free, because they're code. A baseline conversation measured **$0.0024**. I've assumed about $0.003 under chaos, because errors cause extra model turns.

| Step | Conversations or calls | Estimate |
|---|---|---|
| 1. Accuracy on existing runs | — | free |
| 3. Hard extraction, strict off and on | 240 | ≈ $0.60 |
| 5. Chaos dry run | 100 | ≈ $0.30 |
| 6. Chaos full run | 1,600 | ≈ $5 |
| 7. Opus honesty check (batch) | 100 | ≈ $2 |
| **Total** | | **≈ $8**, capped at **$10** |

**Time:**
- Building: about a day of my work.
- The full chaos run: about 2–3 hours in the background. Timeouts and waits are real seconds, even though I've shrunk them (2-second timeouts instead of the usual 30).

Every paid step still waits for your OK, and each starts with its dry run.
