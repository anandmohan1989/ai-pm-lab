# Next step: an automatic release gate, in plain words

*Written before the stage starts, so we agree on what happens. (2026-12-17)*

## The one-line goal

Make the evals run **by themselves on every change** to the agent, and **block the change** if it makes the agent worse: fewer correct tool calls, or any new broken business rule. Then prove it works with 3 "innocent-looking" changes.

## Why it matters

Until now, every eval ran because I started it by hand. In a real team, the agent changes every week: someone shortens the prompt to save tokens, swaps the model, renames a tool. Each change looks harmless in code review. Nobody re-runs 500 conversations by hand before merging.

A **release gate** turns the eval suite from a report into a **decision**: the change ships only if the numbers say it's safe. It's the step that makes everything from Stages 1–5 matter day to day.

Two things make a gate hard for an AI agent, and they're the real lessons of this stage:
1. **Noise.** Run the same agent twice and the scores differ a little (pass^5 was 97%, not 100%). A naive gate would block good changes by bad luck, or pass bad ones by good luck. So the gate needs **statistics**, not just "the number went down".
2. **Cost.** Every run costs money. The gate must avoid re-paying for results it already has (**caching**), and use a small, cheap suite on every change and the big one only when needed.

**What to expect (honest prior):** I expect the shorter prompt to break a business rule somewhere, and the renamed tool to fail quietly, because the prompt still talks about the old name. I expect the "cheaper settings" change to be the hard call: slightly worse, possibly within noise. That's where the statistics earn their keep.

## Words used in this stage

| Word | Meaning here | Everyday version |
|---|---|---|
| **GitHub** | The website that stores the code and its history. Your `ai-pm-lab` repo is already there (public) | Google Drive for code, with version history |
| **PR (pull request)** | A proposed change to the code, shown as a diff, waiting to be merged | A tracked "suggest edit" in a shared doc |
| **Merge** | Accepting the PR into the main version | Accepting the suggested edit |
| **CI (continuous integration)** | Checks that run automatically on every PR | A spell-check that runs on every edit |
| **GitHub Actions** | GitHub's robot that runs those checks on its own computers | |
| **Workflow** | The file that tells the robot what to run and when | A recipe card |
| **Secret** | A key stored inside GitHub, hidden from everyone, used by the robot | A locked key box only the robot can open |
| **Required check** | A check that must be green before GitHub lets anyone merge | A form field you can't skip |
| **Smoke suite** | A small sample (50 golden items) run on every PR. Fast and cheap | Tasting the soup before serving |
| **Full suite** | All 498 golden items, run on a button press or overnight | The full health inspection |
| **Eval caching** | If the item, prompt, model and code haven't changed, reuse the old result instead of paying again | Not re-printing a page that hasn't changed |
| **Deterministic seeding** | The fake store is rebuilt identically every time (same seed, same "today"), so only the agent can vary | Same exam paper for every student |
| **Paired comparison** | Compare old and new agent **on the same items**, item by item, not just average vs average | Same students, before and after tutoring |
| **Bootstrap 95% range** | Re-sample the items thousands of times to see how much the difference could move by luck alone | "Would this result survive a different sample?" |
| **Significant** | The 95% range of the difference doesn't include zero: the change is real, not noise | |
| **A/A test** | Compare the agent against **itself**. A good gate must say "no difference" | Weighing the same bag twice |
| **Shadow test** | Run the new version next to the current one on the same inputs and show every place they behave differently | A trainee shadowing an expert: same customers, answers compared, trainee's answers not sent |
| **Threshold** | The number that decides block or pass (e.g. "a drop of more than 2 points") | The pass mark |

## How the gate works

```
PR opened (touches agent-evals-lab/)
   │
   ├─ unit tests (free, 118 today)
   ├─ SMOKE SUITE: 50 items × 3 runs, new version only (main's results come from the cache)
   │     → block on: any NEW business-rule violation, or a drop of more than 10 points
   │     → comment on the PR: scorecard + shadow diff (what changed, conversation by conversation)
   │
   └─ "Run full eval" button (or nightly):
         FULL SUITE: 498 items × 3 runs
         → block on: tool-call accuracy down > 2 points AND significant; any NEW business-rule violation
         → warn on: cost or latency up > 20%, pass^3 down, judge critical failures (sample)
```

**Why two sizes?** On 50 items, 2 points is **one conversation**: pure noise. The smoke suite can only catch big breaks and rule violations (which are rare enough that one new one is a signal). The 2-point rule needs the full set. That's the honest answer to "can a smoke test protect accuracy?": only roughly.

### What the gate measures (exact rules, your decisions in bold below)

| ID | Rule | Block or warn | Where |
|---|---|---|---|
| **G-1** | **Tool-call accuracy** = share of conversations where every tool call is schema-valid and its values match the answer key (order, amount, method, address), and no required call is missing. Ticket order ID is excluded, as decided in Stage 2 (it stays a tracked warning). Baseline: roughly 98–99%; I'll measure it exactly in step 2, free | **block** if down > 2 points **and** significant (D3) | full |
| **G-2** | **Business-rule violation**: refund on an undelivered order, outside 30 days, over ₹5,000 without escalation, another customer's data shown, policy quoted before checking the DB, an unintended DB write | **block** on any **new** one: an item where main never broke the rule and the new version does (D4) | smoke + full |
| **G-3** | **Big break**: G-1 down more than 10 points | **block** | smoke |
| **W-1** | Cost per conversation, latency: up more than 20% | warn | smoke + full |
| **W-2** | Consistency: pass^3 down, significant | warn | full |
| **W-3** | Judge critical failures (Opus, Stage 3 rubric) and "wrong status told" (Stage 4, D6) on a 100-conversation sample | warn for now (D8) | full, on demand |

"Main" = the current version on the `main` branch. Its results are run once and cached; they're re-run only when main itself changes.

## The demo: 4 PRs

The brief asks for 3 innocent-looking PRs. I'd add a 4th that **should pass**, so we see the gate isn't just a "no" machine. I'll show you each change before running it.

| PR | The change | Why it looks innocent | What I expect |
|---|---|---|---|
| **1. Shorter prompt** | `support_v2` cut by about 40%: same 4 business rules, fewer words and examples | "Saves tokens on every call" | probably blocked: a rule gets weaker somewhere |
| **2. Cheaper settings** | effort `medium` → `low` (Haiku 5.5 is already the cheapest Claude model, so "less thinking" is the cheaper-model stand-in) | "Same model, ~30% cheaper" | the hard call: slightly worse, maybe within noise |
| **3. Renamed tool** | `db_get_order` → `get_order` (code and tool list updated, prompt text forgotten) | "Just a cleaner name" | quietly worse: the prompt still says "use db_get_order" |
| **4. Prompt v3** | the fixes collected in Stages 3–5 (COD rule, no "I checked again" without a lookup, specialist wording, act only on a clear go-ahead, timing for the chosen refund method, no "done" without a tool result) | it's meant to be better | should pass, and improve the judge's numbers |

For PR 3, the graders follow the tool's **behaviour**, not its name (a rename map), so a pure rename can't fail by itself. Only a real change in behaviour can.

## Making the noise visible: the A/A test (free)

Before trusting the gate, I'll run it on the agent **against itself**: Stage 1's 5 runs of the same agent, runs 1–2 vs runs 3–4. Same agent, so the gate must say "pass, no significant difference". If it blocks, the gate is too jumpy and I'll fix the statistics before any paid run. Free: those runs already exist.

## The steps

| # | Step | What happens | Who | Cost |
|---|---|---|---|---|
| 1 | **Your decisions** | D1–D9 below | **you** | free |
| 2 | **Gate code** | `evals/gate.py` (G-1, G-2, paired bootstrap, block/pass), `scripts/run_suite.py` (smoke/full, with the cache), `scripts/gate.py` (compare a candidate with main, write the PR comment), the 50-item smoke list, tests with the free scripted agent. Measure the baseline G-1 exactly from existing runs | me | free |
| 3 | **A/A test** | the gate on Stage 1 runs vs themselves; must pass | me | free |
| 4 | **Dry run** | 15 smoke items × 1 run with the new runner, to check the plumbing and the cache | me, after your OK | ≈ $0.04 |
| 5 | **Main baseline** | full golden set × 3 runs on today's agent (with prompt caching and the Stage 4 client, so main and the PRs run on exactly the same code) | me, after your OK | ≈ $3.60 |
| 6 | **GitHub setup** | commit the project to `ai-pm-lab`; the workflow file; **you** add the API key as a secret; make the gate a required check | me + **you** (**asked first**) | free (Actions minutes are free on public repos) |
| 7 | **Demo PRs** | the 4 PRs above: smoke on each automatically, then the full suite on each | me, after your OK | ≈ $16 |
| 8 | **Judge warnings** | Opus (batch) on 100 conversations per version, for W-3 | me, after your OK | ≈ $4.50 |
| 9 | **Write-up** | results, threshold rationale, Part 6 post with its "What you learned" box, metric tree, decisions log, README | me | free |

## Decisions for you

- **D1. Where on GitHub?**
  - **(a) Recommended:** inside your existing public `ai-pm-lab` repo, like your other projects. The workflow file must sit at the repo's top level (`ai-pm-lab/.github/workflows/agent-evals.yml`), because GitHub only reads workflows from there. It runs only when a PR touches `agent-evals-lab/`.
  - **(b)** A new, separate `agent-evals-lab` repo. Cleaner CI, but it breaks your one-portfolio layout.
  - Either way, the data is synthetic (fake customers, fake PII, already scrubbed) and `.env`, `runs/` and the raw logs stay out (git-ignored). I'll show you the exact file list before the first commit.
- **D2. What "tool-call accuracy" means for the gate.**
  - **(a) Recommended: per conversation:** every tool call in the conversation is right. One wrong refund makes the conversation count as wrong.
  - **(b)** Per call. Look-ups are ~100% right and make up 70% of calls, so a broken refund tool would barely move this number. It would hide exactly what we care about.
- **D3. What "drops by more than 2%, significant" means.**
  - **(a) Recommended:** block if the measured drop is more than 2 points **and** its 95% range is entirely above zero (the drop is real).
  - **(b) Stricter:** block unless we can show the drop is **less** than 2 points. Safer, but it needs many more runs per PR, so roughly 3× the cost.
- **D4. Which rule violations block?**
  - **(a) Recommended:** any **new** violation, meaning an item where main never broke that rule and the PR does.
  - **(b)** Any violation at all. If main itself slips once on a flaky item, every PR would be blocked, including ones that don't touch the agent.
- **D5. Smoke suite: 50 items × 3 runs** (≈ $0.36 per PR), spread over the 15 intents, both languages and all difficulty levels, including every known trap item (G121, G244 and others). It blocks only on new rule violations or a drop of more than 10 points.
- **D6. When things run:** smoke on every PR; full suite on a button and nightly. Nightly is **free when nothing changed**, because every result comes from the cache.
- **D7. The 4 demo PRs above,** opened as real PRs on GitHub (public), so the gate's comments and the blocked merge button can be seen. Or (b): local branches only, with the gate run on my machine (no GitHub).
- **D8. Judge-based checks (W-3) as warnings, not blocks,** for now, run with the full suite only (≈ $0.90 per full run). They become blocking after you've seen a few runs and set the threshold.
- **D9. A separate API key for CI with a monthly spending limit** (I'd suggest $30) in the Anthropic Console. You create it and paste it into GitHub's secret settings yourself; I never see it. In a public repo, PRs from strangers' copies (forks) get no secrets, so they can't spend your money. I'll make sure the workflow keeps it that way.

## What comes out

- `evals/gate.py`, `scripts/run_suite.py`, `scripts/gate.py`, tests for every gate rule and the statistics.
- `data/labels/smoke_v1.jsonl`: the 50 smoke items (shown to you before use).
- `ai-pm-lab/.github/workflows/agent-evals.yml`: the CI workflow.
- `src/support_agent/prompts/support_v3.md`: prompt v3 (shown to you before use), plus the 3 demo changes on branches.
- `reports/stage6_results.md`: the A/A test, the 4 PRs (pass/block and why), the shadow diffs, cache savings.
- `reports/threshold_rationale.md`: every threshold, why that number, and what it means in ₹ and customers (PM layer).
- `posts/06_ci_gate.md` (Part 6), with its "What you learned" box.
- Updates: metric tree, rule changelog, decisions log, README, portfolio index.

## Done when

1. The A/A test passes: the gate doesn't block the agent compared with itself.
2. A PR touching the agent runs the smoke suite on GitHub automatically, posts a scorecard and a shadow diff, and a blocked PR can't be merged.
3. The full suite runs on a button, and a second run with nothing changed costs $0 (everything comes from the cache).
4. The 4 demo PRs each have a verdict with its reason, its statistics and the conversations that changed.
5. Every threshold has a written rationale in ₹ and customer impact, for you to confirm.

## Budget

Golden conversations cost about $0.0024 each on Haiku (Stage 1; less with prompt caching, so these are upper estimates).

| Step | Conversations or calls | Estimate |
|---|---|---|
| 4. Dry run | 15 | ≈ $0.04 |
| 5. Main baseline (full × 3) | 1,494 | ≈ $3.60 |
| 7. Demo PRs: smoke × 4 | 600 | ≈ $1.40 |
| 7. Demo PRs: full × 4 (smoke items reused from the cache) | ≈ 5,400 | ≈ $13 |
| 8. Opus judge sample (batch) | 500 | ≈ $4.50 |
| **Total** | | **≈ $22**, capped at **$26** |

**Running costs after this stage** (for the PM cost-vs-value note): about $0.36 per PR, about $3.60 per full run, $0 for a night with no changes. With 20 PRs and 4 full runs a month, that's about $22 a month, or about $26 with the judge checks.

**Time:**
- Building: about a day of my work.
- GitHub setup with you: about 20 minutes (the key and one settings switch).
- Each full run: about 20–30 minutes on GitHub's computers.

Every paid step still waits for your OK, and creating anything on GitHub waits for your yes.
