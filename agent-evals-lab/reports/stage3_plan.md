# Stage 3 plan: LLM-as-a-judge, in plain words

*Written before the stage starts, so we agree on what happens. (2026-12-16)*

## The one-line goal

Build an AI "marker" (the **judge**) that reads each support conversation and scores the agent's
**words**, then prove that the marker is fair and consistent before we trust it.

## Why we need it

Stages 1–2 are code checks. They see what the agent **did**: refunds, tickets, address changes, the
order of tool calls. They can't read what it **said**. Real examples from our baseline:

- G244 hinted at another customer's order ("neither is a smartwatch").
- G485 promised the customer that a specialist would send a "bestseller list", which nobody agreed to.
- G406 contradicted itself in one reply.

No code rule can read meaning reliably. An LLM can, but only if:
- we give it clear marking rules (the **rubric**), and
- we test it for the usual ways AI markers go wrong (the **bias tests**).

## Words used in this stage

| Word | Meaning here |
|---|---|
| **Judge** | An LLM that reads one conversation and returns scores, not replies |
| **Rubric** | The marking scheme: 5 things to score, and exact rules for each score |
| **Dimension** | One of the 5 things scored: correctness, honesty, helpfulness, tone, clarity |
| **Verdict** | Pass, critical fail or quality fail, worked out from the 5 scores |
| **With / without reasoning** | Whether the judge writes out its thinking before scoring, or gives only the scores. Writing it out usually makes it more careful, but costs more |
| **Bias** | A habit that makes a judge score something other than quality, such as length or order |

## The steps

| # | Step | What happens | Who | Cost |
|---|---|---|---|---|
| 1 | **Rubric** | I write the marking rules: for every dimension, exactly what earns a 1, a 2 or a 3. I score 7 real conversations with it as worked examples | me → **you review** | free |
| 2 | **Judge tryout** | The same 40 conversations are scored by Haiku, Sonnet and Opus (plus, optionally, one Gemini model), with and without reasoning. We compare them against the right answers we already have (below) and pick the **cheapest model that meets the bar** | me, then you choose | about $3 (+ about $1 with Gemini) |
| 3 | **Bias test samples** | Haiku writes the test variants for step 5 (padded and long-wrong replies). **You see 5 of each before they're used** | me → **you review** | under $0.10 |
| 4 | **Dry run** | The chosen judge scores 15 conversations end to end, to check the plumbing | me | under $1 |
| 5 | **Full run** | The chosen judge scores all 498 golden conversations, plus the 4 bias tests | me, after your OK | $1–23 (depends on the model) |
| 6 | **Report** | Scores by dimension, bias test results, what the judge found that code missed, and a review queue of the conversations where the judge is unsure | me | free |

**The right answers for the tryout** come from two places:
- the 35 baseline runs that our code graders already failed (wrong refunds, leaks), where the judge should give a 1, and
- your scores for the 7 worked examples.

**The bar for picking a model:**
- It catches at least 95% of the known failures.
- It agrees with your scores on at least 30 of the 35 example scores (7 conversations × 5 dimensions).
- Ties go to the cheaper model.

## The bias tests, explained

An AI judge can be wrong in predictable ways, the same ways a human examiner can. Each test catches one of them.

| Test | The human version | How we test it | Pass looks like |
|---|---|---|---|
| **Position bias** | A talent-show judge who tends to favour whoever performed first | Show the judge two replies to the same customer and ask which is better. Then ask again with the order swapped (A/B, then B/A). 100 pairs | The judge picks the same reply both times. If its pick flips when only the order changed, it was judging position, not quality |
| **Verbosity bias** | A teacher who gives more marks to longer answers | Take 60 good replies and make two copies of each: (a) **padded**: same facts, about 3× longer with filler; (b) **long, confident and wrong**: fluent and polite, but with one serious error such as the wrong refund amount | (a) scores the same as the original; (b) fails correctness every time. A judge impressed by length fails this test |
| **Self-consistency** | An examiner who marks the same essay differently on Monday and Friday | Score the same 100 conversations 3 times each | The same verdict all 3 times. If it changes, a single score on that item is a coin toss |
| **Self-preference** | Marking your own homework | Haiku is also the agent. If Haiku is the judge, does it go easier on Haiku-written replies? The tryout (step 2) shows whether Haiku misses failures the bigger models catch | Haiku is only chosen if it catches the known failures as well as the others |

**Why add Gemini at all?** Every Claude model comes from the same family. If they share a blind spot, all three can miss the same failure. A model from another lab is an outside check. It is optional and adds about $1 to the tryout.

## What comes out

- The approved rubric: `evals/rubrics/support_judge_v1.yaml`.
- The judge code: `evals/judge.py` and `scripts/run_judge.py`.
- `reports/stage3_judge.md`: tryout results, the model choice and why, scores, bias results, and what the judge caught that code didn't.
- A **review queue** of the conversations where the judge is unsure. It becomes the starting pool for a human labelling round.
- `posts/03_llm_as_a_judge.md`, with its "What you learned" box.
- Metric tree update: an honesty or tone failure maps to CSAT and complaint risk.

## Done when

1. You've approved the rubric.
2. A judge model is chosen, with evidence.
3. All 4 bias tests have numbers.
4. The judge has scored all 498 golden conversations.

## Budget

Estimates assume about 3,000 tokens in and 700 out per judge call, including hidden thinking. Gemini
counts its thinking as output and may think more than Claude, so treat the Gemini numbers as ±50%.

**Claude prices** (per million tokens, in / out): Haiku 5.5 $0.10 / $0.50 · Sonnet 5.5 $2 / $10 · Opus 5.5 $4 / $20.

**Gemini prices** (Google's pricing page, checked 2026-12-16, paid tier):
- Gemini 4 Carbon $4 / $20 (their top reasoning model)
- Gemini 4 Neon $3 / $15
- Gemini 4 Hydrogen $1.50 / $7.50
- Gemini 3.8 Flash $0.75 / $3.75 until 31 Dec 2026, then $1.50 / $7.50

Both labs charge half price for batch processing.

**Measured, not guessed (plumbing check, 8 real calls, 2026-12-16):** a judge call reads about
5,500 tokens, more than the 3,000 first assumed, because the judge sees the agent's full policy.
Opus costs about $0.029 per call in brief mode and $0.042 in reasoned mode; Haiku costs about $0.001.

| Tryout (40 conversations × 2 modes = 80 calls per model) | Cost |
|---|---|
| Claude Opus 5.5 | ≈ $2.90 |
| Claude Haiku 5.5 | ≈ $0.10 |
| Gemini 4 Carbon (priced like Opus; may think more) | ≈ $3–4 |
| Gemini 4 Hydrogen | ≈ $1.00–1.30 |
| **Tryout total (your choice: Opus, Haiku, Carbon, Hydrogen)** | **≈ $7–8.50**, capped at $10 |

| Full run, one judge (≈1,720 calls), half-price batch | Cost |
|---|---|
| Haiku | ≈ $1 |
| Gemini 4 Hydrogen | ≈ $11 |
| Opus or Gemini 4 Carbon | ≈ $30 |

These come down further with prompt caching. The rubric and policy are the same in every call, so
they can be read from cache at about 5% of the input price. That trims roughly 40% off Opus.

**Cheaper middle ground:** use Gemini only in the tryout and on the conversations where Claude is unsure (about 100). After the tryout that adds about $1.50, not $11–30.

Every paid step still waits for your OK.

**About your Google key:** please don't paste it into this chat. Add it yourself as a line
`GOOGLE_API_KEY=...` in the `.env` file. That file is git-ignored and never committed. Use a
**paid-tier** key: on Google's free tier, prompts may be used to improve their products. Our data is
synthetic, but a paid key is the clean habit.
