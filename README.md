# AI PM Lab

Hands-on AI experiments by a product manager. Each project asks a product question, builds the systems needed to answer it, measures them, and ends in a recommendation a PM can use.

## Projects

| Project | Product question | Status |
|---|---|---|
| [content-topic-scout](content-topic-scout/) | Can an AI agent scout weekly reel ideas for a niche creator (Indian retirees, personal finance), and how do you *know* its ideas are good? Agent loop, tracing, memory, code-check evals and an LLM judge calibrated on the creator's ratings. | Done: judge 👍 44% → 78%, cost per run $0.69 → $0.40 |
| [voice-pipeline-vs-duplex](voice-pipeline-vs-duplex/) | Cascaded voice pipeline (STT → LLM → TTS) vs full-duplex speech models (Moshi): what do you gain and lose, and which fits which product? 57 labelled calls, same GPU, same referee, use-case matrix, research on Gemini 4 Live / GPT-Live. | Done: pipeline wins all 15 use cases today (43/46 correct vs 19–23/46); duplex replies 10–30× faster |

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
