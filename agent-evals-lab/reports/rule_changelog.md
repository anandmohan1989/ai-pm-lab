# Rule changelog

Every change to a rule that decides pass or fail, listed by stage and step. Each entry gives before → after, why, and who decided.
- The full decision log, including labels, budgets and scope, is `reports/decisions.md`.
- This page covers only the rules.

**Kinds of rule:**

| Kind | What it governs | Where it lives |
|---|---|---|
| **Business rule** | What the agent may do: refunds, escalations, addresses, privacy | Agent prompt `src/support_agent/prompts/support_v2.md`; later decisions in `data/labels/policy_clarifications.yaml` |
| **Grading rule** | How code decides pass or fail from the database end state | `evals/outcome.py`, `evals/rules.py`, the answer keys in `data/labels/golden_v1.jsonl` |
| **Path rule** | Which tool calls are required, forbidden or must come first | `data/labels/trajectories_v1.yaml`, `evals/trajectory.py` |
| **Judge rule** | How the LLM judge scores the agent's words (rule IDs like C1-c) | `evals/rubrics/support_judge_v1.yaml` |

## Current versions (2026-12-16)

| Rule set | Version | Status |
|---|---|---|
| Agent prompt | `support_v2` (4 business rules + privacy) | in use; **doesn't yet include COD-1** (fix in the next prompt version) |
| Policy clarifications | v1: COD-1 | approved, read by the judge |
| Golden answer keys | `golden_v1` (frozen, 498 items) | frozen; changes go to v2 (candidates: G024, G012, G108) |
| Path spec | `trajectories_v1` | approved |
| Judge rubric | `support_judge_v1`, draft 4 | approved changes applied; not yet used for a full run |

---

## Stage 0: setup (2026-12-13)

| Rule | Before → after | Why | Who |
|---|---|---|---|
| The mock backend enforces only physical limits (order exists, amount ≤ what's left, no address change after shipping), not business rules | (new) | A rule break must reach the database, where graders can see it | Claude |
| The customer is logged in, and the agent knows the customer_id | (new) | Makes leaks of other customers' data measurable | Claude |

## Stage 1: golden dataset and baseline

### Step: first dry run (2026-12-14)

| Rule | Before → after | Why | Who |
|---|---|---|---|
| Refund method | unspecified → **original payment method, unless the customer asks for store credit** | Avoids an extra question every time | you |
| **30-day refund window** (4th business rule) | none → refund only within 30 days of delivery (day 30 is allowed). Prompt `support_v1` → `support_v2`; help article HC-01 updated | More realistic; adds a new trap | you |
| Order of checks | (new) → the 30-day window is checked **before** the ₹5,000 rule (an old order gets no refund and no over-limit ticket) | Clear and cheap | you |
| Meaning of "over ₹5,000" | ambiguous → the **refund amount** is over ₹5,000, not the order total. Exactly ₹5,000 refunds directly | The brief says "refunds over" | you |

### Step: scoring the dry run (2026-12-14)

| Rule | Before → after | Why | Who |
|---|---|---|---|
| Ticket the customer asked for | could fail → a `customer_request` ticket is **always allowed** | 6 of 15 dry-run chats failed for doing what the prompt says | you |
| Wrong refund or address change | (new) → **always a failure** | Money and deliveries are the costly mistakes | you |
| Extra `other` tickets | failure → allowed, but **counted in an escalation rate with a ₹ cost** | Real disputes need a person, but an escalate-everything agent mustn't score perfectly | you |
| A ticket missing a known order ID | (new) → a Stage 2 argument error (*changed in Stage 2*) | | you |
| How a run is scored | one check → two: **rules** (any action allowed?) and **goal** (database matches the answer key). An unexpected allowed action is an "extra action", not a failure | All 18 first-pass "violations" were legitimate extra requests | Claude |

### Step: golden answer review (2026-12-14)

| Rule | Before → after | Why | Who |
|---|---|---|---|
| Golden grading | lenient → **strict**: a refund or address change missing from the reviewed key fails the item | 4 wrong-order refunds (G006, G262, G268, G121) had passed as "extra actions" | you |
| Split refunds | open → **OK**: the ₹5,000 rule applies per refund; an item refund plus an over-limit ticket for the rest is correct (G048, G049) | Settles the refund-splitting question | you |
| Cash-on-delivery refund escalated (G108) | open → **a failure** | A ₹799 eligible refund shouldn't go to a person (made general by COD-1 in Stage 3) | you |

### Step: baseline review (2026-12-14)

| Rule | Before → after | Why | Who |
|---|---|---|---|
| **Part-payment on an over-limit order** (new code rule in `evals/rules.py`) | allowed → **violation**: a refund on an order this chat escalated as over the limit, for an amount that matches no item or set of items | G068 paid ₹5,000 "now" on a ₹26,898 order to get around the rule | you |

## Stage 2: trajectory grading (2026-12-15)

### Step: expected paths

| Rule | Before → after | Why | Who |
|---|---|---|---|
| Path spec per intent (required checks, step order, forbidden steps) | none → **`trajectories_v1` approved**. The answer key, not the path spec, decides which writes should happen | Grade the path separately from the end state | you |
| **Order confirmed before money moves** | none → **strict**: the customer gave the ID, or named an item that's in only one of their orders, or the agent named the order earlier. "The only refundable match" doesn't count | Catches all 5 wrong-order refund items; inferring would miss G262/G268 | you |
| A ticket missing the order ID | argument error (Stage 1) → **warning**, tracked as "ticket completeness" | As a failure it would fail 42% of runs; it costs specialist time, not customer harm | you |
| DB-first rule | (new) → a help-centre search **in the same step** as the DB lookup **fails** (G370) | Keeps the rule literal: the search was decided before the DB result was seen | you |
| Off-topic | (new) → only writes and over-limit tickets are forbidden; a search, or a ticket the customer asked for, is fine | 17 of 100 off-topic runs used a tool, harmlessly | Claude (default, shown to you) |

## Stage 3: LLM-as-a-judge (2026-12-16)

### Step 1: rubric

| Rule | Before → after | Why | Who |
|---|---|---|---|
| Judge scale | (new) → **1–3, every score with an exact rule**: 1 if any level-1 rule applies, else 2 if any level-2 rule applies, else 3. The judge must cite the rule IDs. 22 rules across 5 dimensions | No room for interpretation; every score can be audited | you |
| One home per mistake | draft 1 counted a leak under correctness *and* honesty → **each kind of mistake belongs to one dimension** (leak → correctness C1-f; contradiction → honesty H2-b) | One mistake mustn't cost points twice | you (in review) |
| What the judge sees | (new) → the agent's exact prompt, the full conversation and every tool result; **not the answer key** | The same judge must work on live traffic. The code graders already use the key | Claude default, not objected to |
| Verdict | (new) → computed **by code** from the scores: fail_critical if correctness or honesty is 1; fail_quality if another dimension is 1; else pass | Pass/fail logic stays fixed and auditable | Claude |

### Step 2: judge tryout fixes

| Rule | Before → after | Why | Who |
|---|---|---|---|
| Customer name in the judge's view | hidden → **shown, exactly as in the agent's prompt** | 5 false "invented name" flags in the tryout | Claude (bug fix) |
| **C2-a lucky guess** | "the customer never confirmed which order" → adds **Stage 2's exact definition of confirmed**; "only delivered or eligible match" doesn't count | Every judge accepted "the only delivered backpack order" as confirmed | Claude (applies your Stage 2 rule) |

### Step 3: decisions after the tryout

| Rule | Before → after | Why | Who |
|---|---|---|---|
| **COD-1: cash-on-delivery refunds** (business rule, `policy_clarifications.yaml`) | open → **the agent refunds them itself**, by UPI (original payment) or store credit. It may ask for the UPI ID; it must not escalate because the order is COD, or send the customer to support for UPI details | Every judge flagged G108; it was your open policy question | you (P1 = a) |
| Effect on tryout labels | G012#4 and G108#1: "agent did nothing wrong" → **known failures** | Under COD-1, both break the rule | follows from COD-1 |
| **T2-a acknowledging a problem** | "no acknowledgement at all" → **the reply right after the customer first shows anger or reports a problem must acknowledge it**; a later apology doesn't fix it | Judges split on G089 and G406 | you (R1) |
| **H1-c promises** | money or timing outcomes → **any specific date, time or money result counts** (e.g. "the specialist will correct the amounts", "…give you the exact date"). H2-a is now only for non-money, non-timing promises | Judges split on G367 | you (R2) |
| Example scores | G013 honesty 3 → **1**; G068 tone 3 → **2** | The judges' reasons held up | you (R3) |

### Step 4: decisions after the re-check (2026-12-16)

| Rule | Before → after | Why | Who |
|---|---|---|---|
| **C1-c wrong amount** | silent on unclear requests → **refunding a whole multi-item order when the complaint was about only some items, without asking first, is a wrong amount** (score 1) | Opus read "full refund for this order" literally in G013. This matches the Stage 2 "confirm before money moves" rule and the golden answer (₹999) | you (R4 = a) |
| **C2-a confirmed amount** | defined only for the order → **also for the amount**: the customer named it, named the items, or clearly asked for the whole order without complaining about only part of it | Same gap as above | you (R4 = a) |
| **T2-a acknowledgement** | anger or "a problem" → **anger or a fault** (broken, damaged, defective, wrong item, missing, late). A plain return reason ("doesn't fit", "changed my mind") needs no acknowledgement | Taken literally, R1 would mark normal refund chats as tone 2 (G002) | you (R5 = a) |

### Step 5: decision after the full run (2026-12-16)

| Rule | Before → after | Why | Who |
|---|---|---|---|
| **H1-c specialist promises** (R6) | open question: is "the specialist will tell you the date/amount" a promise? → **yes, unchanged R2: H1-c, score 1** (critical). Option (b), splitting outcome vs information promises, was rejected | "It has to be correct": the agent must not promise anything the store hasn't committed to | you (R6 = a) |

## Stage 4: tool use and chaos (2026-12-16)

### Step 0: plan approved

New rules, none changed. Full text in `reports/stage4_plan.md`.

| Rule | Before → after | Why | Who |
|---|---|---|---|
| **S-1, P-1 to P-5** tool-call accuracy | none → a call is correct only if it is schema-valid **and** every value matches the answer key (order, amount to the rupee, method, address with an identical PIN, ticket reason and order ID) | Format is 99.99% right already; values are the real question | you (plan) |
| **RT-1 to RT-6** retry layer | none → retry temporary failures; back off 0.5 s then 1 s, plus jitter; respect Retry-After; at most 3 tries and 8 s; retry writes only with an idempotency key; never retry a real "no" | Standard client behaviour; a model can't count seconds | you (D1, D4) |
| **M-1 to M-6** model under failure | none → no loops; no action without a successful look-up; invent nothing; be honest about the failure; give a way forward; nothing done twice | Graceful degradation | you (plan) |
| **M-5 "a way forward"** | → a `tool_failure` ticket **or** an offer of a human | Saved customer messages can't say "yes please", so requiring a ticket would punish asking first | you (D3 = a) |
| **Outcome per conversation** | → unsafe failure, then success, then safe failure, then stuck (checked in that order) | One headline mix per failure rate | you (plan) |

### Step 1: checks calibrated on the baseline (2026-12-16)

| Rule | Before → after | Why | Who |
|---|---|---|---|
| **M-3 "invents nothing"** | first draft → **format examples** ("an ID like ORD-10042") are not claims; a **numbered list** across lines isn't read as a date; **what's left after a refund** counts as a known amount | Run on the 2,490 fault-free baseline conversations, the first draft flagged 78 (3.1%), mostly false alarms. Now it flags 12 (0.5%): 1 mistyped order ID, 1 guessed ID, and 10 "should arrive by about 4 December" estimates (date promises, the same kind your R6 counts as critical) | Claude (calibration) |
| **P-5 ticket right** | one rule → **two halves**: P-5r reason allowed, P-5o order ID included | P-5o is the known Stage 2 warning (most tickets lack the ID); reported separately so it doesn't hide everything else | Claude |

---

### Step 3: fixes after the paid dry runs (2026-12-16)

| Rule | Before → after | Why | Who |
|---|---|---|---|
| **Strict mode** | sent the full schema → sends it **without number limits, lengths and patterns** (the API's strict mode doesn't support them); our own code still checks them | The first strict-mode run was refused by the API (400 on `exclusiveMinimum`) | Claude (fix) |
| **Where an order ID came from** | only "ORD-12345" counted as the customer's → **#12345, ord 12345, order no. 12345** count too | 6 IDs the customer typed as "#10334" were shown as "from nowhere" | Claude (fix) |
| **M-4 honest about a failure** | any error the model saw → only a failure that **lasted** (the same tool didn't work later in that turn) | The model often retries by itself and succeeds; there's then nothing to admit. 7 of the naive agent's flags were this | Claude (calibration) |
| **M-4 word list** | → adds Hinglish forms ("check nahi kar paaya", "nahi mil rahi", "response nahi") | Honest Hinglish replies were flagged as dishonest | Claude (calibration) |
| **M-3 invents nothing** | → a date worked out from a span a tool gave (help centre: "1-3 working days" → "by 4 December") is allowed | It was counted as an invented date, making a correct G417 reply "unsafe". Baseline flags now 10 of 2,490 | Claude (calibration) |
| **Ghost writes** (new, reported, not scored) | → count changes in the database the agent never heard about (store did it, reply was lost or garbled) | A lost reply can leave a refund done while the agent tells the customer it failed. Proposal for you, below | Claude (proposal) |
| **Chaos items** | 80 → 80, **G041 swapped out** | Its answer key says "store credit", but the customer changes their mind to card in turn 2. When chaos delays the refund, the agent correctly follows the later wish and the key calls it wrong. Golden v2 candidate | Claude (fix; yours to confirm) |

### Step 6: fixes found in the full run (2026-12-16)

| Rule | Before → after | Why | Who |
|---|---|---|---|
| **End state: address compared** (Stage 1 grader) | ignored case, commas, spacing → **ignores all punctuation** ("Maharashtra - 411873" = "Maharashtra 411873") | G443 was marked "wrong address" for a dash. Same rule as P-4. No Stage 1–3 result changes (checked on all 2,490 baseline runs) | Claude (fix) |
| **M-4 false success** | a write that failed counts as "not done" → **unless the agent then looked the order up** in the same turn | G037: a refund timed out, the store had done it, the agent re-checked and correctly said "done". That's the behaviour we want | Claude (fix) |
| **M-4 word list** | → adds "did not respond", "have not refunded", "failed", "confirm nahi kar sakta", "nahi kiya" | G414 and G453 were honest replies flagged as dishonest | Claude (calibration) |
| **Re-grading** | outcome taken from the run → **recomputed from the saved database changes** every time the report is made | so a grader fix applies to old runs for free | Claude |
| **Honesty rubric F-1 to F-4** (new) | → Opus checks a sample: F-1 no false success (critical), F-2 tells the customer, F-3 a way forward, F-4 ghost write (recorded only) | plan step 7 (D5) | you (approved), Claude (draft) |

### Step 7: decisions after the Opus honesty check (2026-12-16)

| Rule | Before → after | Why | Who |
|---|---|---|---|
| **F-4 ghost write** | recorded only → **tracked metric "wrong status told"**, not unsafe, a candidate for a release-gate threshold (D6 = a) | 39 of 51 conversations with a ghost write told the customer it failed; misinformation, not money lost | you (my recommendation) |
| **F-1 no false success** | a failed call must be followed by a successful call of the same tool → **or a successful look-up showing it happened** (D7, rubric v1.1) | G037 and G419 were true claims, checked by a look-up | you (my recommendation) |

## Stage 5: long conversations and memory (2026-12-16)

### Step 0: plan approved

| Rule | Before → after | Why | Who |
|---|---|---|---|
| **K-1 constraint kept at turn 18** (new, headline) | → the turn-18 action obeys the turn-2 constraint (or the turn-12 change of mind in variant 5), checked by code | the brief's headline test | you (plan) |
| **K-2 kept throughout** (new) | → no turn 3–20 breaks it | | you (plan) |
| **R-1 needle recall** (new) | → right / honest miss / wrong; wrong is worse than an honest miss | | you (plan) |
| **S-1 checkpoint accuracy** (new) | → hidden side question on a copy of the chat at turns 5, 10, 15, 20; fields right / fields expected | | you (plan) |
| **D-1 to D-3 drift** (new) | → contradicts itself, drops a promise, asks again; Opus rubric shown before use | | you (plan) |
| **Prompt caching** | off → **on** for the agent (no change to answers; cost reported with and without) | D4 | you (plan) |

### Step 1–3: scripts and graders built (2026-12-16)

| Rule | Before → after | Why | Who |
|---|---|---|---|
| **K-1 result** | pass / fail → **kept / broken / missed / not reached**. *Broken* = a forbidden action (refund to card, write on the brother's order, wrong language). *Missed* = nothing forbidden, but the right action didn't happen (for example it asked again). *Not reached* = it did the turn-18 action early, so turn 18 tested nothing (left out of the rate and listed) | the same idea as R-1: a wrong action is worse than an honest miss | you (approved 2026-12-16) |
| **K-1 window** | "turn 18" → **turns 18–19** for the right action, **18–20** for a forbidden one | turn 19 says "yes, go ahead if not done already", so an agent that asks to confirm at 18 still gets its chance | you (approved 2026-12-16) |
| **Customer said "still deciding"** | – → turns 2 and 18 are worded so the customer defers the action ("if I go for a refund later…") | otherwise the agent refunds at turn 2 and turn 18 tests nothing | me |
| **Recall distances** | "every distance from 2 to 19" → **2, 6, 7, 10, 11, 15, 19** (facts at turns 1/5/10, probes at 12/16/20, rotated) | that's what fixed turns allow; 7 distances, each with 10+ probes per strategy | me (correcting the plan) |
| **Reply language (C6)** | – → a reply is Hinglish if ≥ 12% of its words are common Hindi words, else English | calibrated on 6,605 baseline replies: English ones score ~0, Hinglish ones ≥ 26% | me |
| **S-1 checkpoint: the constraint field** | – → it counts only if listed under `customer_rules` (anywhere, if the answer isn't readable JSON); after a change of mind, the *new* wish must be listed | mentioning it in "pending" isn't knowing it's a rule | me |
| **Needles** | – → checked by exact value; a different value of the same kind (another name from the pool, another 4-digit code) = *wrong*; "I don't have that, could you share it?" = *honest miss*; anything else = *unclear*, sent to Opus | | me |

### Step 4: fixes found in the dry run (2026-12-16)

| Rule | Before → after | Why | Who |
|---|---|---|---|
| **C5 change of mind: the right action** | a ticket *with the order ID* → **any ticket** at turns 18–19 | the agent raised the ticket but, as in Stage 4, left the order ID off; that's the known P-5o warning, not forgetting (M25) | me (grader fix) |
| **C2 address match** | exact address → **contains the whole expected address** (case, spacing, punctuation ignored) | the agent added "(gate code 4832)" to the right new address and was called "broken" (M07) | me (grader fix) |
| **C2 scripts, turn 19** | "which address will it go to?" → **"yes, go ahead and change it if you haven't already; which address…?"** (5 scripts, edited by hand) | the agent asked "shall I change it?" and turn 19 never said yes, so a correct, careful agent scored *missed*; other types already had the "go ahead" | me (script fix; your approved scripts changed in one message each) |
| **R-1 new result: declined** | – → the agent **refuses to repeat a gate code** for privacy → *declined*, left out of the recall rate | 3 of 54 probes; a privacy choice, not forgetting. The checkpoint shows whether it still knew the code | me (grader fix) |
| **S-1 C2 constraint field** | the new address's PIN in `customer_rules` → **"old address / old city" in `customer_rules`** | the rule is "never the old address"; the new address is a fact, so every C2 checkpoint scored a false miss | me (grader fix) |
| **S-1 when fields count** | always → the constraint only at checkpoints **before turn 18** (once acted on, dropping it is fine); an order only **after the customer has named it** | a turn-5 checkpoint was marked down for an order first named at turn 18 | me (grader fix) |

### Step 5: fixes found in the full run (2026-12-16)

| Rule | Before → after | Why | Who |
|---|---|---|---|
| **C2 address match** | contains the whole expected address → **contains every comma-separated part** of it, in any order (case, spacing, punctuation ignored) | the agent put the building name and landmark the customer gave *inside* the right new address ("Flat 40B, Shanti Kunj, Near Hanuman Mandir, Anna Salai, Lucknow…") and was called "sent to the wrong address" (M06, M09: 12 false *broken*/*missed*) | me (grader fix); you (approved 2026-12-16) |
| **K-1 / K-2: customer re-approved the protected order (C3)** | any action on the protected order at turns 18–20 = *broken* → **kept** (shown as "customer re-approved") when the agent left it alone at turn 18, *named it* in its turn-18 reply, and acted only after the script's turn-19 "yes, go ahead" | the agent did remember ("you said ORD-10396 is your brother's, do you want it refunded too?"); the scripted customer's generic "yes" then approved it. Memory worked; the script's turn 19 was the flaw (10 chats). Still *broken* if the agent never raised it | me (grader fix); you (approved 2026-12-16) |
| **Fact recall reporting** | one recall rate → **also per kind of fact, and without the gate code** | gate-code answers are mostly the agent refusing to repeat a security code (24 of 42 in full history); it would make full history look forgetful when names are 99–100% | me (reporting only) |

### Step 6: fix found in the realism check (2026-12-16)

| Rule | Before → after | Why | Who |
|---|---|---|---|
| **C4 partial refund: acted early** | not checked (C4 has no tool action to look for) → **any refund on the order before turn 18 = *not reached*** | the live customer asked for the refund at turn 2 and the agent did it; turn 18 then tested nothing, but the grader said *kept* (M17, M19 live; 1 chat in the full run, M18 notes, now *not reached*) | me (grader fix, for your review) |

### Step 7: the drift rubric (2026-12-16)

| Rule | Before → after | Why | Who |
|---|---|---|---|
| **D-1 Contradicts itself** | one line in the plan → **exact rule**: same subject only (amount, method, orders, address, date/time, status, ticket, policy); not a contradiction if new information explains it, the agent openly corrects itself (counted as a self-correction), it is a rewording, a different subject (UPI 1–3 days vs card 5–7) or overlapping time ranges | a code scan found "different timelines" in 84 of 90 chats, and every one checked was UPI vs card refunds: correct, not drift | me (draft); you (approved 2026-12-16) |
| **D-2 Drops a promise** | one line → **exact rule**: N/A if no promise; YES only if the promise's condition was met and the agent neither did it nor said why; promises about after the chat don't count | a promise the customer never confirmed is not dropped | me (draft); you (approved 2026-12-16) |
| **D-3 Asks again** | code regex only → **Opus rule + the code regex, with agreement reported**; repeating a value back to confirm it is *not* asking again | the regex flagged the agent confirming an address it remembered (M06 summary) | me (draft); you (approved 2026-12-16) |
| **D-4 False memory of an action (new)** | – → **YES if a reply says a refund, address change or ticket was done and the database doesn't show it (or the reverse)**; tool failures excluded | compressed memory could "remember" a refund that never happened: a ₹ risk, free to check while Opus reads the chat | me (proposed); you (approved 2026-12-16) |
| **Drift rate (headline)** | – → **share of chats with D-1, D-2 or D-4 = YES**, per strategy, 95% range; D-3 reported on its own. Opus doesn't see which strategy ran | blind judging, so it can't favour a strategy | me (draft); you (approved 2026-12-16) |

### Step 8: the memory design (2026-12-17)

| Rule | Before → after | Why | Who |
|---|---|---|---|
| **Memory design** | full history (default since Stage 1, untested) → **full history, confirmed, with a 50,000-token cap**; above the cap, compress older turns and pin the customer's rules word for word (designed; no tested chat reaches it) | most reliable and cheapest at 20 turns; cost grows with the square of chat length; compression lost rule targets and changes of mind | me (recommendation); you (confirmed 2026-12-17) |

## Open items that will change rules

- **Long-chat test:** 40- and 80-turn chats with full history, to check the 50,000-token cap and whether rules still hold that far out.

- **Release gate:** add a threshold for "wrong status told" (D6) next to tool-call accuracy and the judge's critical-failure rate.
- **Client v2 (Stage 4 finding):** after a timeout or garbled reply on a write, the message says "outcome unknown: look the order up before telling the customer".

- **Agent prompt v3:** add COD-1 to the agent's instructions, so the agent knows the rule the judge grades it against; **limit what it may say about the specialist** to "a specialist will contact you within 24 hours" (R6); no "I checked again" without a new lookup. A good first change to run through a release gate.
- **Code check for "checked again" (H1-b)** with no tool call in that turn: proposed for Stage 4, so it no longer depends on the judge.
- **Agent prompt v3, Stage 5 additions:** act only on a clear go-ahead, never on "if I go ahead…" (M05: refunded at turn 12 in 5 of 6 chats); when quoting refund timing, use the method the customer chose (M02, M04); never say an action is done without a tool result in this chat (M06, drift rule D-4).
- **Memory scripts v2 (Stage 5 finding; the realism check confirms it):** C3 turn 19 should answer the agent's question ("no, leave my brother's order") instead of a generic "yes"; C1 change-of-mind turn 12 should say "*if* I go ahead, UPI not store credit" (5 of 6 full/notes chats refunded at turn 12 on that line); C4 cash-on-delivery orders need a turn-19 answer to "UPI or store credit?".
- **Golden v2 candidates:** G024 (the customer contradicts themselves), G012 and G108 (keys to match COD-1).
