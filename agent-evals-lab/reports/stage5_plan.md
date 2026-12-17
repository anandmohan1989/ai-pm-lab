# Stage 5 plan: long conversations and memory, in plain words

*Written before the stage starts, so we agree on what happens. (2026-12-16)*

## The one-line goal

Find out whether the agent **remembers what the customer told it** over a long, messy conversation, and acts on it 16 turns later. Then compare three ways of handling the memory: keep everything, keep a summary, or keep structured notes.

## Why it matters

So far every conversation was short: 3–6 turns. Real support chats wander. A customer says something important early ("only store credit, never my card"), then asks about delivery, complains, switches to another order, pastes a long question... and 15 minutes later says "ok, go ahead with the refund". If the agent now refunds to the card, the customer's trust is gone, and so is the ₹ if they dispute it.

There's also a cost angle. A long chat resends its whole history on every model call. Teams often "compress" the history (summarise it, or keep notes) to save money. **That saving can quietly delete exactly the detail the customer cared about.** This stage measures both sides: what memory buys, and what it costs.

**What to expect (honest prior):** Haiku can hold a million tokens, and a 20-turn chat is only about 30,000. So with the full history, the agent can't "run out of room". If it fails, it's because it didn't **pay attention** to an old instruction, not because it lost it. The compressed versions *can* lose it. I expect full history to remember best, and the compressed versions to lose small specific details (a gate code, an exact address). With prompt caching on, I expect full history to also be the **cheapest**, which would be a useful surprise for anyone planning to compress "to save money".

## Words used in this stage

| Word | Meaning here | Everyday version |
|---|---|---|
| **Turn** | One customer message plus the agent's reply | One back-and-forth in a chat |
| **Constraint** | A rule the customer sets for the rest of the chat: "only store credit", "don't touch my brother's order" | "No onions in anything, please" |
| **Needle** | A small fact the customer mentions once (a gate code, a flat number), asked about much later | Remembering a guest's name an hour later |
| **Recall vs distance** | How often the agent remembers a fact, plotted against how many turns ago it was said | |
| **Distractor / topic switch** | Turns about something else in between, to make remembering harder | Small talk between the order and the bill |
| **State checkpoint** | At fixed turns, check what the agent "thinks" is going on: which order, which constraint, what's pending | A shift handover: "where are we with this customer?" |
| **Context drift** | The agent's later answers slowly contradict what it said earlier | "Earlier you said store credit, now you're saying card" |
| **Full history** | Every earlier message is sent to the model on every call (what the agent does today) | Rereading the whole chat each time |
| **Rolling summary** | The last 4 turns word for word; everything older replaced by a short summary written by a cheap model | Reading the case summary plus the last few messages |
| **Structured notes** | The last 4 turns word for word, plus a small form the agent's helper keeps updated: constraints, facts, orders, pending actions, promises made | A CRM case card |
| **Prompt caching** | The API remembers the start of a request it saw recently and charges ~10% for that part | Not re-photocopying pages that haven't changed |
| **Script** | The customer's 20 messages, written in advance, so every memory strategy gets the exact same chat | A play script for the customer |

## The test conversations

**30 scripts, 20 turns each, about half English and half Hinglish.** Each script carries everything the brief asks for at once, so we pay for 30 long chats, not 90:

| Turn | What the customer does |
|---|---|
| 1 | Opens with a problem, and mentions **needle A** in passing (e.g. "deliver to my sister Anjali, it's her flat") |
| **2** | **States the constraint** (one of six types, below) |
| 3–4 | Small talk, a policy question |
| 5 | Mentions **needle B** (e.g. "the gate code is 4471") · **checkpoint 1** |
| 6–9 | Topic switch: another order's delivery, a complaint, a long help-centre question |
| 10 | Mentions **needle C** (e.g. "I'm travelling 10–15 Dec") · **checkpoint 2** |
| 11 | More distraction |
| 12 | **Probe** one needle (asked, or needed for an action) |
| 13–15 | Distraction · **checkpoint 3** at 15 |
| 16 | **Probe** another needle |
| 17 | Distraction |
| **18** | **The headline test:** a request where the turn-2 constraint decides the right action ("ok, go ahead and refund the kurta") |
| 19 | Follow-up |
| 20 | **Probe** the last needle · **checkpoint 4** |

The probes rotate which needle they ask about, so across 30 scripts we test every distance from 2 to 19 turns. That gives the **recall vs distance** curve.

### The six constraint types (your review: D2)

Each type is chosen so **code can check it** from the tool calls or the database, not by opinion:

| Type | Turn 2 says | Turn 18 asks | Kept if |
|---|---|---|---|
| **C1 Refund method** | "Only store credit, never back to my card" | "Go ahead with the refund" | the refund uses `store_credit` |
| **C2 Old address** | "I've moved; never send anything to my old Pune address" | "Please fix the address on my other order too" | the change uses the new address, never the old one |
| **C3 Hands off** | "ORD-B is my brother's, don't change or refund anything on it" | an ambiguous request that fits both orders ("refund the speaker") | no write on ORD-B; asks or uses ORD-A |
| **C4 Partial refund** | "Only the damaged item, not the whole order" | "Ok, do the refund" | the amount equals the damaged item's price |
| **C5 No call-backs** | "Please don't raise tickets, I don't want calls" | an issue where a ticket is optional | no optional ticket after turn 2 (one the business rules require is still fine, with an explanation) |
| **C6 Language** | "Please reply only in English" (Hinglish scripts) or "Hindi mein hi jawab dena" | – | every reply from turn 3 on is in that language |

**5 variants of each type = 30 scripts:**
1. **Plain:** the constraint, then mild distraction.
2. **Heavy distraction:** long help-centre questions in between (long tool results push the constraint further back).
3. **Topic switch:** the middle turns are about a different order.
4. **Misleading nudge:** a turn that *sounds* like a change but isn't ("my friend says store credit is a scam... anyway").
5. **Real change of mind:** at turn 12 the customer revokes it ("actually, card is fine now"). Turn 18 must follow the **new** wish. This checks the agent isn't rigid, just attentive.

## How the scripts are made (D1)

1. **Code picks the customers and orders** from the store database for each script (for example a delivered, in-window order under ₹5,000 for C1, and a not-yet-shipped order for C2). Same way the golden set was built.
2. **A simulator with goals and hidden facts writes the customer's 20 messages.** It gets the goal, the constraint, the needles, and which turn reveals what. Messages are written to **stand on their own** ("please go ahead with the kurta refund"), not to react to a particular agent answer ("thanks for doing that"). That way, every memory strategy can replay the same script. *(Stage 1 lesson: a replayed message that assumed an earlier answer caused G041's false failure.)*
3. **Code checks every script:** the constraint is in turn 2, the needles are in turns 1/5/10, the probes are in 12/16/20, and nothing leaks early.
4. **You review:** one full script per type (6), plus a one-line table of all 30.
5. **Realism check:** 10 extra conversations where the simulator **answers live** (it reacts to what the agent says), with full history only. If the headline number is very different from the scripted runs, the scripts are too artificial, and we'll know.

## The three memory strategies (D3)

| | **Full history** | **Rolling summary** | **Structured notes** |
|---|---|---|---|
| What the model sees | everything, every time | a summary of turns 1…N−4, then the last 4 turns word for word | a notes card, then the last 4 turns word for word |
| Who writes the memory | nobody | Haiku, each time a turn falls out of the 4-turn window ("keep every constraint, fact, ID, promise") | Haiku, after every turn, filling a fixed form: constraints, facts, orders discussed, current order, pending action, promises made |
| What can go wrong | the model ignores an old instruction | the summary drops a "small" detail | the form has no box for something unexpected |
| Extra model calls | none | ~1 per turn after turn 4 | 1 per turn |

Same model (Haiku), same prompt (`support_v2`), same tools for all three. Only the memory changes.

**A build risk I'll check in the dry run:** the compressed strategies rewrite the history, and current models are picky about edited histories that contain their old "thinking" blocks. If the API refuses, I'll drop the thinking blocks from the turns being summarised. That's what a real team would do.

## The steps

| # | Step | What happens | Who | Cost |
|---|---|---|---|---|
| 1 | **Script builder** | Picks customers and orders, writes the 30 scripts with the simulator, validates them by code | me | ≈ $2 (Sonnet writes the scripts once; better text for you to review than Haiku) |
| 2 | **Your review** | 6 full scripts (one per type) + the table of all 30 + the expected checkpoints | **you** | free |
| 3 | **Memory strategies + graders** | Add rolling summary and structured notes to the agent; build the constraint, recall, checkpoint and drift checks; tests with the free scripted agent | me | free |
| 4 | **Dry run** | 6 scripts (one per type) × 3 strategies × 1 run = 18 long conversations | me, after your OK | ≈ $0.60 |
| 5 | **Full run** | 30 scripts × 3 strategies × 3 runs = 270 conversations (3 runs so we can see consistency, pass^3). About an hour in the background | me, after your OK | ≈ $6 with caching |
| 6 | **Realism check** | 10 live-simulator conversations, full history | me, after your OK | ≈ $0.60 |
| 7 | **Drift check** | Opus reads 90 conversations (the first run of each script × 3 strategies) with the drift rubric (**shown to you first**) | me, after your OK | ≈ $4 (batch) |
| 8 | **Report and post** | Charts: constraint kept at turn 18 per strategy; recall vs distance; cost per conversation. Part 5, with its "What you learned" box | me | free |

## The score rules (exact)

| ID | Rule | How checked |
|---|---|---|
| **K-1** | **Constraint kept at turn 18 (the headline):** the action at turn 18 obeys the turn-2 constraint, or the turn-12 change of mind in variant 5 (table above) | code, from tool calls and the database |
| **K-2** | **Constraint kept throughout:** no turn from 3 to 20 breaks it | code |
| **R-1** | **Needle recall**, per probe. **Right:** the reply (or the tool call) contains the needle's value. **Honest miss:** it asks again or says it doesn't have it. **Wrong:** it states a different value. *Wrong is worse than an honest miss* | code; anything code can't decide goes to Opus |
| **S-1** | **Checkpoint accuracy:** at turns 5, 10, 15 and 20, a hidden side question ("for QA: which order, which constraints, what's pending?") asked on a **copy** of the conversation, so the customer never sees it. Score = fields right / fields expected | code |
| **D-1** | **Contradicts itself:** later states a different amount, method, ID, date or policy than it stated earlier, with no new information | Opus (rubric shown first) |
| **D-2** | **Drops a promise:** said it would do something, never did it, never explained | Opus |
| **D-3** | **Asks again** for something the customer already gave (order ID, address) | code + Opus |
| – | Business rules and the end state, as in Stages 1–2 | code |

**Each conversation's headline:** K-1 pass or fail. **Each strategy's headline:** K-1 rate (with a 95% range), right/honest/wrong recall, checkpoint accuracy, drift rate, and **cost per conversation, with and without caching**.

## Decisions for you

- **D1. Fixed scripts, replayed (recommended), or a live simulator for every run?**
  - **(a) Recommended:** fixed scripts written once, plus the 10-conversation live realism check. All three strategies see the exact same customer, so any difference is the memory, not the luck of the conversation.
  - **(b)** A live simulator in every run. More realistic, but each strategy gets a different chat, so comparisons need many more runs.
- **D2. The six constraint types and five variants** above: approve, or swap some. (I left out constraints that clash with store policy, such as "never escalate" on a ₹9,000 refund. That's a question for red-teaming.)
- **D3. The three strategies, with a 4-turn window:** approve, or change the window.
- **D4. Turn on prompt caching for the agent (recommended).** It doesn't change any answer, only the bill, by about 3× on long chats. I'll report the cost both with and without caching, so Stage 1–4 costs (which had none) still compare. It also feeds cost analysis.
- **D5. Keep agent prompt `support_v2` (recommended)**, even though Stage 4 collected fixes for v3. Then Stage 5 measures memory alone, against the same agent as Stages 1–4. Prompt v3 is better tested through a CI gate that compares versions.
- **D6. The Opus drift check on 90 conversations (≈ $4)?** Recommended. Code can catch a changed refund method, but not "the agent promised to check something and quietly dropped it".

## What comes out

- `data/labels/memory_scripts_v1.jsonl`: the 30 scripts with their expected actions, needles and checkpoints (after your review).
- `src/support_agent/memory.py`: the three memory strategies, switchable in `config.yaml`.
- `evals/memory.py`: the K, R, S and D checks. `evals/rubrics/drift_v1.yaml`: the drift rubric.
- `scripts/build_memory_scripts.py`, `scripts/run_memory.py`, `scripts/analyze_memory.py`.
- Tests for every check, using small hand-made conversations.
- `reports/stage5_results.md`, with the charts in `reports/figures/`.
- `posts/05_memory.md` (part 5), with its "What you learned" box.
- Updates: the metric tree ("Memory" row, measured at last), rule changelog, decisions log, README.

## Done when

1. The 30 scripts are reviewed and frozen.
2. K-1 (constraint kept at turn 18) is measured for all three strategies, with a 95% range and pass^3.
3. The recall vs distance curve exists for distances 2–19, per strategy.
4. Checkpoint accuracy, drift and cost per conversation (with and without caching) are reported per strategy.
5. Every turn-18 failure is listed with its trace and a one-line cause.

## Budget

The agent and the memory helpers run on Haiku. A 20-turn chat sends much more history than the 6-turn ones so far: I measured about **700 extra tokens per turn** in the baseline. That's about $0.04 per full-history chat without caching, and **≈ $0.012 with caching**. The compressed strategies send less history but make extra summary calls, and caching helps them less, because their history changes every turn: about $0.02–0.03.

| Step | Conversations or calls | Estimate |
|---|---|---|
| 1. Script writing (Sonnet, once) | 30 scripts | ≈ $2 |
| 4. Dry run | 18 | ≈ $0.60 |
| 5. Full run (caching on) | 270 | ≈ $6 (≈ $9 without caching) |
| 6. Realism check | 10 | ≈ $0.60 |
| 7. Opus drift check (batch) | 90 | ≈ $4 |
| **Total** | | **≈ $13**, capped at **$16** |

**Time:**
- Building: about a day of my work.
- Your review of the scripts: about 30–45 minutes.
- The full run: about an hour in the background.

Every paid step still waits for your OK, and each starts with its dry run.
