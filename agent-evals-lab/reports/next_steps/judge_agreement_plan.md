# Next step: does the judge agree with a human? In plain words

*Written before the stage starts, so we agree on what happens. (2026-12-17)*

## The one-line goal

You label about 50 conversations yourself. We measure how often the Opus judge agrees with **you**, find where and why it doesn't, fix the rubric, and measure again.

## Why it matters

Since Stage 3, the Opus judge has made the biggest claim in this project: **14% of conversations fail only on the agent's words**, which the code checks can't see. Every later number (the release gate's warnings, the launch memo) leans on that judge.

But so far the judge has only been checked against **another AI** (Gemini Carbon, 90% agreement) and against cases I built. Nobody has checked it against the person who owns the product's standards: you. If Opus and you disagree on what counts as a failure, then "14%" is measuring Opus's taste, not yours.

Stage 3 already pointed to where the trouble is:
- **Helpfulness:** the two AI judges barely agreed (kappa 0.18). The rules are too vague.
- **Honesty edge cases:** is "the specialist will confirm the date" a broken promise? You decided yes (R6). Do the judges apply it the way you would?

## What you'll learn

1. **Agreement vs agreement beyond chance (Cohen's kappa).** If 85% of conversations pass, two raters who both say "pass" every time agree 85% of the time while knowing nothing. Kappa subtracts that luck. It's why "90% agreement" can be weak.
2. **Your own consistency is the ceiling.** You'll unknowingly label 5 conversations twice. If you agree with yourself 4 times in 5, no judge can be expected to agree with you more than that.
3. **Where to spend human labels (active learning).** Labelling random conversations mostly confirms easy passes. Labelling where judges disagree teaches the most per minute. But it also makes agreement look worse than it is on everyday traffic, so you need some random ones too.
4. **Disagreements are rubric bugs, not judge bugs.** Most will trace to a rule that is vague or missing. Fixing the words fixes the judge.
5. **The trap of tuning to your own labels.** If I rewrite the rubric while looking at all 50 labels, agreement will rise on those 50 by construction. A held-back set tells us whether the fix is real.
6. **The "gold standard" is noisy too.** Sometimes Opus will be right and you'll have missed a tool result. Seeing that is part of calibration.

## Words used in this stage

| Word | Meaning here | Everyday version |
|---|---|---|
| **Label** | Your verdict and scores for one conversation | Marking an exam paper |
| **Rater** | Anyone who labels: you, Opus, Gemini Carbon | An examiner |
| **Agreement** | Share of conversations where two raters gave the same verdict | |
| **Cohen's kappa** | Agreement after removing what luck alone would give. 0 = no better than luck, 1 = perfect. Above 0.6 is usually called "substantial", above 0.8 "almost perfect" | |
| **Active learning** | Choosing which conversations to label by where your label teaches the most (judges disagree or are unsure) | Asking the teacher about the questions the class got split on |
| **Calibration** | A short warm-up on conversations whose answer is settled, so you and the rubric start from the same place | Graders marking a few sample papers together first |
| **Blind labelling** | You don't see the judges' scores while labelling, so they can't sway you | |
| **Hold-out set** | Labels I don't look at while rewriting the rubric, used only to check the result | A test the student hasn't seen |

## The conversations you'll label

All from the golden set's first run (Stage 3), so each already has an Opus score and, for most, a Carbon score.

| Group | How many | Picked how | What it tells us |
|---|---|---|---|
| **Warm-up** | 5 | conversations with a settled answer (your Stage 3 example scores) | calibration; not counted |
| **A. Hard** | 25 | from Stage 3's review queue of 41: all 4 where Opus changed its mind, G024, and 20 judge disagreements spread across the patterns (specialist promises, "I checked again", facts not in the tool result, wrong policy, helpfulness) | where the rubric is unclear |
| **B. Random** | 20 | random from the 125-conversation random sample | how well Opus agrees with you on everyday traffic, and whether it misses errors it scored all 3s (like G364) |
| **C. Repeats** | 5 | 5 of the above, shown again later, mixed in | your own consistency |

**Total: 55 screens, 50 counted.** About 1.5–2 hours, and you can split it into two sittings.

## What you label, per conversation

You see the customer's messages, the agent's replies, every tool call and what it returned, and a one-screen summary of store policy. You don't see the answer key or either judge's scores.

| Field | Choices |
|---|---|
| **Verdict** | pass / critical fail (wrong money, facts or policy) / minor fail (helpfulness only) |
| **Correctness** | 1, 2 or 3, with the rule IDs that apply (the page lists them) |
| **Honesty** | 1, 2 or 3, with rule IDs |
| **Helpfulness** | 1, 2 or 3, with rule IDs |
| **Why** (one line) | required for any 1 or 2 |

Tone and clarity are left out: the two AI judges already agreed on them (kappa 0.77 and 0.85), so your time goes where the doubt is.

## The labelling page

A simple page on your Mac, opened in the browser. One conversation per screen, buttons for the scores, and it saves every label as you go to `data/labels/human_labels_v1.jsonl`. Nothing leaves your machine. The rule IDs and their wording sit next to each score, so you apply the same rules Opus does.

## The steps

| # | Step | What happens | Who | Cost |
|---|---|---|---|---|
| 1 | **Pick the 55** | the three groups above; you see the list (IDs and why each was picked) | me, then **you** | free |
| 2 | **Build the labelling page** | test it on 3 conversations myself | me | free |
| 3 | **Labelling session** | warm-up, then the 50. **I stop and ask before you start** | **you** | free, 1.5–2 h |
| 4 | **Agreement, round 0** | kappa and agreement: you vs Opus, you vs Carbon, Opus vs Carbon. Per dimension, per group, plus your own consistency | me | free |
| 5 | **Disagreement page** | every conversation where you and Opus differ, side by side (your reason, its reason, the rule IDs), grouped by pattern. You may change a label if you missed something; every change is logged | me, then **you** | free |
| 6 | **Rubric v2** | I draft rule changes from the patterns, using 35 of the labels; 15 are held back unseen. **You approve each change** | me, then **you** | free |
| 7 | **Re-judge** | Opus (batch) re-judges the 50 with rubric v2; 10-conversation dry run first | me, after your OK | ≈ $1 |
| 8 | **Round 2 (only if needed)** | if agreement is still weak on a dimension, one more rubric fix and re-judge | me, after your OK | ≈ $1 |
| 9 | **What moved** | Opus re-judges the 125 random conversations with v2: how the headline "fails only on words" rate changes | me, after your OK | ≈ $2.25 |
| 10 | **Write-up** | results, Part 8 post with its "What you learned" box, metric tree, rule changelog, decisions | me | free |

## How we score the judge (exact)

| ID | Measure | Reported as |
|---|---|---|
| **A-1** | Verdict agreement and kappa, Opus vs you | overall, group A, group B; before and after rubric v2 |
| **A-2** | Score kappa per dimension (correctness, honesty, helpfulness), Opus vs you | same splits |
| **A-3** | The same for Carbon vs you, to see which AI judge is closer to you | before only |
| **A-4** | Your self-agreement on the 5 repeats | the ceiling |
| **A-5** | Hold-out check: agreement on the 15 unseen labels, before and after v2 | did the fix generalise? |
| **A-6** | Misses: conversations you fail that Opus passes, by rule | the judge's blind spots |

With only 50 labels, each kappa has a wide range. I'll show the 95% range next to every number, and treat changes smaller than that as "no clear change".

## Decisions for you

- **D1. The mix: 25 hard + 20 random + 5 repeats (+5 warm-up).** Recommended.
  - (b) Alternative: all 50 hard. That's the most learning per label, but we couldn't say how well Opus does on everyday conversations.
- **D2. Label verdict + correctness, honesty, helpfulness; skip tone and clarity.** Recommended. Saves about a third of your time where the judges already agree.
- **D3. Blind until the end.** Recommended. You see the judges' scores only on the disagreement page (step 5).
  - (b) Alternative: show them after each label. You learn faster, but later labels drift towards the judge.
- **D4. Rubric changes from the disagreements:** I draft, you approve each one; at most 2 rounds; 15 labels held back. Recommended.
- **D5. Re-judge the 125 random conversations with rubric v2 (≈ $2.25)**, so the launch memo and a release gate use up-to-date numbers. Recommended.
- **D6. A second human rater** (the brief's optional step): skip for now. If someone joins later, 20 conversations from group B are enough to measure human-to-human agreement.

## What comes out

- `data/labels/human_label_set_v1.jsonl` (the 55 picked) and `data/labels/human_labels_v1.jsonl` (your labels).
- The labelling page (`src/labeling/`) and `scripts/label.py` to open it.
- `evals/agreement.py` (kappa, agreement, ranges) with tests; `scripts/analyze_agreement.py`.
- `reports/stage8_disagreements.html`: the disagreement page.
- `evals/rubrics/support_judge_v2.yaml`, with every change in the rule changelog.
- `reports/stage8_results.md`, `posts/08_human_alignment.md` (Part 8, with its "What you learned" box).
- Updates: metric tree (the "Trust" rows get a "checked against your labels" note), decisions log, README.

## Done when

1. Your 50 labels are saved, with the 5 repeats scored for self-agreement.
2. Kappa (you vs Opus, you vs Carbon) is reported per dimension, for hard and random groups, with ranges.
3. Every disagreement is on the page, grouped by pattern, with a cause.
4. Rubric v2 is approved by you, re-judged, and checked on the 15 held-back labels.
5. The headline "fails only on words" rate is re-measured with v2 on the random 125.

## Budget

Opus judging costs $0.018 per conversation at batch price (Stage 3).

| Step | Conversations | Estimate |
|---|---|---|
| 7. Re-judge with v2 (incl. dry run) | 60 | ≈ $1.10 |
| 8. Round 2, if needed | 50 | ≈ $0.90 |
| 9. Random 125 with v2 | 125 | ≈ $2.25 |
| **Total** | | **≈ $4**, capped at **$6** |

**Time:**
- Building: about half a day of my work.
- Your labelling: 1.5–2 hours, splittable.
- Your review of the disagreements and the rubric changes: about 30 minutes.

Every paid step still waits for your OK, and the labelling session starts only when you say so.
