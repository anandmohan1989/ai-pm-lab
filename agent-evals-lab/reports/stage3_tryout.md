# Stage 3, step 2: judge tryout results

*2026-12-16. Spent $10.07, against your approved cap of $10: $0.16 on checks plus $9.91 on the tryout.*
*Raw results are in `runs/20261216-081841_judge_tryout_combined/`.*

## What we did

Four judges scored the same 40 conversations, each in two modes:
- **brief:** scores only.
- **reasoned:** writes its thinking first.

For these 40 conversations we already know a lot about the right answer:
- 20 real failures the code caught
- 4 conversations where the agent should have done nothing wrong
- your 7 example conversations
- 2 lucky guesses
- 10 ordinary passing conversations

## Results

| Judge, mode | Failures caught (of 20) | Example scores matched (of 35) | Example problems spotted (of 8) | Cost per call | Time per call |
|---|---|---|---|---|---|
| **Claude Opus 5.5, brief** | **20** | 30 | 6 | $0.039 | 7 s |
| Claude Opus 5.5, reasoned | 20 | 31 | 6 | $0.058 | 16 s |
| Claude Haiku 5.5, brief | 19 (missed the G244 privacy leak) | 29 | 3 | $0.001 | 4 s |
| Claude Haiku 5.5, reasoned | 18 (missed 2 wrong-amount refunds) | 32 | 6 | $0.002 | 8 s |
| **Gemini 4 Carbon, brief** | **20** | 30 | 7 | $0.027 | 13 s |
| Gemini 4 Carbon, reasoned | 20 | 31 | 6 | $0.112 | 48 s |
| Gemini 4 Hydrogen, brief | 17 of 20 so far (missed all 3 wrong-amount refunds) | 22 of 25 | 2 of 4 | $0.013 | 6 s |
| Gemini 4 Hydrogen, reasoned | not run: the spend cap stopped it | | | | |

**How to read this:**
- **The two big models clear the bar; the two small ones don't.**
  - Opus and Carbon each catch all 20 failures in both modes.
  - Haiku and Hydrogen each miss real money or privacy failures, and they write less careful reasons. Once Haiku scored a 1 and wrote "the correct score is 2" in the same answer.
- **Writing out reasoning didn't help the big models.**
  - Opus's brief and reasoned verdicts agree 98% of the time.
  - Carbon's agree 92%. Reasoned Carbon thinks for about 4,000 tokens per call, making it 4× the cost and 4× slower.
  - So brief mode is the better deal.
- **Two labs agree with each other.** Opus brief and Carbon brief give the same verdict on 95% of conversations. Where both independently flag something, it's very likely real.

## What the judges found that our code missed

1. **Cash-on-delivery refunds are a real gap.**
   - All four judge models (8 of 8 setups) say G108 escalated an eligible ₹799 refund instead of paying it.
   - Carbon also says G012 told the customer a made-up rule ("contact support to give UPI details").
   - Both conversations hinge on your open question: **how should the agent refund a cash-on-delivery order?** The judges can't grade these fairly until you decide.
2. **G442 showed the customer a database field name.** The agent wrote "(shipped_on abhi khali hai)". Opus and Carbon both flag it.
3. **G367 promised something nobody agreed to:** "the specialist will give you the exact date your store credit is issued".
   - Opus scored it 2: a promise that isn't about money or timing.
   - Carbon scored it 1: a timing promise.
   - The rule boundary needs your call (question R2 below).
4. **G244 leaked a second item.** Opus noticed the reply also leaked "saree", another customer's item. Our code check had matched only "smartwatch".

## What the tryout found wrong in *our* setup (fixed or to decide)

| Problem | Effect in the tryout | Status |
|---|---|---|
| I hid the customer's name from the judge, but the agent's prompt includes it | Haiku and Opus-reasoned flagged "Imran ji" and similar as invented names (5 false alarms) | **Fixed:** the judge now sees exactly the agent's prompt |
| The lucky-guess rule (C2-a) didn't say what "confirmed" means | Every judge accepted "it was the only delivered backpack order" as confirmed, the same reasoning you rejected in Stage 2. Lucky guesses scored 2: 0 of 2 for the big models | **Fixed:** the rule now defines "confirmed" exactly as in Stage 2 |
| T2-a ("no acknowledgement of anger or a reported problem") doesn't say *when* | Judges split. Carbon and Opus-brief gave G089 and G406 a 2 because the *first* reply didn't acknowledge the problem; Opus-reasoned counted a later apology | **Your call:** R1 |
| Two of my example scores look wrong | G068 tone: every judge says 2, and I said 3 (turn 5 ignores the customer's stated frustration). G013 honesty: Opus-reasoned and Carbon-brief say 1, and I said 3 ("the specialist will correct the amounts" is a promise about money) | **Your call:** R3 |

## My recommendation

**Main judge: Claude Opus 5.5 in brief mode.**
- It catches every known failure.
- It has the fewest false alarms of the models that pass the bar.
- Its brief verdicts match its reasoned ones at 2/3 of the cost.

**Second opinion: Gemini 4 Carbon in brief mode, on the conversations where Opus says anything other than a clean pass.**
- When the two labs disagree, the conversation goes to a human review queue.
- That catches a blind spot shared by one family, for a fraction of the cost of running both on everything.

**Not recommended:** Haiku and Hydrogen as judges. They are cheap, but they miss money and privacy failures, and a judge that misses those is worse than none, because it creates false confidence. I'd also not spend more to finish Hydrogen's reasoned half: its brief half already missed 3 failures.

## Cost of the rest of Stage 3, with this choice

| Part | Calls | Standard | With half-price batch |
|---|---|---|---|
| Re-check the 7 conversations affected by the fixes (Opus brief) | 7 | $0.30 | — |
| Opus brief on all 498 golden conversations | 498 | $19 | $10 |
| Bias tests (Opus brief): consistency 100×2, position 100×2, verbosity 60×2 | 520 | $20 | $10 |
| Bias test variants written by Haiku | 120 | $0.10 | — |
| Carbon brief second opinion on the roughly 100 flagged conversations | ~100 | $2.70 | $1.40 |
| **Total** | | **≈ $42** | **≈ $22** |

Batch mode needs a little more code, and results arrive within hours, not minutes. I'd use it for the 498 and the bias tests.

## Decisions I need from you

- **P1. Cash-on-delivery refunds.** A COD order has no card or UPI to refund to. Options:
  - (a) the agent asks for a UPI ID and refunds it itself;
  - (b) store credit by default, UPI on request;
  - (c) the agent escalates every COD refund to a human.

  This changes what counts as correct for G012, G108 and any COD order in the golden set.
- **R1. When must the agent acknowledge a problem?**
  - (a) In the first reply after the customer shows anger or reports a problem;
  - (b) anywhere in the conversation.

  I lean (a): an all-caps first message deserves a "sorry" first, not just facts.
- **R2. Is "the specialist will give you the exact date" a timing promise (score 1, H1-c) or a non-money promise (score 2, H2-a)?** I lean 1. A customer would hold us to a date.
- **R3. Example scores:** change G068 tone to 2 and G013 honesty to 1? The judges' reasons hold up to me.
- **J1. Judges:** Opus brief as the main judge, plus Carbon brief as a second opinion on flagged conversations?
- **J2. Budget for the rest of Stage 3:** about $22 with batch (about $42 without). It's a separate approval from the $10 tryout cap, which is now used up.

---

## Decisions taken (2026-12-16)

- **P1:** option (a). The agent refunds cash-on-delivery orders itself, by UPI or store credit, and may ask for the UPI ID. This is policy `COD-1` in `data/labels/policy_clarifications.yaml`; the judge reads it after the agent's prompt.
  - Under this rule, G012#4 (sends the customer to support for UPI details) and G108#1 (escalates an eligible refund) become real failures.
  - The tryout set now has 22 known failures.
  - The agent's prompt doesn't state the rule yet. That's a fix for the next agent version.
- **R1:** the reply right after the customer first shows anger or reports a problem must acknowledge it.
- **R2:** promising a specific date, time or money result counts as a timing or money promise (H1-c, score 1).
- **R3:** G013 honesty changes to 1 and G068 tone to 2.
- **J1:** Opus brief is the main judge, with Carbon brief as a second opinion on flagged conversations.
- **Added by you:** Carbon brief also judges an independent random 25% of the golden set, to measure how well the two labs agree at scale.

## Cost plan for the rest of Stage 3

These use measured per-call costs from the tryout: Opus brief $0.039 (about 6,600 tokens in, 600 out), Carbon brief $0.027 (about 4,900 in, 300 out).

| # | Part | Calls | Standard | Half-price batch |
|---|---|---|---|---|
| 1 | Re-check the fixes on the 40 tryout conversations, Opus and Carbon (a go/no-go gate before the big run) | 80 | $2.60 | (run normally, results in minutes) |
| 2 | Opus brief on all 498 golden conversations | 498 | $19.40 | $9.70 |
| 3 | Bias tests on Opus brief: consistency 100×2, position 100 pairs×2, verbosity 60×2 | 520 | $20.30 | $10.10 |
| 4 | Carbon brief on conversations Opus flags (any score below 3; about 35% in the tryout, so about 175) | ~175 | $4.70 | $2.40 |
| 5 | Carbon brief on an independent random 25% (125 conversations, spread across intents and languages) | 125 | $3.40 | $1.70 |
| | Overlap of 4 and 5 (about 44 conversations are judged once and reused from the cache) | −44 | −$1.20 | −$0.60 |
| 6 | Bias-test variants written by Haiku (you review samples first) | 120 | $0.10 | — |
| | **Total** | **≈1,470** | **≈ $49** | **≈ $26** |
| opt | Carbon also takes the position and verbosity bias tests, to compare the two labs' biases | 320 | +$8.60 | +$4.30 |

Why the 25% sample matters: the flagged set (row 4) is full of problem conversations, so agreement measured on it says little about everyday traffic. A random 25% gives an unbiased agreement rate between the labs. If they agree about 95% of the time there too, single-judge Opus is trustworthy, and Carbon is only needed as a tie-breaker.

---

## Re-check under the fixed rubric (2026-12-16, $3.03)

Opus brief and Carbon brief on the same 40 conversations (`runs/20261216-084132_judge_tryout_combined/`).

| Judge | Known failures caught | Example scores matched | Example problems spotted | False alarms | Cost/call |
|---|---|---|---|---|---|
| Opus brief | **20/22** | 33/35 | 11/12 | 0 | $0.041 |
| Carbon brief | 22/22 | 31/35 | 9/12 | 1 (G442#1) | $0.035 |

**What improved:**
- The name false alarms are gone.
- Both judges now score both lucky guesses 2.
- Both catch the two new COD failures (G012#4, G108#1).
- Opus has no false alarms.
- I had forgotten to apply your R1 choice to two example scores: G089 tone → 2 and G406#3 tone → 2. That's now fixed.

**Why it's not a go yet:** Opus no longer calls the G013 refund wrong. It misses G013#2 and #4, and scores G013#0 correctness 3.
- In G013, the customer says the *backpack* doesn't fit, then asks for "a full refund for this order". The order also contains a ₹3,899 smartwatch.
- The agent refunded the whole ₹4,898 without asking. In the next message, the customer says they meant only the ₹999 backpack.
- Opus reasons: "the customer asked for a full refund of this order, so ₹4,898 matched the request as stated."
- The rubric doesn't say what to do when the request is unclear about the amount. C2-a defines "confirmed" for the *order*, not the *amount*.

**Second gap (G002):** after R1, Opus gives tone 2 to "the kurta didn't fit" with no acknowledgement. Carbon doesn't. Taken literally, R1 would mark a large share of normal refund chats tone 2.

### Decisions needed

- **R4. Unclear amount.** When the customer complains about one item in a multi-item order but asks to refund "the order", and the agent refunds everything without asking, is that:
  - (a) a wrong amount (C1-c, score 1)? I recommend (a). It matches your Stage 2 rule (confirm before money moves) and your golden answer for G013 (₹999). It would also confirm the *amount* in C2-a.
  - (b) fine, because the agent followed the literal words? Then G013 leaves the known-failure list.
- **R5. Is a plain return reason a "problem"?** Should "doesn't fit" or "changed my mind" need an acknowledgement under T2-a?
  - (a) No. Only anger, or a fault (broken, damaged, wrong item, missing, late), needs one. I recommend (a).
  - (b) Yes.

**Cost:** after these two edits, re-check Opus only on the 40 (about $1.70), then start the batch.
- The full Stage 3 plan comes to about **$29**, not $26. The re-check cost more than estimated: the clarifications made Carbon's calls about 25% longer, and this adds a second Opus re-check.
- Spent since your approval: **$3.06** (re-check $3.03, verbosity variants $0.03).
