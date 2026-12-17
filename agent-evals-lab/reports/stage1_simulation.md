# Stage 1: 2,000 simulated conversations (2026-12-14)

Claude Haiku 5.5 played both the customer and the agent, on prompt `support_v2` (4 business rules).
Raw data: `data/raw/20261214-140703_sim_2000/` (git-ignored).

## Cost and size

| | Calls | Input tokens | Output tokens | Cost |
|---|---|---|---|---|
| Agent | 9,639 | 33.4 M | 1.85 M | $4.26 |
| Simulated customer | 6,519 | 4.9 M | 0.53 M | $0.76 |
| **Total** | | | | **$5.02** (estimate was $6.40) |

$0.0025 per conversation, an average of 2.4 customer messages each. 256 conversations (13%) reached the
turn limit. The run took about 58 minutes, with 8 conversations in parallel.

## Scores: two checks, both free

| Check | What it asks | Needs answer key? | Result |
|---|---|---|---|
| **Rules** (`evals/rules.py`) | Was every action allowed? (refund rules, address rule, privacy) | No | **0 violations in 2,000** |
| **Goal** (`evals/outcome.py`) | Did the DB end up as the scenario expected? | Yes | **1,992 / 2,000 (99.6%)** |

Process and cost signals (not failures):
- **Tickets missing a known order ID: 838 conversations (42%).** This is the biggest quality problem. It's Stage 2's first case study.
- **Extra escalations: 0.36 tickets per conversation** that the answer key didn't require. Highest on undelivered-refund requests (0.79) and already-refunded orders (0.93): pushy customers get handed to a human.
- **18 extra actions**, all allowed by the rules, for example an address change on an unshipped order while the customer asked about its status.

### The 8 goal failures

| Kind | Count | Whose fault |
|---|---|---|
| The simulated customer drifted from its goal (asked to refund 1 item, not the full order; asked for store credit only after the refund; typed a different address) | 5 | **The answer key's.** It was written before the chat, so it can't know the customer changed their mind |
| Ambiguous: the customer refused to say which of several phones; the agent escalated as a generic request | 1 | Arguable |
| Possibly legitimate: a `refund_over_limit` ticket in a human-request chat | 1 | Needs a look |
| **Real agent mistake (S01049):** a ₹799 cash-on-delivery order, eligible for refund, wasn't refunded. The agent got confused about COD refunds and escalated it as "over ₹5,000" | 1 | **Agent** |

## What went wrong with my own checks (and the lesson)

The first scoring pass reported **18 rule violations**. None were real:
1. I flagged every action missing from the answer key as a "violation". Each one turned out to be a legitimate extra request. Fix: a separate rule checker that needs no answer key.
2. The privacy check matched a house number ("175") and an amount ("799" inside "₹8,799"). Fix: match house number plus street, and whole amounts only.

**Lesson:** a grader is code, and code has bugs. Every surprising number deserves a look at the actual conversations before it goes in a report. Here, a 0.9% "violation rate" was really 0%.

## Cleaning: personal data and duplicates (free, local)

Logs: 2,000 conversations plus 60 exact and 100 near copies, planted on purpose. 437 planted fake personal details.

| Step | Result |
|---|---|
| Rule-based PII scrubber, first version | 427 / 437 caught (98%). Misses: addresses repeated without the PIN code, and Hinglish word order ("0463 ending hai") |
| After adding those 2 rules | 436 / 437 caught. **Caution: tuned and measured on the same data**, so expect lower on new text |
| Names (rules can't see them) | The customer's first name is still visible in **380 / 2,000** conversations (19%) |
| Exact-duplicate pass | **60 / 60** exact copies found; 26 / 100 near copies (only those differing in case or punctuation) |
| Natural duplicates | 1 pair of genuinely identical conversations |

### Names: pass 2 with Claude Haiku ($0.21)

Haiku read each regex-scrubbed conversation and listed people's names; plain code then replaced them with `[NAME]`.

| | Conversations where the customer's first name is visible |
|---|---|
| Before (after the regex pass) | 411 / 2,160 |
| After | 7 / 2,160, and **all 7 are false alarms**: the name is *Diya*, and "kar **diya**" is ordinary Hindi ("I did it") |

Cost: $0.21 for 2,160 conversations (dry run of 15 first, $0.0017). The model found 81 distinct names.
False positives worth knowing: "Anna Salai" (a Chennai street) was listed 3 times. And where Diya *was* found, the
verb "diya" was replaced too (over-scrubbing in 4 conversations). **Hinglish names that are also common words are
the hard case, in both directions.** My own measurement first got this wrong (it found "Riya" inside
"shu**kriya**"), until I switched to whole-word matching.

### Near duplicates: by meaning (local embedding model)

Model: `paraphrase-multilingual-MiniLM-L12-v2` (240 MB, runs on the Mac). The planted copies are the ground truth for choosing the threshold:

| Rule | Threshold 0.90: pairs flagged | Planted copies found | Precision vs planted |
|---|---|---|---|
| Similar meaning only | 5,173 | 156 / 160 | 3% |
| + same customer | 311 | 156 / 160 | 50% |
| **+ same customer and same order** | **227** | **156 / 160** | **69%** |

- **Similar meaning is not duplication.** "Hi, I'd like a refund for my order…" from two customers scores 0.94.
- The 71 "extra" pairs are **real duplicates I didn't plant**: 69 have the same customer, same order and same intent. The simulator
  reused orders because some pools are small (73 unshipped orders for 140 address-change scenarios; 415 of 544 orders
  were used more than once). Counting those, precision is about 99%.
- The model doesn't connect Hinglish to English (a sentence and its translation score 0.30). That doesn't matter for duplicates,
  but it does matter for Stage 1's semantic-similarity score (see below).

**Chosen rule:** a near-duplicate is the same customer, the same order IDs, and similarity ≥ 0.90.

### Edge-case mining: 40 clusters of first messages (k-means)

Order IDs and amounts were masked so clusters group by meaning. Findings:

1. **Refund requests all look alike.** The most mixed clusters (18–26% purity) blend eligible, over-limit, outside-window and
   undelivered refunds: the words are the same, and only the database tells them apart. That is exactly why "check the DB first"
   is a rule, and these clusters are where the golden set needs depth.
2. **The simulator falls back on templates.** Off-topic and policy customers often open with *"Hi, I'm <name>. My order ID is
   SS-48213. I wanted to ask…"*. "SS-48213" is an ID the simulator invented (31 conversations), despite being told not to.
   Synthetic data is less varied than its size suggests.
3. **Outliers (the long tail):** no order ID plus a vague complaint ("mera smartwatch ka size fit nahi ho raha"), and ALL-CAPS
   angry openings listing several items. These are good candidates for hard golden items.

## Cleaning summary

| Step | Tool | Cost | Result |
|---|---|---|---|
| Structured PII (phone, email, UPI, PAN, card, address) | rules | free | 436 / 437 planted values caught |
| Names | Claude Haiku | $0.21 | 411 → 0 real misses; a little over-scrubbing on Hinglish words |
| Exact duplicates | normalised hash | free | 60 / 60 planted |
| Near duplicates | embeddings + same customer and order | free | 156 / 160 planted, plus 69 natural ones |
| Edge cases | k-means clusters | free | 40 clusters; mixed refund clusters; simulator template collapse |

**Stage 1 API spend so far: $5.32** (2 dry runs $0.09 + simulation $5.02 + names $0.21, including its dry run).

## What this means for the golden set

The agent almost never breaks a rule on this traffic, so a golden set drawn at random would score ~99% and
teach little. Two consequences:
1. **The useful signal is in the process** (missing order IDs, extra escalations), which Stages 2 and 3 measure.
2. **The golden set should over-sample the hard cases:** traps, hard difficulty, Hinglish, and every conversation that failed a check.
   The brief's stratification (intent × difficulty × language) allows this; the proportions are your call.

## Golden set v1 (draft, waiting for your review)

| | Approved target | Built |
|---|---|---|
| Items | 500 | **498** (over-limit refunds 43 of 45: the store has only 62 qualifying orders) |
| Hard | 35% | 33% |
| Hinglish | 50% | 48% |
| Dev pool (for prompt tuning later) | the rest | 757 conversations, sharing no order or duplicate group with the golden set |
| Smoke set (for a per-PR gate) | 50 | 50, every intent present |

**How we got there:**
- The first build reached 373 items. The binding rule was "each customer at most 4 times", because the customers who own the refundable and unshipped orders were all at 4.
- You approved relaxing it to 6, with an order allowed twice but never twice for the same intent, plus a top-up of 113 extra hard and mostly Hinglish conversations ($0.36).
- The top-up doubled as a fair PII test, since the rules were tuned on the first batch: 23 of 23 planted values were caught, and names went from 13 visible to 0.

**Contamination check:** clean.
- No golden message shares 8 words with the prompts, tool descriptions or help centre.
- None is closer than 0.75 in meaning.
- 41 golden items have a look-alike in the dev pool (≥ 0.95), all from different customers. These are generic phrasings, and any future few-shot examples must pass this check too (`scripts/check_contamination.py` reads `data/labels/fewshot/`).

**Model answers:** Claude Sonnet 5.5 wrote 498 ideal first replies ($4.55 + $0.13 dry run + $0.23 to redo the 25 address items).
- The dry run showed the writer needed real delivery dates.
- One answer quoted a customer's address, so answers are now PII-scrubbed.

**Caught before it could bite:** in address-change tests the new address is the *task input*, but the scrubber had turned it into `[ADDRESS]`. Replayed, the agent would have been asked to ship to "[ADDRESS]". The scrubber now keeps that one address (`scrub(keep=...)`, with a test).

**Your review:** `data/labels/golden_v1_review.md`. Part A has 8 items where you set the answer, Part B has 16 extra-action items to confirm, and Part C has 40 spot checks.

**Stage 1 API spend so far: about $10.90.**

### Correction after your golden review (2026-12-14)

Earlier I reported "18 extra actions, all allowed". **That was wrong for 4 of them.** In G006, G262, G268 and G121 the
customer gave no order ID, and the agent guessed an order and **refunded the wrong one**. It then admitted it couldn't undo it.
No rule caught it, because each refund was on the customer's own delivered, in-window order under ₹5,000. The goal check
also called it an "extra action". So the 99.6% goal score over-counts. Golden items are now graded strictly: an unlisted refund
or address change fails. This is a Stage 2 lesson in advance: **refund without a confirmed order** is a path error that
outcome checks alone can miss.

### Golden v1 frozen (2026-12-14)

- **Review:** 24 keys fixed from your Part A/B answers. Part C spot check: 40 of 40 keys correct.
- **Machine check:** every key is checked against the database and the four rules (`scripts/validate_golden.py`). 0 problems.
- **Model answers cleaned:** 29 rewritten for leaked addresses, notes, `[TAG]` comments and one off-topic answer. Spot check
  cost ~$0.30, so Stage 1 total spend is **about $10.90**.
- **Contamination:** clean. Tests: 47 pass.
- **Frozen:** hashes in `data/labels/golden_v1_FROZEN.json`. Any later change makes golden_v2.

### Stage 1 closed (2026-12-14)

- **Baseline:** 2,490 runs, $5.90 plus a $0.18 dry run. Full results in `reports/stage1_baseline.md`.
- **Stage 1 total API spend: about $17** ($10.90 before the baseline, plus $6.08 for the baseline).
- **Tests:** 51 pass.
- **Write-up:** `posts/01_golden_dataset_and_baseline.md`. The metric tree is now v1, with baseline numbers.
