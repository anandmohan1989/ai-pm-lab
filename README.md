# AI PM Lab

Hands-on AI experiments by a product manager. Each project asks a product question, builds the systems needed to answer it, measures them, and ends in a recommendation a PM can use.

## Projects

| Project | Product question | Learning topics | Status |
|---|---|---|---|
| [content-topic-scout](content-topic-scout/) | Can an AI agent do a niche creator's weekly topic research (Indian retirees, personal finance) well enough that they'd make the reels, at a sensible cost, and how would a team *know*? | Building an agent (tool-use loop) · server vs. client tools · structured outputs · tracing · agent memory · human feedback · code-check evals · LLM-as-a-judge · judge calibration · eval-driven iteration · cost optimisation | Done: judge 👍 44% → 78%, cost per run $0.69 → $0.40 |
| voice-pipeline-vs-duplex | Cascaded voice pipeline (STT → LLM → TTS) vs full-duplex speech models (Moshi): what do you gain and lose, and which fits which product? | Voice AI architectures · real-time latency · turn-taking evals · on-device models · LLM-as-a-judge | In progress (not published yet) |

Also: [tiny-gpt-for-hinglish](https://github.com/anandmohan1989/tiny-gpt-for-hinglish), a small GPT built from scratch and trained on 11M Hinglish tweets (its own repo).

## Standard project layout

Every project uses the same skeleton, so any one of them is easy to pick up:

```
<project>/
  CLAUDE.md  README.md  pyproject.toml (own venv, Python 3.12)  .env.example  config.yaml  .gitignore
  src/        code
  data/raw/   inputs (large audio/weights git-ignored)   data/labels/  ground truth
  evals/      evaluation code
  runs/       outputs of each run (git-ignored)
  reports/    report.html and reports/figures/
  scripts/    one-command entry points: setup, run_*, run_eval, build_report
  tests/      fast offline checks
```

`content-topic-scout` was built before this layout was set: its code lives in `scout/` and its
run outputs in `runs/` and `traces/` (both git-ignored).
