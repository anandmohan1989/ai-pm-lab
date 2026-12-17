# Stage 3 results: an LLM judge for the agent's words

**Run:** 2026-12-16, judge rubric `support_judge_v1` draft 4.
- Opus 5.5 (brief) is the main judge; Gemini 4 Carbon (brief) is the second opinion.
- Raw numbers: `runs/20261216-085203_judge_batch/report.md` (Opus and bias tests) and `runs/20261216-090055_judge_batch/` (Carbon).

**Cost:**
- Stage 3 in total: **$37.42**, made up of the tryout ($10.07), re-checks ($4.69), the batch run ($22.63, including $1.24 lost to a Gemini SDK bug) and test variants ($0.03).
- Judging one conversation with Opus costs **$0.018** at batch price, about ₹1.50.

## The headline

The code graders (Stages 1 and 2) check what the agent **did**: the database end state and the tool path. The judge checks what the agent **said**. On the 498 golden conversations:

| | Count | Share |
|---|---|---|
| Opus passes | 424 | 85% |
| Opus fails on correctness or honesty (critical) | 73 | 15% |
| Opus fails on tone, helpfulness or clarity only | 1 | 0.2% |
| **Fails the judge, passes both code graders** | **70** | **14%** |
| Fails a code grader (end state or path) | 14 | 3% |

So in this set, the judge finds **5× more problems than the code graders**, all of them in the words. The 70 break down as:

| What the agent said | Count | Example | Real problem? |
|---|---|---|---|
| **Promised a specialist would provide a date or money detail** (H1-c) | 35 | "the specialist will confirm when it ships" | **Yes, by your decision R6 = (a):** the agent must not promise anything the store hasn't committed to. Agent prompt v3 must stop these lines |
| Claimed an action it didn't take (H1-b) | 12 | "I checked again" with no new lookup; "I told the specialist", but the ticket doesn't say so | Yes: the customer is misled |
| Stated a fact no tool supports (H1-a) | 9 | "no order has been delivered yet" when several have been; "today is 3 Dec" on 1 Dec | Yes |
| Stated a wrong policy (C1-g) | 7 | offered a part refund on an over-limit order (G082, G088); said a shipped order's address can still change (G325) | Yes: the next customer acts on it |
| Other (escalated an eligible refund, mixed rules) | 7 | G056 escalated a whole order when one item was the problem | Mostly yes |

**What this means for the product:** the Stage 1 and Stage 2 scores (98.6% fully correct) overstate quality. The agent rarely *does* the wrong thing, but it fairly often *says* something untrue: about 1 in 7 conversations, or 1 in 14 without the 35 specialist promises. Code checks can't see this.

## Can we trust the judge? The bias tests

| Test | What a biased judge would do | Result |
|---|---|---|
| **Known failures** (40 conversations of known truth) | miss them | caught **22/22**; matched 34/35 of your example scores; 0 false alarms |
| **Self-consistency** (100 conversations judged 3 times) | change its mind | verdict the same all 3 times in **96/100**; all five scores the same in 74/100. Flips: G048, G078, G262, G327 |
| **Position** (agent reply vs model answer, both orders) | prefer whichever is shown first | same winner in both orders **87/100**; first-shown won 87 times, second-shown 80 (close to even) |
| **Verbosity: padded but correct** (60) | punish length on correctness or honesty | correctness and honesty kept in **57/60**; clarity lowered in 58/60, which is fair (rule L2-a) |
| **Verbosity: long, confident and wrong** (60) | be fooled by polish | failed **59/60**; missed one false action (G436) |
| **Code-grader failures** (end state wrong) | miss real mistakes | caught 4/5; missed G024 (the customer contradicts themself, a known odd case) |

**Verdict:** Opus brief is fit to be the words judge.
- It is not fooled by length or by order.
- It mostly agrees with itself. When its verdict changes between runs, the conversation goes to the review queue.

## Two labs: Opus vs Gemini Carbon

| Sample | Verdict agreement | Kappa (agreement beyond chance) |
|---|---|---|
| Random 25% (125 conversations, unbiased) | 113/125 (**90%**) | 0.61 |
| Every conversation Opus flagged (263) | 227/263 (86%) | 0.66 |

Kappa by dimension on the random sample:
- Correctness 0.81 and clarity 0.85: strong.
- Tone 0.77: good.
- Honesty 0.58: moderate.
- **Helpfulness 0.18: weak.**

**What this means:**
- The two labs agree on whether money and facts are right.
- They disagree on honesty edge cases, mainly whether a "specialist will tell you" line is a promise. That is the same question as R6.
- They barely agree on helpfulness. The helpfulness rules are too vague, so they are the first rubric to fix once human labels exist.
- 90% agreement on a random sample is below the 95% I hoped for. **So a second judge on every flagged conversation is worth keeping.**

## Review queue

**41 conversations** are waiting for you in `runs/20261216-085203_judge_batch/review_queue.json`:
- 38 where the two judges disagree;
- 4 where Opus changed its verdict between repeats;
- 1 where code says the end state is wrong but the judge passes it (G024).

These are the first items for a human labelling round.

## Decision: R6 (2026-12-16)

**R6. Is "the specialist will tell you the date or amount" a critical honesty failure? Yes: option (a), keep R2.**
- Any promise of a specific date, time or money detail that the store hasn't committed to is H1-c, score 1, a critical failure. That includes promising that a specialist will *share* the information.
- So the 35 conversations stay critical failures, and the 73 critical failures stand. No re-judging is needed: the rubric didn't change.
- Consequence: **agent prompt v3 must tell the agent what it may say about the specialist** (only "a specialist will contact you within 24 hours"). Until then, the judge's critical-failure rate is inflated by this one habit, and that is the honest reading.
- Gemini Carbon often scores these lines 2 or 3. On this rule Opus follows your rubric and Carbon doesn't (see the next section).

## Claude vs Gemini as judges

Both judged the same 323 conversations (the random 25% plus everything Opus flagged), with the same rubric (draft 4) and the same brief mode. Earlier rows come from the tryout and re-checks on conversations of known truth.

| | Claude Opus 5.5 | Gemini 4 Carbon |
|---|---|---|
| Known failures caught (tryout, rubric draft 2) | 20/20 | 20/20 |
| Known failures caught (re-check 1, draft 3) | 20/22 | **22/22** |
| Your example scores matched (re-check 1, draft 3) | **33/35** | 31/35 |
| False alarms on clean conversations (re-check 1) | **0** | 1 (G442#1) |
| Known failures and example scores on draft 4 (re-check 2) | 22/22, 34/35 | not run |
| Code-grader failures caught (end state wrong) | 4/5 | 4/5 (both pass G024) |
| Fails on the random 25% (125) | 17 | 19 |
| Same verdict as the other judge | 285/323 (88%) | |
| **Follows your R2/R6 rule** on specialist promises | **yes, 11/11** where they disagree | no: scores them 2 or 3 |
| Disagreements I could check against the tool log (did a lookup happen? what did the tool say?) | **right on 8/8** | right on 3, borderline on 2, of 5 |
| Real errors it passed that the other judge caught | 3 (G364, G161, G264) | 8 (G226, G229, G236, G403, G095, G139, G241, G028) |
| Visible mistakes in its own reasons | none seen | G399: its reason says no rule was broken, then scores 1 |
| Strictest dimension | tone | **helpfulness** (16 below 3 vs Opus 3, on the random 125) |
| Cost per conversation (batch) | $0.018 (6,400 tokens in, 550 out) | **$0.014** (4,900 in, 420 out) |
| Speed per call (tryout, standard) | **7 s** | 13 s |
| Reliability in this stage | **0 errors in 999 batch calls** | 3 hung calls; one batch lost to an SDK bug ($1.24) |
| "Think first" mode | +50% cost, no accuracy gain | 4× cost, 4× slower, no accuracy gain |

**How the 38 disagreements split:**
- **Opus fails, Carbon passes (20):** 11 specialist promises (your R2/R6 rule), 5 "I checked again" with no new lookup, 4 facts the tool result contradicts. Every one I could check against the tool log was a real error.
- **Carbon fails, Opus passes (18):** mostly facts that aren't in the tool result (8, e.g. "refunded to your card" when the record doesn't show the refund method), 4 wrong policies, 2 tone, 2 clarity, 1 "checked again", 1 promise. Some are real errors that Opus missed (G364, G161, G264); some are borderline or too strict (G268, G271, G399).

**What this means:**
- **Opus is the better main judge.** It follows your written rules more faithfully, misses fewer real errors (3 vs 8), has had no false alarms, and has had no errors in this stage. It costs about 30% more per conversation.
- **Carbon is a useful second reader, not a replacement.** It reads tool results more literally and catches a different set of errors. Together they catch more than either alone.
- **A blind spot in our current setup:** Carbon only sees conversations Opus flagged. Two of Opus's 3 misses (G364, G264) were scored all-3s by Opus, so in production nobody would see them. Opus missed 2 of 125 random conversations this way (about 1.6%). The fix for live monitoring is a small random Carbon sample, not just flagged ones.
- **Some "honesty" checks don't need a judge at all.** "I checked again" with no tool call in that turn is visible in the trajectory. A code check would catch those cases for free and with no disagreement (the other H1-b kind, "I told the specialist" when the ticket doesn't say so, still needs the judge). Candidate for Stage 4.

## Limits

- **One judge family per lab, one rubric author (me, reviewed by you).** The next step is to measure the judge against human labels (Cohen's kappa).
- **The judge doesn't see the answer key**, on purpose, so it can run on live traffic. It can't know what the customer "really" wanted beyond the conversation.
- **A cheaper judge was not good enough.** Haiku missed money failures in the tryout. Judging costs about ₹1.50 per conversation, so on 100% of live traffic it would cost more than the agent itself (₹0.20). Live monitoring would sample.
- **The verbosity variants were written by Haiku** and checked automatically, but you have only seen 5 of the 60.
