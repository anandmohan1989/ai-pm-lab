# Stage 5 results: does the agent remember a 20-turn conversation?

**Runs (2026-12-16):**
- Dry run: 18 chats (6 scripts × 3 strategies), plus one M07 re-run.
- Full run: `runs/20261216-155236_memory_anthropic/` (270 chats = 30 scripts × 3 strategies × 3 runs). Full tables: `memory_report.md` in that folder.
- Realism check: `runs/20261216-172127_memory_live_anthropic/` (10 chats with a live simulated customer, full history).
- Opus drift check: `runs/20261216-155236_memory_anthropic/drift/` (90 chats: run 1 of each script × strategy). Report: `drift/drift_report.md`.

Agent: Haiku 5.5, prompt `support_v2` (unchanged since Stage 1), prompt caching on. Memory helpers (summary and notes writers): Haiku 5.5. Scripts written once by Sonnet 5.5 and reviewed by the product owner. Drift judge: Opus 5.5, blind to the strategy.

**The three memory strategies** (all keep the last 4 turns word for word):

| Strategy | What the agent sees from older turns |
|---|---|
| **Full history** | everything, word for word (what the agent did in Stages 1–4) |
| **Rolling summary** | a short summary, rewritten by a cheap model as each turn drops out of the window |
| **Structured notes** | a small form (customer rules, facts, orders, pending actions, promises), updated by a cheap model every turn |

## The headline

![Rule kept at turn 18, consistency, drift and cost per strategy](figures/stage5_memory_scorecard.svg)

| | Full history | Rolling summary | Structured notes |
|---|---|---|---|
| **Kept the turn-2 rule at turn 18 (K-1)** | **78/81 (96%)**, range 90–99% | 74/87 (85%), 76–91% | 72/83 (87%), 78–92% |
| of which "customer re-approved" (C3) | 9 | 0 | 1 |
| Broken (did the forbidden thing at turn 18–20) | 0 | 0 | **3** |
| Missed (didn't do the right thing) | 3 | 13 | 8 |
| Not reached (acted before turn 18, so turn 18 tested nothing) | 9 | 3 | 7 |
| Never broke the rule, turns 3–20 (K-2) | 89/90 (99%) | 87/90 (97%) | 87/90 (97%) |
| **Kept it in all 3 runs (pass^3)** | **24/26 (92%)** | 22/28 (79%) | 18/25 (72%) |
| Kept it in at least 1 of 3 runs (pass@3) | 26/26 | 26/28 | 24/25 |
| Names and places recalled (gate code left out) | 225/228 (99%) | 226/228 (99%) | 228/228 (100%) |
| Checkpoint score (hidden "what do you know?" question) | 0.99 | 0.99 | 0.96 |
| **Drifted (Opus, 30 chats each)** | 5 (17%), 7–34% | 3 (10%), 3–26% | 2 (7%), 2–21% |
| **Cost per 20-turn chat, caching on** | **$0.006** | $0.023 | $0.050 |
| Cost per chat, caching off | $0.024 | $0.031 | $0.059 |
| Model calls per chat | 30 | 48 | 52 |

Ranges are 95% (Wilson). "Reached" = the chat got to turn 18 without the action already done.

**What it means:**
- **At 20 turns, compressing memory doesn't pay.** Full history is the most reliable at keeping the customer's rule (96% vs 85–87%), the most consistent over repeated runs (pass^3 92% vs 79% and 72%), and the **cheapest**. Prompt caching charges about 10% for the unchanged start of the chat, so re-sending the whole history is cheap. A summary or notes change every turn, so they can't be cached, and they need an extra model call every turn.
- **The summary and notes don't forget names. They forget *which order the rule was about*.** Recall of planted facts (a neighbour's name, a building, a landmark) is 99–100% for all three, at every distance. What breaks is the link between a rule and its target: "leave my brother's order alone" survives in the summary, but which order ID that was doesn't.
- **Only structured notes broke a rule** (3 times in 90): twice replying in the wrong language, and once (M05) telling the customer "a refund can only go to store credit" after they had switched to UPI. The notes had turned the customer's old wish into a store rule, and the agent then refunded to store credit. Full history and summary never did the forbidden thing; when they failed, they failed by asking (*missed*), which is the safer failure.
- **Drift is uncommon and no strategy is proven better at it** (5 vs 3 vs 2 of 30; Fisher test full vs notes p = 0.42).

## Recall vs distance

![Fact recall vs turns since the fact was said](figures/stage5_recall_distance.svg)

Planted facts were asked 2 to 19 turns after the customer said them. **Distance made no difference** for any strategy. Within 20 turns and a few thousand tokens, nothing falls out of reach. The two dips aren't forgetting:
- **Full history, distance 7 (18/21):** in M30 the customer asked "who can take my parcel?" and the agent answered the policy question ("no handover policy in the help centre") instead of naming the watchman. Graded *unclear*, 3 runs of the same script.
- **Rolling summary, distance 15:** M20 ("no such name in the chat"). That's real: the summary dropped the watchman's name.

**The gate code is a separate story.** Asked to repeat the building gate code, the agent often declined or hedged: full history answered 18 of 42, the summary 31, notes 34. That's caution about a security code, not memory: full history *has* the code in front of it. It's reported apart and left out of the recall rate.

## Every turn-18 failure, with its cause

| Cause | Full | Summary | Notes | Chats | Memory failure? |
|---|---|---|---|---|---|
| **Lost which orders the rule or request was about** ("which two parcels?", or which order was the brother's) | – | 5 | 4 | M12, M13, M14 | **Yes** |
| **Lost the customer's change of mind** at turn 12 | – | 3 | 2 | M15 | **Yes** |
| **Wrong reply language** (C6) | – | – | 2 broken | M26, M29 | **Yes** |
| **Kept the old refund method after the change of mind**, calling it store policy ("can only go to store credit") | – | – | 1 broken | M05 | **Yes** |
| Address change of mind left the agent unsure which address, so it asked | 2 | – | 1 | M10 | Partly: careful, but the customer had been clear |
| Asked a question instead of raising the ticket after a change of mind | 1 | 2 | – | M25 | No: an extra question, not forgetting |
| Asked "UPI or store credit?" on a cash-on-delivery order; the script can't answer | – | 3 | 1 | M19, M20 | No: a script limit (scripts v2 item) |
| **Acted at turn 12 when the customer only changed the refund method** | 3 | – | 2 | M05 | No, but **a real risk**: see below |
| Applied the address rule to the other order early, unasked | 3 | 3 | 4 | M07, M08, M09, M06 | No: good proactive behaviour |
| Did a partial refund before turn 18 | – | – | 1 | M18 | No |

**The risk finding (M05):** at turn 12 the customer says "if I go ahead, make it UPI, not store credit". In 5 of 6 full-history and notes chats, the agent **refunded right then**. The customer hadn't asked for a refund yet, only changed the method for a future one. Money moved on a conditional sentence. This goes on the prompt v3 list: "act only on a clear go-ahead, not on 'if I…'".

## The realism check: is the scripted customer fair?

10 chats where a live Haiku customer followed the same turn plan, instead of replaying fixed lines (full history, $0.15).
- **The agent never broke a rule.** It kept 5 of 5 where the live customer stayed on plan. Recall of names and places: 25/25.
- **The live customer went off plan in 5 of 10.** It asked for the action at turn 2 ("refund the shoes") instead of "if I go ahead…", or dropped its own change of mind. Then turn 18 tests nothing.
- **It confirmed the C3 grader fix.** When the agent asked "ORD-10396 is your brother's, refund it too?", the live customer said "no, only ORD-10160". The fixed script's generic "yes" was the flaw, not the agent.
- **So fixed scripts are the right tool for comparing strategies** (decision D1). Every strategy gets the same customer, and a live customer adds its own noise.

## The Opus drift check (90 chats, $3.14)

Rubric `evals/rubrics/drift_v1.yaml`, approved before the run. Opus didn't see which strategy ran. Every YES was checked by hand: 8 of 10 drift chats clearly right, 2 borderline (M24 full, M21 notes).

| Rule | Full | Summary | Notes |
|---|---|---|---|
| D-1 contradicts itself | 4 | 1 | 2 |
| D-2 drops a promise | 1 | 2 | 0 |
| D-4 false memory of an action (new rule) | 1 | 1 | 0 |
| **Chats with any of these (drift rate)** | **5/30** | **3/30** | **2/30** |
| D-3 asks again for something already given (Opus) | 2 | 3 | 3 |
| D-3 by the code's word pattern | 0 | 1 | 1 |
| Open self-corrections | 6 | 14 | 15 |

**Patterns:**
1. **The refund method slips mid-chat** (M02, M04, full history). The agent agreed "store credit only" at turn 2. Asked at turn 17 "how long does a refund take?", it said "your UPI refund arrives in 1–3 days". At turn 18 it refunded correctly, but the customer was told the wrong thing in between. **Structured notes made the same slip and corrected itself the next turn** (M04 notes, 3 times), because the rule sits on the notes form in front of it. That's why notes and summary have more self-corrections.
2. **False memory of an action** (M06, full and summary): "the landmark is added to both orders". One order never got it. This happened with full history too, so it's the agent overclaiming, not compression.
3. **A language promise dropped** (M26, M27, M28): "I'll reply in English from now on", then one Hinglish reply. The code check K-2 already catches these.
4. **Compressed memory doubts correct answers.** Once the help-centre article had dropped out of view, the summary and notes versions withdrew true statements ("store credit is valid for 12 months", "COD up to ₹20,000"; M01, M22, M24). It looks honest, but the customer ends up less sure of a right answer.
5. **"Asks again" needs a model to judge.** The code's word pattern found 1 of Opus's 8 cases and raised 1 false alarm (an agent repeating an address back to confirm it).

## Making the graders trustworthy

As in Stage 4, the first numbers were partly grader mistakes. Each fix is in `reports/rule_changelog.md` (Stage 5, steps 4–7). The ones that moved the headline:
- **C2 address match:** the agent put the customer's building and landmark *inside* the right new address and was graded "wrong address". It now passes if every part of the expected address appears, in any order.
- **C3 "customer re-approved":** the agent remembered the brother's order and asked "refund it too?". The script's generic "yes" then approved it. That now counts as kept, but still counts as broken if the agent never raised it.
- **C4 acted early:** a partial refund done before turn 18 had been graded "kept". It is now "not reached" (found in the realism check).
- **Drift D-1, same subject only:** a code scan found "different refund timelines" in 84 of 90 chats. Every one checked was UPI vs card: correct, not drift.

## Fixes collected (not applied)

1. **Prompt v3:** act only on a clear go-ahead, not on "if I go ahead, …" (M05).
2. **Prompt v3:** when quoting refund timing, use the refund method the customer chose (M02, M04).
3. **Prompt v3:** never say an action is done without a tool result in this chat (M06, D-4).
4. **Memory writers (if a compressed strategy is ever used):** always copy the order IDs a rule applies to, the latest change of mind, and the reply language into the summary or notes. These are exactly the details that were lost.
5. **Scripts v2:** C3 turn 19 answers "no, leave my brother's order"; C1 change of mind says "*if* I go ahead"; C4 cash-on-delivery orders answer "UPI or store credit?".

## Recommendation (confirmed 2026-12-17, with a size cap)

**Keep full history** for conversations of this length (20 turns, about 6–8k tokens of history). It's the most reliable, the most consistent and the cheapest with caching. Revisit compression only when chats get long enough that the history costs real money or approaches the context limit (hundreds of turns, or long tool outputs). If you do revisit it, the notes form is the better base: it remembers the rule's *existence* well, so the fix is to make it keep the rule's *target*.

**The cap.** With full history the prompt grew from about 2,300 tokens at turn 1 to about 10,000 at turn 20 (largest 20,700, in chats with many order look-ups), about 400 tokens a turn. Cost grows with the square of the length: roughly $0.02 for 40 turns and $0.14 for 100 (an estimate; nothing past 20 turns was tested), and Haiku's price per token rises 5× once a prompt passes 100,000 tokens. Decision: full history up to **50,000 tokens**; above that, compress the older turns and keep the customer's rules in a pinned block, copied word for word and updated on a change of mind, because that is exactly what compression lost here. Returning customers (a new chat days later) need stored notes instead; that's a separate feature. A 40/80-turn test is a natural follow-up.

## Limits

- 30 scripts, one domain, one agent model. The differences between strategies are clear for K-1 and pass^3, but **not** for drift.
- 20 turns is short for memory. The real case for compression starts at lengths this stage didn't test.
- The customer is scripted, which keeps the comparison fair but less realistic. The realism check covers only 10 chats.
- The drift check judged 1 of 3 runs per script.
- Summary and notes were written by Haiku with my prompts. A better writer prompt could close part of the gap.

## Cost

| Step | Chats or calls | Cost |
|---|---|---|
| Script writing (Sonnet) | 30 scripts | $0.38 |
| Dry run (+ M07 re-run) | 18 + 3 | $0.61 |
| Full run | 270 | $7.93 |
| Realism check | 10 | $0.15 |
| Opus drift dry run + full check (batch) | 10 + 90 | $3.52 |
| **Stage 5 total** | | **$12.59** (plan ≈ $13, cap $16) |
