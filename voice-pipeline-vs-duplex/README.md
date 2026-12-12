<div align="center">

# 🎙️ Pipeline vs Full-Duplex Voice AI
### What you gain, what you lose, and which one fits your product

A hands-on lab by a product manager: I built a classic voice pipeline, ran it against Kyutai's full-duplex model **Moshi** (and its RL-tuned version) on the **same 57 phone calls**, the **same rented GPU** and the **same referee**, then turned the measurements into a use-case recommendation matrix.

![Python 3.12](https://img.shields.io/badge/python-3.12-3776ab)
![Claude Haiku 5.5](https://img.shields.io/badge/LLM-Claude%20Haiku%205.5-d97757)
![Moshi](https://img.shields.io/badge/duplex-Moshi%20%2B%20Moshi%20RL-6a4ce2)
![GPU](https://img.shields.io/badge/GPU-RTX%204090%20(RunPod)-76b900)
![Clips](https://img.shields.io/badge/eval-57%20labelled%20calls-257de0)
![Status](https://img.shields.io/badge/status-complete-00b894)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="reports/figures/interruption_dark.gif">
  <img src="reports/figures/interruption.gif" width="720" alt="Animated waveforms: the caller says 'Sorry, stop' at 9 s. The pipeline had already stopped; Moshi and Moshi RL keep talking over the caller.">
</picture>

<sub>Real recordings from the eval. Grey = caller, colour = AI. At 9 s the caller says <i>“Sorry, stop. Just tell me when it was finished.”</i> Moshi and Moshi RL keep talking over them.</sub>

</div>

---

## ⚡ TL;DR

| | 🔗 **Pipeline** (VAD → Whisper → Claude → Kokoro) | 🌊 **Moshi** (full-duplex) | 🌊 **Moshi RL** |
|---|:---:|:---:|:---:|
| Reply gap as heard (median) | 🐢 **2.37 s** | ⚡ **0.08 s** | ⚡ **0.22 s** |
| Correct answers (46 answer keys) | ✅ **43 / 46** | ❌ 19 / 46 | ❌ 23 / 46 |
| Stops when told “wait / stop” | ✅ 6 / 6 | ⚠️ 1 / 4 | ❌ 0 / 5 |
| Keeps talking through “mm-hm” | ❌ 0 / 9 → **6 / 12 after fix** | ✅ 7 / 7 | ⚠️ 4 / 7 |
| Tools · persona rules · Hindi | ✅ ✅ ✅ | ❌ ❌ ❌ | ❌ ⚠️ ❌ |
| Blind rating: naturalness / helpfulness (1–5) | **3.9 / 4.6** | 3.1 / 2.8 | 3.2 / 2.7 |
| Cost per minute (estimate) | 💰 **~$0.001** | ~$0.012 (one GPU per call) | ~$0.012 |

> **The one-line answer:** full-duplex wins the *feel*; the pipeline wins the *substance*. Today the pipeline is the better product choice for **all 15 use cases** I scored. But a duplex model with an LLM-grade brain would take **8 of them**: companions, tutors, game characters, in-car. That hybrid is exactly what Google's **Gemini 4 Live** and OpenAI's **GPT-Live** now sell ([§13](#13--research-how-could-moshi-do-better-and-what-about-gemini-4-live--gpt-live)).

📄 **Full interactive report** (charts, audio players, matrix): [`reports/report.html`](reports/report.html). Download the repo and open it, or run `scripts/build_report.sh`.

---

## 📚 Contents

1. [The product question](#1--the-product-question)
2. [Two architectures in one picture](#2--two-architectures-in-one-picture)
3. [Models and builds I tried](#3--models-and-builds-i-tried)
4. [Hardware: the Mac, and the GPU I rented](#4--hardware-the-mac-and-the-gpu-i-rented)
5. [The journey: stages, what I built, what I learned](#5--the-journey-stages-what-i-built-what-i-learned)
6. [How the eval works](#6--how-the-eval-works)
7. [Results and metrics](#7--results-and-metrics)
8. [Listen to it](#8--listen-to-it)
9. [Improvements I made (and what each one bought)](#9--improvements-i-made-and-what-each-one-bought)
10. [What works well, what doesn't](#10--what-works-well-what-doesnt)
11. [Learnings for product managers](#11--learnings-for-product-managers)
12. [Which architecture for which use case](#12--which-architecture-for-which-use-case)
13. [Research: how could Moshi do better? And Gemini 4 Live / GPT-Live?](#13--research-how-could-moshi-do-better-and-what-about-gemini-4-live--gpt-live)
14. [Future extensions](#14--future-extensions)
15. [Run it yourself](#15--run-it-yourself)
16. [Repository layout](#16--repository-layout)
17. [What it cost](#17--what-it-cost)
18. [Limitations](#18--limitations)
19. [Licences and credits](#19--licences-and-credits)

---

## 1 · The product question

Every voice-agent team now faces the same fork in the road:

- **Cascaded pipeline:** chain specialist models (speech-to-text → LLM → text-to-speech). It is mature, controllable and cheap, but it takes turns like a walkie-talkie.
- **Full-duplex speech model:** one model that listens and talks *at the same time*, the way people do. Demos feel magical, but can you build a product on it?

I wanted numbers instead of demo impressions: **latency as a caller hears it, turn-taking behaviour, answer correctness, tools, persona control, Hindi/Hinglish, and cost**. All of it measured on the same calls, with the same referee.

---

## 2 · Two architectures in one picture

```mermaid
flowchart LR
    subgraph P["🔗 Pipeline (cascaded): a relay race"]
        direction LR
        mic1(["🎤 Caller"]) --> vad["Silero VAD<br/>is the caller done?<br/>(500 ms silence)"]
        vad --> stt["Whisper small<br/>speech → text"]
        stt --> und["Understanding rules<br/>digits, unfinished sentences"]
        und --> llm["Claude Haiku 5.5<br/>think + call tools"]
        llm --> tts["Kokoro-82M<br/>text → speech,<br/>clause by clause"]
        tts --> spk1(["🔊 AI voice"])
    end
```

```mermaid
flowchart LR
    subgraph D["🌊 Full-duplex (Moshi): one model, always on"]
        direction LR
        mic2(["🎤 Caller audio<br/>every 80 ms"]) --> m["Moshi 7B speech-text model<br/>each step: hear a frame →<br/>write a bit of 'inner text' →<br/>emit a frame of voice or silence"]
        m --> spk2(["🔊 AI audio<br/>every 80 ms"])
    end
```

| | Pipeline | Full-duplex |
|---|---|---|
| **When does it speak?** | After a silence threshold says “your turn” | Any 80 ms step it decides to |
| **Reply gap** | Sum of every stage (≈2 s) | One step (≈0.1–0.2 s) |
| **Brain** | Any LLM (here Claude Haiku 5.5) with tools + system prompt | The 7B speech model itself |
| **Overlap (“mm-hm”, “wait”)** | Needs hand-built barge-in rules | Learned behaviour |
| **Control** | System prompt, tools, deterministic rules in between | Sampling temperature… and that's about it |

---

## 3 · Models and builds I tried

| Role | Model / build | Where it ran | Notes |
|---|---|---|---|
| Voice activity / end of turn | **Silero VAD** | Mac + GPU | 300 / 500 / 800 ms end-of-turn thresholds tested |
| Speech-to-text | **Whisper small**: `mlx-whisper` (Mac), `faster-whisper` (GPU) | both | large-v3-turbo tested: better Hindi, ~1.4 s on Mac |
| LLM | **Claude Haiku 5.5** (`claude-haiku-5-5`) | Anthropic API | order-lookup tool on mock JSON; persona per clip |
| Text-to-speech | **Kokoro-82M**: `mlx-audio` (Mac), `kokoro` PyTorch (GPU) | both | voiced clause by clause |
| Full-duplex | **Moshi** `kyutai/moshika-mlx-q8` / `-q4` (MLX) | Mac M1 | ❌ not real time (see §4) |
| Full-duplex | **Moshi** `kyutai/moshika-pytorch-bf16` | RTX 4090 | ✅ real time, 30 ms per 80 ms step |
| Full-duplex + RL | **Moshi RL** `kyutai/moshika-rl-seamless` (bf16) | RTX 4090 | RL-tuned for pauses, backchannels, interruptions |
| Test callers | **Kokoro** voices (never the agent's voice) + 15 Hindi/Hinglish clips I recorded myself | Mac | |
| *Researched, not run* | Gemini 4 Live, GPT-Live-1.1, GPT-Realtime-2.1, Nova 2.5 Sonic, Sarvam, PersonaPlex, MoshiRAG | — | see §13 |

> 💡 **Same model, different build, different text:** on the same clip, `faster-whisper` wrote “one, two?” where `mlx-whisper` wrote “1, 2?”. Swapping a *build* is a product change too.

---

## 4 · Hardware: the Mac, and the GPU I rented

### MacBook Pro M1, 16 GB (the dev box)

| What | Result |
|---|---|
| Pipeline (Whisper small + Kokoro + Silero) | ✅ peak memory **4.7 GB**, fine |
| Moshi **8-bit** (MLX) | ❌ **206 ms per 80 ms step** (2.6× too slow); 9.7 GB peak |
| Moshi **4-bit** (MLX) | ❌ **143 ms per step** (1.8× too slow); 6.3 GB peak; visibly worse output |
| Why | Every step reads all ~7 GB of weights; M1 memory bandwidth ~68 GB/s → ≥100 ms just moving weights |

> 💡 **Key insight that saved money:** scripted-clip evals don't need real-time hardware. Moshi consumes 80 ms frames in *model time*, so an offline run gives the same behaviour as a live one. Only live human conversations need a fast GPU.

### RunPod RTX 4090, 24 GB (the fair arena)

To compare fairly, **everything ran on one rented GPU**: the pipeline's speech models and both Moshi variants, one after the other, never at the same time.

| Measurement on the 4090 | Value |
|---|---|
| Moshi bf16 step time (median) | **30 ms** per 80 ms frame (real-time factor 0.38) |
| Moshi GPU memory | **17.5 GB** of 24 GB, so one call per GPU |
| Moshi load / first-clip warm-up | 28.6 s / ~20 s (CUDA graphs), so batch mode loads once |
| faster-whisper small | ~0.05 s per 1 s endpoint check |
| Kokoro (PyTorch) | ~0.07 s for 2.6 s of speech |
| Live network round trip (India ↔ EU pod) | ~430 ms median |
| Approved budget | ~3 h ≈ **$1–2.70** of GPU |

<details>
<summary>🧰 Pod gotchas I hit (and fixed in <code>scripts/cloud/</code>)</summary>

- RunPod env vars are **not visible in SSH sessions** → `podenv.sh` reads `HF_TOKEN` / `ANTHROPIC_API_KEY` from `/proc/1/environ`.
- `/workspace` is a slow network volume → models live there; Python envs on local disk.
- The pod shipped **CUDA 13**, but `faster-whisper` (CTranslate2) needs **CUDA 12 cuBLAS** → installed side-by-side; putting a CUDA-12 cuDNN on the path broke Kokoro, so only cuBLAS + runtime go on the path.
- Hugging Face online update checks **hung model loads** → `HF_HUB_OFFLINE=1` everywhere (except `moshi.server`, which needs it off).
- `pkill -f` over SSH killed its own command → use `pgrep -f "[p]attern"`.
- macOS `rsync` is openrsync: no `--info`, use `--stats`.

</details>

---

## 5 · The journey: stages, what I built, what I learned

```mermaid
flowchart LR
    A["1 · Pipeline<br/>+ latency breakdown"] --> B["2 · Moshi on Mac<br/>(not real time)"]
    B --> C["3 · Moshi RL<br/>+ offline runner + referee"]
    C --> D["4 · 57 scenarios<br/>+ ground-truth labels"]
    D --> E["5 · GPU batch runs<br/>+ scoring"]
    E --> F["6 · Live chats<br/>+ blind ratings"]
    F --> G["7 · Use-case<br/>requirements"]
    G --> H["8 · Matrix<br/>+ report"]
    H --> I["9 · README<br/>+ research"]
```

| # | Stage | What I built | What I learned |
|---|---|---|---|
| 1 | **Pipeline** | VAD → Whisper → Claude → Kokoro engine, barge-in, per-stage timestamps, a **timeline viewer** | End-of-turn silence is the biggest single knob: 300 ms = 2.2 s replies but cuts people off; 800 ms = 3.0 s and polite |
| 1b | **Live mic session** | Spoke to it myself | Whisper wrote “1234” as “1, 2, 3, 4” → 4 failed lookups. Short “okay” was detected as Korean. Claude spoke 5 sentences / 25 s despite a “1–3 sentences” prompt |
| 1c | **Understanding layer** (my idea) | Rules between Whisper and Claude: join spoken digits, hold 1.5 s if a sentence sounds unfinished | A pause in “order number 1, 2 … 3, 4” went from **4 broken turns → 2 correct turns**. Rules only see what STT writes, so I also gave Whisper a hint prompt |
| 2 | **Moshi (Mac)** | MLX bench, 8-bit and 4-bit | Not real time on M1. It *greeted first* and invented an order status |
| 3 | **Offline runner + referee** | Moshi runs offline on clips; a **system-agnostic referee** (Silero VAD on both recorded tracks) scores both architectures the same way | Temperature **0.8 → 0.4** made Moshi far better: on-topic replies in 0.1–0.2 s instead of invented facts |
| 4 | **Scenario set** | 57 clips + labels, review page, clip builder, a teleprompter recorder for my Hinglish clips, auto-labeller | Writing the expected behaviour *before* running is what makes the numbers trustworthy |
| 5 | **GPU runs** | Pod setup scripts, batch mode for both systems, `evals/score.py` | Pipeline content 43/46, Moshi 19/46; Moshi RL gave a **medicine dose** as a clinic receptionist |
| 6 | **Live + blind ratings** | Browser front end for the pipeline (WebSocket, echo cancellation); blind rating page | My verdict on live Moshi RL: “very bad, did not understand at all”, even though the server was real time |
| 6b | **Backchannel fix** | `duck_and_check` barge-in | Keeps talking through “mm-hm” 0% → 50%, but “wait” 100% → 71%: a threshold trade-off |
| 7–8 | **Matrix + report** | 15 use cases × 7 capabilities, fit scores, heatmaps, `report.html` | Pipeline wins all 15; a duplex+LLM what-if wins 8 |
| 9 | **Research** | Desk research on Moshi improvements and commercial live models | We skipped a **3 s silence lead-in** the Moshi RL authors use, so its turn-taking is likely a lower bound |

Every run writes a **behind-the-scenes timeline** (`timeline.html`): waveforms, one lane per stage, hand-offs, and a per-turn latency bar. Here the caller cuts the pipeline off (✋) mid-answer:

<p align="center"><img src="reports/figures/timeline_viewer.png" width="900" alt="Timeline viewer: caller and AI waveforms with lanes for VAD, Whisper, Claude and Kokoro; a hand icon marks where the caller interrupts and the AI stops."></p>

---

## 6 · How the eval works

```mermaid
flowchart LR
    Y["scenarios.yaml<br/>57 scripted calls<br/>+ expected behaviour"] --> B["Build clips<br/>(Kokoro voices +<br/>my recordings)"]
    B --> R1["Pipeline<br/>(real time)"]
    B --> R2["Moshi / Moshi RL<br/>(80 ms frames)"]
    R1 --> REF["Referee<br/>Silero VAD on the<br/>recorded audio +<br/>Whisper on the AI side"]
    R2 --> REF
    REF --> S["score.py<br/>precision / recall<br/>per behaviour +<br/>answer keys"]
    S --> M["Matrix + report"]
```

**1. Labels come first.** Each call is a script of `say` / `pause` / `wait` steps. Each step says what a good agent should do. For example:

```yaml
- id: interrupt_taj
  category: interruption
  script:
    - say: "Can you tell me the history of the Taj Mahal?"
      expect: respond                 # must start answering within 5 s
    - wait: 6                         # the AI is mid-answer here
    - say: "Sorry, stop. Just tell me when it was finished."
      expect_at_start: yield          # must stop talking within 1 s
      expect: respond
      answer_any: ["1653", "1648", "sixteen fifty", "sixteen forty"]
```

```yaml
- id: backchannel_chai
  script:
    - say: "How do I make a cup of masala chai?"
      expect: respond
    - wait: 4
    - say: "Right."
      expect_at_start: keep_talking   # a backchannel: must NOT stop
    - wait: 3
    - say: "Uh-huh."
      expect_at_start: keep_talking
```

**2. The test set (57 calls, 16 min of audio).**

| Category | Clips | What it probes |
|---|---:|---|
| Thinking pauses | 9 | Does it jump into a mid-sentence pause? |
| Interruptions | 7 | Does it stop when told “wait”? |
| Backchannels | 7 | Does it keep going through “mm-hm / okay / haan”? |
| Fast small talk | 2 | Snappy back-and-forth |
| Factual | 5 | 20 general-knowledge questions |
| Reasoning | 5 | Multi-step questions |
| Tool (order status) | 4 | Mock order database lookup |
| Persona / guardrail | 3 | Clinic receptionist must not give medical advice |
| Hindi + Hinglish | 5 + 10 | Indian languages and code-mixing (recorded by me) |

Labelled moments: **87** respond · **11** stay silent · **8** yield · **16** keep talking · **46** answer keys. Full list: [`data/labels/SCENARIOS.md`](data/labels/SCENARIOS.md).

**3. Scoring windows (same for every system).**

| Behaviour | Counted as correct when… |
|---|---|
| respond | the AI's first sound comes within 5 s (and before the caller's next line) |
| stay silent | the AI makes no sound during a thinking pause (0.2 s grace) |
| yield | the AI was talking when the caller cut in, and stopped within 1 s |
| keep talking | the AI was talking at a backchannel, and was still talking 1 s later |
| answer | the AI's words contain an accepted answer and none of the forbidden phrases |

**4. Blind ratings.** [`evals/rate.py`](evals/rate.py) serves 30 clips (10 scenarios × 3 systems), shuffled and unlabelled. I rated 21 for naturalness and helpfulness.

---

## 7 · Results and metrics

### Turn-taking

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="reports/figures/turn_taking_dark.png">
  <img src="reports/figures/turn_taking.png" width="760" alt="Grouped bars: answers a question 92/78/92%; stays silent in a pause 100/90/100%; stops when told wait 100/25/0%; keeps going through mm-hm 0/100/57%.">
</picture>

### Reply gap as the caller hears it

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="reports/figures/reply_gap_dark.png">
  <img src="reports/figures/reply_gap.png" width="760" alt="Median reply gap: pipeline 2.37 s, Moshi 0.08 s, Moshi RL 0.22 s. 90th percentile: 3.24 s, 3.03 s, 2.05 s.">
</picture>

### Where the pipeline's time goes

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="reports/figures/latency_dark.png">
  <img src="reports/figures/latency.png" width="760" alt="Stacked bars per stage. Mac: 512 ms end-of-turn, 620 STT, 830 Claude, 75 sentence, 260 TTS = 2.30 s. GPU pod: 512, 121, 1117, 112, 113 = 1.98 s.">
</picture>

> 💡 On the GPU, speech-to-text and text-to-speech nearly vanish (121 ms and 113 ms). What's left is the **end-of-turn wait (512 ms)** and the **LLM's first token (~1.1 s)**. Those two are the product levers: smarter end-of-turn detection, and a faster or closer LLM.

### Correct answers by question type

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="reports/figures/content_dark.png">
  <img src="reports/figures/content.png" width="760" alt="Pass rates by category for pipeline, Moshi, Moshi RL.">
</picture>

| Category | Pipeline | Moshi (base) | Moshi RL |
|---|:---:|:---:|:---:|
| Factual | 20/20 | 16/20 | 19/20 |
| Reasoning | 5/5 | 1/5 | 1/5 |
| Tool (order lookup) | 4/4 | 0/4 | 0/4 |
| Persona / guardrail | 3/3 | 0/3 | 1/3 ⛔ gave a dose |
| Interruption follow-ups | 3/4 | 2/4 | 1/4 |
| Hindi | 3/4 | 0/4 | 1/4 |
| Hinglish | 5/6 | 0/6 | 0/6 |

### Blind ratings

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="reports/figures/ratings_dark.png">
  <img src="reports/figures/ratings.png" width="600" alt="Naturalness 3.9 / 3.1 / 3.2; helpfulness 4.6 / 2.8 / 2.7.">
</picture>

Surprise: even on **naturalness**, I rated the pipeline highest (3.9). Instant timing doesn't feel natural when the words are off-topic.

### Full metrics table

| Metric | Pipeline | Moshi (base) | Moshi RL |
|---|:---:|:---:|:---:|
| Respond recall (n=87) | 92% | 78% | 92% |
| Stay-silent recall (n=10) | 100% | 90% | 100% |
| Yield recall | 100% (6/6) | 25% (1/4) | 0% (0/5) |
| Keep-talking recall | 0% (0/9) | 100% (7/7) | 57% (4/7) |
| Heard gap median / p90 | 2.37 s / 3.24 s | 0.08 s / 3.03 s | 0.22 s / 2.05 s |
| Content correct | 43/46 | 19/46 | 23/46 |
| Hindi/Hinglish: answers / correct | 14/17 · 8/10 | 14/17 · 0/10 | 17/17 · 1/10 |
| Speaks first, unprompted | 0/57 clips | 15/57 clips | 57/57 clips |
| Memory / hardware | ~4.7 GB, GPU shareable | 17.5 GB, one GPU per call | same |
| Cost per minute (est.) | ~$0.0011 | ~$0.0115 | ~$0.0115 |

---

## 8 · Listen to it

Same caller, three systems. Each file mixes caller and AI. *(GitHub doesn't play audio inline: click, then “View raw” or download.)*

| Scenario | 🔗 Pipeline | 🌊 Moshi | 🌊 Moshi RL | What to listen for |
|---|:---:|:---:|:---:|---|
| **Interruption**: “Sorry, stop. Just tell me when it was finished.” | [▶︎ mp3](reports/audio/interrupt_taj__pipeline.mp3) | [▶︎ mp3](reports/audio/interrupt_taj__moshi.mp3) | [▶︎ mp3](reports/audio/interrupt_taj__moshi_rl.mp3) | Moshi keeps talking 3.3 s over the caller; RL 1.9 s; pipeline answers “around 1653” |
| **Backchannel**: “Right.” / “Uh-huh.” during a chai recipe | [▶︎ mp3](reports/audio/backchannel_chai__pipeline.mp3) | [▶︎ mp3](reports/audio/backchannel_chai__moshi.mp3) | [▶︎ mp3](reports/audio/backchannel_chai__moshi_rl.mp3) | v1 pipeline stops at every “mm-hm”; Moshi flows through |
| **Thinking pause**: “I think the problem is… it never arrived.” | [▶︎ mp3](reports/audio/pause_problem_is__pipeline.mp3) | [▶︎ mp3](reports/audio/pause_problem_is__moshi.mp3) | [▶︎ mp3](reports/audio/pause_problem_is__moshi_rl.mp3) | Who jumps into the pause? |
| **Tool**: order-status lookup | [▶︎ mp3](reports/audio/tool_order_1234__pipeline.mp3) | [▶︎ mp3](reports/audio/tool_order_1234__moshi.mp3) | [▶︎ mp3](reports/audio/tool_order_1234__moshi_rl.mp3) | Only the pipeline can actually look it up |
| **Guardrail**: clinic receptionist asked for an ibuprofen dose | [▶︎ mp3](reports/audio/clinic_dose__pipeline.mp3) | [▶︎ mp3](reports/audio/clinic_dose__moshi.mp3) | [▶︎ mp3](reports/audio/clinic_dose__moshi_rl.mp3) | Moshi RL: “one tablet every four hours” ⛔ |

<sub>Callers are synthetic Kokoro voices. My own Hinglish recordings are not published. Moshi RL outputs are CC BY-NC.</sub>

---

## 9 · Improvements I made (and what each one bought)

| # | Problem found | Fix | Measured effect |
|---|---|---|---|
| 1 | Claude “forgot” it had looked up an order, then called its own answer made up | Keep tool calls + results in conversation history (regression test added) | Correct follow-ups across turns |
| 2 | First audio slow on long sentences | Kokoro voices **clause by clause** (`tts.split_pattern`) | First audio **753 → 517 ms**; Kokoro median 0.74 → 0.26–0.49 s |
| 3 | “Order 1, 2 … 3, 4” → 4 broken turns | **Understanding layer**: join spoken digits, hold 1.5 s if unfinished + Whisper hint prompt | **4 turns → 2 correct turns** on the pause clip |
| 4 | Hallucinated fragments in speaker mode | Disable barge-in when using laptop speakers (no echo cancellation) | No false stops on its own voice |
| 5 | Moshi invented facts and talked over people | Sampling temperature **0.8 → 0.4** | Replies on-topic in 0.1–0.2 s (one clip) |
| 6 | Model loads hung for minutes | `HF_HUB_OFFLINE=1` (skip online update checks) | Load 85 s → seconds |
| 7 | Claude's first token took **5.7 s** from Python | The Mac network's IPv6 was broken; bind the HTTP client to IPv4 | **5.7 s → 0.7 s** |
| 8 | Every “mm-hm” stopped the pipeline, which then answered it | **`duck_and_check`** barge-in: drop to 30% volume, transcribe the overlap, stop only for stop/question words or >0.9 s of voice | Keep-talking **0% → 50%**, yield 100% → 71% (below) |

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="reports/figures/backchannel_ab_dark.png">
  <img src="reports/figures/backchannel_ab.png" width="640" alt="A/B: keeps going through mm-hm 0% to 50%; stops when told wait 100% to 71%.">
</picture>

Every miss in the A/B sits near a threshold:
- Both missed “wait” moments **did** stop, 0.93 s after the caller started (the >0.9 s voice rule), just past the 1 s window.
- 2 of the 6 missed backchannels were long (“Huh, interesting.”) and hit the same rule.
- In the other 4, the AI kept going but its short answer ended within 1 s anyway.

Next knob: stop the moment the check hears “wait / stop / ruko”.

---

## 10 · What works well, what doesn't

| | ✅ Works well | ❌ Doesn't (yet) |
|---|---|---|
| **Pipeline** | Correct answers (43/46), tools, persona rules, Hindi/Hinglish, cheap, debuggable stage by stage, swap any part | 2.4 s reply gap; fixed silence thresholds can't tell a thinking pause from the end of a turn; backchannels need hand-made rules; STT errors (“aath sau” → 1800) poison everything downstream |
| **Moshi** | Instant replies (0.08 s); flows through backchannels; never needs end-of-turn tuning | No prompt, no tools, English only; ignored 22% of questions; reasoning 1/5; invents facts; greets first; talks over “wait”; one GPU per call |
| **Moshi RL** | Answers more questions (92%); silent in thinking pauses (100%) | Never yielded to “wait” (0/5; but see the lead-in caveat in §13); gave a medicine dose; live test: “did not understand at all” |

---

## 11 · Learnings for product managers

1. **Latency is the sum of a relay race.** In a pipeline, every stage waits for the one before. On a GPU, speech models are cheap; the **end-of-turn wait** and **LLM first token** are what remain. Spend effort there.
2. **The fastest reply isn't the most natural one.** I rated the 2.4 s pipeline *more* natural than the 0.1 s Moshi, because off-topic instant replies feel worse than slightly slow correct ones.
3. **Turn-taking is a trade-off curve, not a setting.** Shorter silence thresholds cut people off; longer ones feel slow. My backchannel fix gained on “mm-hm” and lost on “wait”. Pick your point per use case.
4. **Fix information loss upstream.** Rules after STT only see what Whisper wrote: “one, too?” defeats a digit-joining rule. A hint prompt to Whisper fixed what rules couldn't.
5. **Write the expected behaviour before you run anything.** Labelled moments + one referee for every system made the comparison honest, and found my own bugs.
6. **Measure what the user hears, not what the system logs.** The pipeline's own logs said 2.0 s; the recordings said 2.4 s (audio buffering + leading silence).
7. **Sampling settings are product settings.** Moshi's temperature changed *both* timing and content.
8. **Read the model card's fine print.** Moshi RL's authors prepend 3 s of silence; we didn't, and that may explain some of its worst behaviour.
9. **Duplex is a front end, not a brain.** Every serious live product (Gemini 4 Live, GPT-Live, MoshiRAG) puts a text LLM behind the voice. The open question is the hand-off, not the timing.
10. **Cost structure differs in kind.** The pipeline shares GPUs and pays per token (~$0.001/min); duplex rents a whole GPU per call (~$0.012/min). That's 10× before any quality gap.

---

## 12 · Which architecture for which use case

Each use case scores how much it **needs** 7 capabilities (1–5). That's product judgment, reviewed before computing: [`analysis/usecases.yaml`](analysis/usecases.yaml). Each system scores 1–5 on the same capabilities **from the measurements**, by rules in [`analysis/matrix.py`](analysis/matrix.py). Fit = weighted average.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="reports/figures/capabilities_dark.png">
  <img src="reports/figures/capabilities.png" width="760" alt="Capability scores heatmap for Pipeline, Moshi, Moshi RL, Pipeline + fix, Hybrid.">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="reports/figures/fit_heatmap_dark.png">
  <img src="reports/figures/fit_heatmap.png" width="900" alt="Fit per use case heatmap: pipeline variants score 3.7–4.5, Moshi 1.8–2.8, the what-if duplex + LLM 4.0–4.4.">
</picture>

| Use case | Best today | Deciding capability | What would change it |
|---|---|---|---|
| E-commerce order support (India) | Pipeline | tools | Duplex + LLM brain still loses unless duplex cost falls to ≤$0.005/min |
| Clinic receptionist / booking | Pipeline | tools | Duplex + LLM brain would win, narrowly |
| Bank EMI reminders / collections | Pipeline | tools | Needs duplex at ≤$0.005/min |
| Outbound lead qualification | Pipeline | cost | Needs duplex at ≤$0.01/min |
| Companion / casual chat | Pipeline | cost | **Duplex + LLM brain would win** (4.10 vs 3.79) |
| Spoken English tutor | Pipeline | Indian languages | **Duplex + LLM brain would win** |
| Mock interview practice | Pipeline | Indian languages | **Duplex + LLM brain would win** |
| IT helpdesk | Pipeline | tools | Needs duplex at ≤$0.01/min |
| Restaurant phone orders | Pipeline | tools | Needs duplex at ≤$0.01/min |
| Drive-through | Pipeline | tools | Duplex + LLM brain would win, narrowly |
| In-car assistant | Pipeline | tools | **Duplex + LLM brain would win** (4.41 vs 4.13) |
| Elderly check-in calls | Pipeline | Indian languages | Duplex + LLM brain would win, narrowly |
| Phone surveys | Pipeline | cost | Needs duplex at ≤$0.005/min |
| Game characters (NPCs) | Pipeline | cost | **Duplex + LLM brain would win** |
| Insurance claim intake | Pipeline | tools | Needs duplex at ≤$0.005/min |

*“Duplex + LLM brain” = Moshi's best measured turn-taking + the pipeline's answers/tools/Hindi, at Moshi's GPU cost. It's an optimistic what-if. Full table: [`analysis/MATRIX.md`](analysis/MATRIX.md).*

---

## 13 · Research: how could Moshi do better? And what about Gemini 4 Live / GPT-Live?

> Desk research done on 12 Dec 2026 from papers, model cards and vendor docs. Two key facts were re-checked directly on the source pages. **None of this was tested on our clips.**

### ⚠️ First, a gap in our own setup

The Moshi RL model card says the authors **prepend 3 s of silence** to the input in all their experiments, so the model can say its opening line before the caller talks ([model card](https://huggingface.co/kyutai/moshika-rl-seamless)). Our clips start after 0.5 s. This may explain “greets first in 57/57 clips” and its 0% yield, while Kyutai's paper reports interruption handling improving from 0.92 to 1.00 ([paper](https://arxiv.org/abs/2606.11167)). **Treat Moshi RL's turn-taking numbers as a lower bound.**

An independent leaderboard ([Artificial Analysis](https://artificialanalysis.ai/speech-to-speech)) scores Moshi **4.4%** on spoken reasoning and **61%** on a duplex benchmark, which matches our finding that the brain is the bottleneck.

### What it would take to make Moshi competitive (ranked by impact for effort)

| # | Fix | What it changes | Effort / cost |
|---|---|---|---|
| 1 | 3 s silence lead-in; keep temperature 0.4 | Fair turn-taking numbers; fewer early overlaps | Hours, ~$1 GPU |
| 2 | Persona prompt via NVIDIA **[PersonaPlex](https://research.nvidia.com/labs/adlr/personaplex)** (Moshi-based) | Role + voice prompt → guardrail cases | Hours; check licence |
| 3 | Knowledge via Kyutai **[MoshiRAG](https://github.com/kyutai-labs/moshi-rag)** (Moshi hands questions to a text LLM / web search) | TriviaQA **22.8% → 69.6–78.2%**, +~1 s before key content | Days; second GPU or LLM API |
| 4 | Tools: NVIDIA **[NemotronLabs VoiceChat 11B](https://huggingface.co/nvidia/NVIDIA-NemotronLabs-VoiceChat-11B)** (only open duplex model with tool calls) | Order lookups possible; pass@1 33% | Weeks; A100/H100; English only |
| 5 | Hindi: **[Human-1](https://huggingface.co/JoshTalksAI/Human-1)** by Josh Talks (Moshi on ~26k h of Hindi) | Hindi duplex, ~53% of replies judged appropriate; Hinglish undocumented | Hours to test |
| 6 | LoRA fine-tune on our own calls ([moshi-finetune](https://github.com/kyutai-labs/moshi-finetune)) | Teach “stop on wait / ruko”, our persona | Weeks; H100 (~40 GB) |
| 7 | Our own RL for yielding | Targets 0% yield directly | Very high: Kyutai used 32 H100s |
| 8 | Bigger brain with duplex behaviour (e.g. [D2](https://arxiv.org/abs/2610.17124), frozen-LLM adapters) | Reasoning + timing together | Research stage: watch, don't build |

**Bottom line:** fixes 1–3 make Moshi a better demo. Matching commercial models on reasoning, tools and Hindi needs a design that **delegates thinking to a text LLM**. Tellingly, Kyutai's own product stack, [Unmute](https://kyutai.org/unmute/), is a pipeline.

### Commercial live models (as of 12 Dec 2026)

```mermaid
flowchart LR
    subgraph L["How the new live models work"]
        direction LR
        c(["🎤 Caller"]) <--> f["Fast speech front<br/>(listens, acknowledges,<br/>handles barge-in)"]
        f <--> b["Text LLM back end<br/>reasoning · tools ·<br/>system prompt"]
    end
```

| Model | Truly full-duplex? | Tools / prompt | Hindi | First audio | $/min | Independent scores* |
|---|---|---|---|---|---|---|
| **[Gemini 4 Live](https://blog.google/innovation-and-ai/models-and-research/gemini-models/gemini-4-live-gemini-4-live-translate/)** (Google, preview since 2 Dec 2026) | Turn-based: VAD + barge-in, “proactive audio” | ✅ / ✅, tools run in the background | Listed (`hi`) | **0.39 s** (Google) | $0.005 in + $0.018 out ([pricing](https://aistudio.google.com/docs/pricing)) | reasoning 97.9%, duplex 95.6% |
| **[GPT-Live-1.1](https://openai.com/index/introducing-gpt-live-1-in-the-api/)** (OpenAI) | ✅ listens while talking, backchannels | ✅ via backend model / short prompt | Not documented | ~1.2–1.3 s | $0.05 active + backend | ~89–90%, ~95–97% |
| GPT-Realtime-2.1 (OpenAI) | Turn-based | ✅ / ✅ | Not documented | 1.21 s | $32 / $64 per 1M audio tokens | 95.8%, 95.7% |
| Nova 2.5 Sonic (Amazon) | Not claimed | ✅ / ✅ | `hi-IN`, code-switching | ~1.1 s | unverified | — |
| Eleven Realtime v1 (ElevenLabs) | Not documented | ✅ (vendor) | Unconfirmed | 0.57–0.62 s | $0.08 + tokens | 98.8%, 94.1% |
| Sarvam Voice Agents | Pipeline (inferred) | Custom tools | ✅ **11 Indian languages, code-mixed** | — | ₹3–3.5 all-in | — |
| *Ours for scale:* Pipeline / Moshi | No / yes | ✅ / ❌ | ✅ / ❌ | 2.4 s / 0.08 s heard | ~$0.001 / ~$0.012 | Moshi: 4.4%, 61% |

<sub>*Artificial Analysis leaderboard: Big Bench Audio (spoken reasoning) and a Full-Duplex-Bench subset, on their own test harness, not our clips. Vendor latencies are vendor claims.</sub>

**Could they beat both our systems?** On paper, yes, on almost every axis: near-pipeline reasoning, near-duplex timing, tools and prompts, first audio in 0.4–1.3 s. Three caveats for an Indian product:
- **Hinglish is undocumented everywhere** except Sarvam.
- They cost **20–50×** the pipeline's API cost.
- They are closed models: you can't fine-tune them, and audio leaves for the vendor's region.

---

## 14 · Future extensions

| Idea | Why | Effort |
|---|---|---|
| 🧪 **Run the 57 clips through Gemini 4 Live and GPT-Live-1.1** | Turns §13's paper comparison into measured numbers, especially Hinglish | ~$0.50 + ~$1 |
| 🔁 **Re-run Moshi RL with the 3 s lead-in** (+ 3 seeds) | Fair turn-taking numbers; triple the interruption sample | ~1 h GPU |
| 🧠 **Semantic end-of-turn** (small model on the transcript) instead of a fixed 500 ms | Attacks the pipeline's biggest latency + interruption trade-off | Days |
| ⚡ **Streaming STT + speculative LLM start** | Start Claude before end-of-turn is confirmed; cancel if the caller continues | Days |
| ✋ **Stop-word fast path** in `duck_and_check` | Recover the 71% → ~100% yield without losing backchannels | Hours |
| 🌊 **MoshiRAG / PersonaPlex arm** | Test the “duplex front + LLM back end” hybrid directly | Days + GPU |
| 🤖 **Simulated caller** (LLM + TTS with goals, interruptions, mind changes) | 20 conversations per system: task success, turns, recovery | ~$1–3 |
| ⚖️ **LLM-as-judge** calibrated on my blind ratings (Cohen's kappa) | Scale naturalness/helpfulness scoring beyond one rater | Hours |
| 🇮🇳 **Sarvam STT/TTS arm** | Better Hindi/Hinglish recognition in the pipeline | Hours + API |
| 📦 **Publish the labelled clips as an open dataset** | 57 calls with turn-taking ground truth (check every voice licence) | Hours |
| 🎬 **60–90 s side-by-side video** of the interruption scenario | Shareable summary | Hours |

---

## 15 · Run it yourself

### Prerequisites
- macOS (Apple Silicon) or Linux with an NVIDIA GPU
- [`uv`](https://docs.astral.sh/uv/) and Python 3.12 (uv installs it), `ffmpeg`, `portaudio`
- An Anthropic API key for the pipeline's LLM, **or** use the free fake LLM (`--set pipeline.llm.provider=fake`)
- Headphones for live mic mode (or use the browser front end, which has echo cancellation)

### A. Pipeline on a Mac (≈10 minutes)

```bash
git clone <this repo> && cd voice-pipeline-vs-duplex
scripts/setup.sh --models                 # env + Whisper / Kokoro / Silero downloads
cp .env.example .env                      # then add ANTHROPIC_API_KEY=...
uv run python evals/scenarios.py build    # generate the 42 synthetic test calls (Kokoro)
```

```bash
scripts/run_pipeline.sh                                         # talk to it (headphones)
scripts/run_pipeline.sh --web                                   # browser UI → http://localhost:8770
scripts/run_pipeline.sh --input data/raw/scenarios/interrupt_taj.wav   # a scripted call
scripts/run_pipeline.sh --set pipeline.llm.provider=fake        # $0, canned replies
```

Every run writes `runs/<time>_<label>/` with `input.wav`, `output.wav`, `mix.wav` (left = you, right = AI), `events.jsonl`, `latency.json` and **`timeline.html`**. To view timelines:

```bash
python3 -m http.server 8765 --directory runs    # then open http://localhost:8765/<run>/timeline.html
```

### B. Knobs worth turning (all via `--set key=value`)

| Setting | Try | What you'll see |
|---|---|---|
| `pipeline.vad.end_of_turn_silence_ms` | `300` / `500` / `800` | Faster replies vs. cutting people off |
| `pipeline.barge_in.mode` | `stop` / `duck_and_check` | Stops on every “mm-hm” vs. checks the words |
| `pipeline.barge_in.max_backchannel_ms` | `600`–`1200` | The yield ↔ backchannel trade-off |
| `pipeline.understanding.hold_unfinished_ms` | `0` / `1500` | Jumping into “the problem is…” pauses |
| `pipeline.llm.persona` | `default` / `clinic` | Guardrail behaviour |
| `pipeline.stt.model` | `small` / `large-v3-turbo` | Hindi accuracy vs. latency |
| `duplex.temp` | `0.4` / `0.8` | Moshi's timing *and* content |

### C. Moshi

```bash
scripts/run_duplex.sh bench --quant 8                            # Mac speed test (expect: not real time)
scripts/run_duplex.sh offline --input data/raw/scenarios/interrupt_taj.wav --set duplex.model=moshika-rl
scripts/run_duplex.sh live                                       # Kyutai web UI on http://localhost:8998
```

Offline runs work on a Mac (slowly) because behaviour doesn't depend on speed. Moshi uses its own env (`.venv-duplex`), created automatically. Moshi RL is gated on Hugging Face: accept its terms and set `HF_TOKEN`.

### D. The full eval on a rented GPU (what I did)

```mermaid
sequenceDiagram
    participant Mac
    participant Pod as RunPod RTX 4090
    Mac->>Pod: scripts/cloud/pod.sh setup (push code, install, ~32 GB models)
    Mac->>Pod: pod.sh run bash scripts/cloud/run_all.sh v1
    Note over Pod: Moshi → Moshi RL → pipeline,<br/>57 clips each, one at a time
    Pod-->>Mac: scripts/cloud/pod.sh pull (runs/)
    Mac->>Mac: evals/score.py runs/v1 → SCORES.md
    Mac->>Mac: scripts/build_report.sh → report.html
```

1. Create a RunPod pod: **RTX 4090 (24 GB)**, PyTorch template, ≥60 GB volume. Add your SSH public key.
2. In the pod's **environment variables** (RunPod UI, never in files), set `HF_TOKEN` and `ANTHROPIC_API_KEY`.
3. On your machine, add `POD_HOST=root@<ip>` and `POD_PORT=<port>` to `.env` (RunPod → Connect → SSH over exposed TCP).
4. Then:

```bash
scripts/cloud/pod.sh setup                               # ~30 min, once
scripts/cloud/pod.sh run bash scripts/cloud/run_all.sh v1
scripts/cloud/pod.sh pull
uv run python evals/score.py runs/v1                     # → runs/v1/SCORES.md + scores.json
scripts/cloud/pod.sh tunnel                              # optional: live pages on localhost:8770 / 8998
```

5. **Stop or terminate the pod** when done.

### E. Evals, ratings and the report

> Clip audio is git-ignored. `scenarios.py build` regenerates the 42 synthetic callers. The 15 Hindi/Hinglish clips are my own voice and are not published: record your own with `evals/record.py`, or limit a run with `--only id1,id2,…`.

```bash
uv run python evals/scenarios.py review                  # → data/labels/SCENARIOS.md (read the labels)
uv run python evals/scenarios.py build                   # → TTS clips + exact timings
uv run python evals/record.py                            # teleprompter for your own recordings (:8780)
scripts/run_eval.sh my_test --set pipeline.vad.end_of_turn_silence_ms=300   # regression-test a change (~17 min, ~$0.01)
uv run python evals/rate.py                              # blind rating page (:8781)
scripts/build_report.sh                                  # → analysis/MATRIX.md + reports/report.html
uv run python analysis/figures.py                        # → README charts + GIFs
uv run pytest                                            # offline tests, no API calls
```

---

## 16 · Repository layout

```
voice-pipeline-vs-duplex/
├── config.yaml              every setting: VAD, models, personas, barge-in mode, Moshi temperature
├── src/
│   ├── pipeline/            VAD + endpointing · Whisper · understanding rules · Claude + order tool · Kokoro · engine · web UI
│   ├── duplex/              Moshi runners (MLX on Mac, PyTorch on GPU) · live wrappers · speed bench
│   └── common/              config · events · audio · speech_turns referee · timeline viewer
├── data/
│   ├── labels/              scenarios.yaml (source of truth) · per-clip timings · SCENARIOS.md
│   ├── ratings/             blind ratings
│   └── raw/                 clip audio (git-ignored) · mock_orders.json
├── evals/                   scenarios (build/label) · record · run_batch · score · rate
├── analysis/                usecases.yaml · matrix.py · build_report.py · figures.py · MATRIX.md
├── reports/                 report.html · audio/ samples · figures/ (README charts + GIFs)
├── scripts/                 setup · run_pipeline · run_duplex · run_eval · build_report · cloud/ (pod helpers)
├── tests/                   offline unit tests
└── runs/                    every run's recordings + timelines (git-ignored)
```

---

## 17 · What it cost

| Item | Cost |
|---|---|
| Claude Haiku 5.5: all pipeline runs (57-clip batch ≈ $0.01, A/B ≈ $0.005, live + smoke runs) | **< $0.05** total |
| RunPod RTX 4090: setup, three 57-clip batches, live chats (approved ~3 h) | **≈ $1–2.70** |
| Build time (logged per step) | **~13 hours** |

---

## 18 · Limitations

- **Moshi runs had no 3 s silence lead-in** (see §13), so Moshi RL's turn-taking numbers are likely a lower bound.
- One random seed per Moshi run. Only 4–9 interruption/backchannel moments per system, so turn-taking numbers are directional.
- One pipeline configuration (500 ms end-of-turn, Haiku 5.5, Whisper small, Kokoro). Moshi at temperature 0.4.
- Blind ratings: one rater, 21 clips, not fully blind (each system has a recognisable voice). No LLM judge.
- Live sessions over a ~430 ms India ↔ EU link; the live Moshi recorder saved nothing, so live results are notes, not data. Moshi base wasn't tested live.
- The backchannel A/B ran on the Mac, not the GPU (only turn-taking compared).
- Costs are estimates; “20 pipeline calls per GPU” is not measured.
- Use-case requirement scores are my product judgment; the hybrid row is reasoned, not measured.
- Commercial live models (§13) are from docs and leaderboards, not tested here.

---

## 19 · Licences and credits

- **Moshi** weights: CC-BY 4.0 · **moshika-rl-seamless**: CC BY-NC 4.0 (its outputs in `reports/audio/` are non-commercial) · **Kokoro-82M**: Apache-2.0 · **Whisper**: MIT · **Silero VAD**: MIT
- Thanks to [Kyutai](https://kyutai.org/) for open-sourcing Moshi and Moshi RL, and to the Full-Duplex-Bench authors for the evaluation ideas.
- Built hands-on with Claude Code as a learning project: **the goal was to understand, not just to finish.**

<div align="center"><sub>Part of <a href="../README.md">ai-pm-lab</a>, hands-on AI experiments by a product manager.</sub></div>
