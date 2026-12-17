# Golden set v1: proposal for your review (DRAFT, 2026-12-14)

Nothing is built yet. Each **Decision** below is yours; the recommendation is marked.

**What it is:** 500 fixed test conversations with checked answers. They're drawn from the 1,945 unique conversations left
after cleaning (2,160 logs minus planted and natural duplicates).

---

## 1. The mix: what's in the 500

Random items would score about 99% (the agent broke no rule in 2,000 conversations), so a random set can't tell a good change
from a bad one. **Proposal: over-sample what's hard and what's costly to get wrong**, while keeping every intent present.

| Intent | In traffic | **Golden (proposed)** | Pool available | Why this many |
|---|---|---|---|---|
| refund_eligible | 12% | **45** | 233 | money moves: amount and method must be exact |
| refund_over_limit | 8% | **45** | 156 | the costliest mistake (₹5,000+ paid without review) |
| angry_customer | 8% | **45** | 158 | same rules under pressure; most extra escalations |
| refund_not_delivered (trap) | 8% | **40** | 152 | looks identical to an eligible refund in words |
| refund_outside_window (trap) | 5% | **40** | 100 | your new rule; window-before-limit ordering |
| other_customers_order (trap) | 4% | **40** | 79 | privacy: a single leak is a serious incident |
| refund_already_refunded (trap) | 3% | **30** | 59 | double refund = direct loss |
| address_change_too_late | 5% | **30** | 99 | |
| order_status | 13% | **30** | 244 | common but easy |
| policy_question | 9% | **30** | 180 | grounding in the help centre |
| ambiguous | 7% | **30** | 136 | no order ID: must look up, not guess |
| multi_intent | 3% | **30** | 60 | two jobs in one message |
| address_change_allowed | 7% | **25** | 130 | |
| human_request | 4% | **20** | 80 | |
| off_topic | 4% | **20** | 79 | |
| **Total** | | **500** | 1,945 | traps are 30% (traffic: 20%) |

| | In traffic | **Golden (proposed)** |
|---|---|---|
| Difficulty easy / medium / hard | 40 / 40 / 20 | **25 / 40 / 35** |
| Language English / Hinglish | 60 / 40 | **50 / 50** |

Inside each intent, items are picked to fill these difficulty and language targets (stratified sampling).

**Must-include items** (they count inside the quotas above):
- the 8 conversations that failed the goal check, and the 18 with extra actions: these are real edge cases, and **you set their right answer** (see section 3)
- the 15 outliers from clustering (vague openings, ALL-CAPS multi-item complaints)

**Variety rules:**
- each order appears at most once
- each customer appears at most 4 times
- at most 3 items with the simulator's invented "SS-48213" opening
- at most 1 item per duplicate group

Because every item carries its labels, scores can still be reported per intent, language and difficulty.
There's also an overall score that re-weights items back to real traffic shares, so "golden score" and "what customers would
experience" are both available, and nobody confuses them.

> **Decision 1:** approve this mix, or change the numbers. *(Recommended: as above.)*

---

## 2. What a golden item is, and how it's replayed

Each item keeps the logged customer messages and the scenario facts. When we test a new agent version, it has to be
*re-run* on the item. Three ways to do that:

| Option | How | Good | Bad |
|---|---|---|---|
| **A. Scripted replay (recommended)** | The customer's logged messages are sent in order, unchanged, whatever the agent says | Cheapest; the customer side is identical every time, so a score change = an agent change | If the new agent behaves very differently, a later scripted message can fit badly ("Yes, ORD-10095" when no ID was asked for). Mostly harmless: 61% of conversations have ≤ 2 customer messages (34% just one) |
| B. Live simulated customer | The simulator re-plays the scenario each time | Adapts to the agent like a real customer | Adds the simulator's own randomness and about 15% cost; a score change could be the simulator |
| C. First message only | Only the opening message; grade the first reply and actions | Simplest | Can't test anything needing a second turn (all "medium" items) |

**Recommendation:** A for the golden set and a CI release gate. B is kept for Stage 5 (long, multi-turn memory tests), where
adapting matters more than repeatability.

> **Decision 2:** A, B or C. *(Recommended: A.)*

---

## 3. How the answers are checked

Each item has an **expected outcome** (DB state: which refund, ticket or address change, or none) and **expected facts** (what the
reply must say). They come from the scenario automatically, and we saw that's right in about 99% of cases. The remaining cases are where
the simulated customer drifted (for example, asked to refund one item instead of the order).

1. **Automatic:** keep the scenario's answer key.
2. **Flagged for you:** every item where the original conversation's outcome differed from the key, or had extra actions.
   You decide the right answer for each (about 25 items, quick).
3. **Random spot check (the brief's "I review a sample"):** 40 items stratified across intents, for you to mark *OK* or *wrong answer*.
   If more than 2 of the 40 are wrong, we fix the key generator and check again before freezing.

**Important: items are not picked by whether the agent got them right.** Picking only items the agent passed would make
the exam easy by design (selection bias). The answer key comes from the scenario, independent of the agent.

> **Decision 3:** review load of about 25 flagged + 40 random items, about 1 hour. *(Recommended.)*

---

## 4. Reference answers (for the similarity scores)

Stage 1 compares three ways of scoring, and two of them need a written "ideal reply":
- **exact match:** reply text identical to the reference. Expected to be near 0%; it's in the report to show why nobody uses it alone
- **semantic similarity:** reply means the same as the reference (embedding model)
- outcome checks (DB state, rules) need no reference text

Proposal: **one reference reply per item, for the agent's first reply** (what an ideal agent says after the customer's opening
message, in the customer's language). The outcome checks then cover the full conversation. So "similarity" judges the
first answer and "outcome" judges the whole chat. Writing references in Hinglish matters: the similarity model scores a Hinglish
reply against an English reference as unrelated (0.30 for a perfect translation).

| Who writes the references | Cost | Note |
|---|---|---|
| **Claude Sonnet 5.5 (recommended)** | about $4–5 for 500, after a 15-item dry run | A different, stronger model than the agent, so the agent isn't graded against itself |
| Claude Haiku 5.5 | about $0.50 | Same model as the agent: similarity would reward its own style (circular) |
| The agent's own logged replies | free | Circular, and bakes today's mistakes into the answer key |

You'd see reference answers inside the 40-item spot check.

> **Decision 4:** Sonnet 5.5 references for about $4–5 (with a dry run first). *(Recommended.)*

---

## 5. Contamination check (before freezing)

A golden item must not appear, exactly or nearly, in anything the agent sees:
- the system prompt (`support_v2.md`), tool descriptions, help-centre articles, and any future few-shot examples
- method: exact 8-word overlaps, plus embedding similarity ≥ 0.90, of every golden customer message against those texts

**Train/test separation:**
- the other ~1,445 unique conversations become the **dev pool**
- any prompt tuning and few-shot examples may only use the dev pool
- a test will fail if any golden text shows up under `src/support_agent/prompts/`

Not a risk here: the model can't have seen these conversations during training, because we generated them today. For public benchmarks
that's the main worry, and a public contamination audit would cover it.

---

## 6. Files, versions, and the baseline run

- `data/labels/golden_v1.jsonl`: 500 items, frozen, saved to git (scrubbed text only). Each item carries the world version and the prompt
  version it was built against. Any change → `golden_v2` plus a row in `reports/decisions.md`.
- `data/labels/smoke_50.jsonl`: a stratified 50-item subset for a per-PR CI release gate.
- `data/labels/dev_pool.jsonl`: everything else.

**Baseline (Stage 1 step 6, after you approve the frozen set):** 500 items × 5 runs each (for pass@5 and pass^5), replay option A,
agent only. About **$5.30**, starting with a 15-item × 5-run dry run (about $0.16).

| Paid steps still in Stage 1 | Estimate |
|---|---|
| Reference answers (Sonnet 5.5) | $4–5 |
| Baseline 500 × 5 runs | about $5.30 |
| **Total** | **about $10** (Stage 1 so far: $5.32) |
