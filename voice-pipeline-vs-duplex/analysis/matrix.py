"""Checkpoint 8: use-case recommendation matrix.

Turns MEASURED results into a 1-5 score per capability for each system, then
weights them by each use case's requirements (analysis/usecases.yaml, which you reviewed).

    uv run python analysis/matrix.py            # -> analysis/matrix.json + analysis/MATRIX.md

Every capability score is a simple, visible rule on one measured number (see CAPABILITY_RULES).
"Hybrid" is NOT measured: it is a reasoned estimate, labelled as such everywhere.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
V1 = ROOT / "runs/v1/scores.json"            # 57 clips x 3 systems, same GPU
AB = ROOT / "runs/ab_bc/scores.json"         # backchannel fix A/B (pipeline only, Mac)
USECASES = ROOT / "analysis/usecases.yaml"

SYSTEMS = {  # key in scores.json -> display name
    "pipeline_eot500": "Pipeline",
    "moshika_s299792458": "Moshi (base)",
    "moshika-rl_s299792458": "Moshi RL",
}

# --- cost assumptions (per minute of conversation) -------------------------------
GPU_PER_HOUR = 0.69          # RTX 4090 on RunPod, mid of the $0.34-0.89/h range we saw
HAIKU_IN, HAIKU_OUT = 0.10, 0.50          # $ per million tokens (Claude Haiku 5.5)
V1_TOKENS_IN, V1_TOKENS_OUT, V1_MINUTES = 58_000, 6_000, 16.4  # whole v1 batch, pipeline
PIPELINE_SESSIONS_PER_GPU = 20   # ESTIMATE: Whisper 0.05 s/check + Kokoro 0.07 s/2.6 s speech
MOSHI_SESSIONS_PER_GPU = 1       # measured: 17.5 GB of 24 GB for one stream


def cost_per_min() -> dict:
    gpu_min = GPU_PER_HOUR / 60
    llm = (V1_TOKENS_IN * HAIKU_IN + V1_TOKENS_OUT * HAIKU_OUT) / 1e6 / V1_MINUTES
    pipe = llm + gpu_min / PIPELINE_SESSIONS_PER_GPU
    moshi = gpu_min / MOSHI_SESSIONS_PER_GPU
    return {"pipeline": pipe, "pipeline_llm_only": llm, "moshi": moshi}


def band(x: float, cuts: list[float], high_is_good: bool) -> int:
    """Map a number to 1-5 using 4 cut points."""
    if high_is_good:
        return 1 + sum(x >= c for c in cuts)
    return 1 + sum(x <= c for c in reversed(cuts))


def rate(hits: int, n: int) -> float | None:
    return None if n == 0 else hits / n


def to5(r: float | None) -> float:
    """0..1 rate -> 1..5 score."""
    return 1.0 if r is None else round(1 + 4 * r, 1)


def content_rate(moments: list[dict], cats: set[str]) -> tuple[int, int]:
    c = [m["content"]["pass"] for m in moments if "content" in m and m["category"] in cats]
    return sum(c), len(c)


CAPABILITY_RULES = {
    "latency": "median heard reply gap: <=0.5 s->5, <=1 s->4, <=1.5 s->3, <=2.5 s->2, else 1; "
               "minus 1 if it answers <85% of questions (dead air)",
    "overlap": "1 + 4 x average of yield recall (stops when told 'wait') and keep-talking recall "
               "(ignores 'mm-hm')",
    "knowledge": "1 + 4 x average of factual and multi-step reasoning answer pass rates",
    "tools": "1 + 4 x tool-task answer pass rate (order lookups from mock JSON)",
    "control": "1 + 4 x persona/guardrail pass rate (e.g. clinic receptionist gives no dose)",
    "indian_lang": "1 + 4 x Hindi + Hinglish answer pass rate",
    "cost": "$/min: <=0.002->5, <=0.005->4, <=0.01->3, <=0.03->2, else 1 (higher = cheaper)",
}


def system_scores(summary: dict, moments: list[dict], cost: float, overlap_override=None) -> dict:
    a = summary["all"]
    gap = a["gap_ms_median"] / 1000
    lat = band(gap, [0.5, 1.0, 1.5, 2.5], high_is_good=False)
    if a["respond"]["recall"] < 0.85:
        lat -= 1
    y, k = a["yield"]["recall"] or 0, a["keep_talking"]["recall"] or 0
    if overlap_override:
        y, k = overlap_override
    fact = rate(*content_rate(moments, {"factual"}))
    reas = rate(*content_rate(moments, {"reasoning"}))
    raw = {
        "gap_s": gap, "respond_recall": a["respond"]["recall"], "yield_recall": y,
        "keep_talking_recall": k, "factual": fact, "reasoning": reas,
        "tool": rate(*content_rate(moments, {"tool"})),
        "guardrail": rate(*content_rate(moments, {"guardrail"})),
        "indian": rate(*content_rate(moments, {"hindi", "hinglish"})),
        "cost_per_min": cost,
    }
    s = {
        "latency": max(1, lat),
        "overlap": to5((y + k) / 2),
        "knowledge": to5((fact + reas) / 2),
        "tools": to5(raw["tool"]),
        "control": to5(raw["guardrail"]),
        "indian_lang": to5(raw["indian"]),
        "cost": band(cost, [0.002, 0.005, 0.01, 0.03], high_is_good=False),
    }
    return {"scores": s, "raw": raw}


# Reasoned, NOT measured: a full-duplex "front" (listens and talks at the same time,
# handles backchannels) with an LLM + tools "back end" it can hand questions to
# (e.g. Kyutai MoshiRAG, or a duplex model that calls a text LLM). Why each number:
HYBRID = {
    "scores": {"latency": 4, "overlap": 4, "knowledge": 4, "tools": 4, "control": 3,
               "indian_lang": 2, "cost": 2},
    "why": {
        "latency": "front answers instantly with fillers; real answers wait for the back end (~1 s)",
        "overlap": "inherits duplex turn-taking; still needs yield training (Moshi RL scored 0% yield)",
        "knowledge": "back-end LLM does the thinking, but the duplex voice must relay it faithfully",
        "tools": "back end can call tools; hand-off timing is the hard part",
        "control": "back end follows a prompt; the front can still improvise between hand-offs",
        "indian_lang": "limited by the duplex model's languages (Moshi: English only)",
        "cost": "a duplex GPU per call plus LLM tokens",
    },
}


def fit(weights: dict, scores: dict) -> float:
    return round(sum(weights[c] * scores[c] for c in weights) / sum(weights.values()), 2)


COST_BANDS = {5: 0.002, 4: 0.005, 3: 0.01, 2: 0.03}   # score -> max $/min


def explain(uc: dict, ranked: list[tuple[str, float]], caps: dict, whatif: dict) -> dict:
    """Winner, runner-up, the capability that decides it, and what would flip it.

    'what would change it' = would a duplex model with an LLM-grade brain win here?
    (whatif = best MEASURED duplex turn-taking + pipeline answer quality + duplex GPU cost)
    """
    w = uc["scores"]
    W = sum(w.values())
    fam = lambda n: "pipeline" if n.startswith("Pipeline") else "duplex"
    best, fb = ranked[0]
    second, fs = next(kv for kv in ranked if fam(kv[0]) != fam(best))   # best of the OTHER architecture
    contrib = {c: w[c] * (caps[best][c] - caps[second][c]) for c in w}
    deciding = max(contrib, key=contrib.get)
    fw = fit(w, whatif)
    if not best.startswith("Pipeline"):
        change = f"pipeline wins if its {deciding} improves"
    elif fw > fb:
        close = " (close)" if fw - fb < 0.1 else ""
        change = f"a duplex model with an LLM-grade brain would win{close} ({fw:.2f} vs {fb:.2f})"
    else:
        need = whatif["cost"] + (fb - fw) * W / w["cost"]
        ok = [sc for sc in (3, 4, 5) if sc >= need]
        if ok:
            price = COST_BANDS[ok[0]]
            change = (f"even duplex + LLM brain loses ({fw:.2f} vs {fb:.2f}) unless duplex falls to "
                      f"<=${price}/min (~{math.ceil(cost_per_min()['moshi'] / price)} calls sharing one GPU)")
        else:
            change = f"pipeline stays: even duplex + LLM brain at any price loses ({fw:.2f} vs {fb:.2f})"
    return {"best": best, "fit": fb, "runner_up": second, "runner_up_fit": fs,
            "margin": round(fb - fs, 2), "deciding": deciding, "whatif_fit": fw,
            "what_would_change": change}


def main():
    v1 = json.loads(V1.read_text())
    cpm = cost_per_min()
    caps, raw = {}, {}
    for key, name in SYSTEMS.items():
        cost = cpm["pipeline"] if key.startswith("pipeline") else cpm["moshi"]
        r = system_scores(v1["summary"][key], v1["moments"][key], cost)
        caps[name], raw[name] = r["scores"], r["raw"]

    # Backchannel fix: same pipeline, only the barge-in rule changed -> only "overlap" moves.
    ab_note = None
    if AB.exists():
        ab = json.loads(AB.read_text())["summary"]
        d = ab.get("pipeline_duck_and_check", {}).get("all")
        st = ab.get("pipeline_stop", {}).get("all")
        if d and st:
            y, k = d["yield"]["recall"] or 0, d["keep_talking"]["recall"] or 0
            caps["Pipeline + backchannel fix"] = dict(caps["Pipeline"], overlap=to5((y + k) / 2))
            raw["Pipeline + backchannel fix"] = dict(raw["Pipeline"], yield_recall=y, keep_talking_recall=k)
            ab_note = {"stop": {"yield": st["yield"], "keep_talking": st["keep_talking"]},
                       "duck_and_check": {"yield": d["yield"], "keep_talking": d["keep_talking"]}}
    caps["Hybrid (reasoned)"] = HYBRID["scores"]

    # what-if: duplex turn-taking (best measured Moshi arm) + pipeline-grade answers + duplex cost
    duplex = [caps["Moshi (base)"], caps["Moshi RL"]]
    whatif = dict(caps["Pipeline"], latency=max(d["latency"] for d in duplex),
                  overlap=max(d["overlap"] for d in duplex), cost=caps["Moshi RL"]["cost"])

    ucs = yaml.safe_load(USECASES.read_text())["use_cases"]
    rows = []
    for uc in ucs:
        fits = {s: fit(uc["scores"], caps[s]) for s in caps}
        ranked = sorted(fits.items(), key=lambda kv: -kv[1])
        measured = [kv for kv in ranked if kv[0] != "Hybrid (reasoned)"]
        rows.append({"id": uc["id"], "name": uc["name"], "weights": uc["scores"], "why": uc["why"],
                     "fits": fits, "measured": explain(uc, measured, caps, whatif)})

    out = {"capability_rules": CAPABILITY_RULES, "cost_per_min": cpm,
           "cost_assumptions": {"gpu_per_hour": GPU_PER_HOUR,
                                "pipeline_sessions_per_gpu": PIPELINE_SESSIONS_PER_GPU,
                                "moshi_sessions_per_gpu": MOSHI_SESSIONS_PER_GPU},
           "capabilities": caps, "raw": raw, "whatif_duplex_llm": whatif, "hybrid_why": HYBRID["why"],
           "backchannel_ab": ab_note, "use_cases": rows}
    (ROOT / "analysis/matrix.json").write_text(json.dumps(out, indent=1))
    (ROOT / "analysis/MATRIX.md").write_text(markdown(out))
    print((ROOT / "analysis/MATRIX.md").read_text())


def markdown(o: dict) -> str:
    caps = o["capabilities"]
    names = list(caps)
    cols = list(CAPABILITY_RULES)
    L = ["# Use-case matrix (generated by analysis/matrix.py)", "",
         "## Capability scores (1-5, measured unless marked reasoned)", "",
         "| System | " + " | ".join(cols) + " |", "|---|" + "---|" * len(cols)]
    for n in names:
        L.append(f"| {n} | " + " | ".join(f"{caps[n][c]:g}" for c in cols) + " |")
    L += ["", "Rules:"] + [f"- **{c}**: {r}" for c, r in CAPABILITY_RULES.items()]
    c = o["cost_per_min"]
    L += ["", f"Cost/min: pipeline ≈ ${c['pipeline']:.4f} (Claude ${c['pipeline_llm_only']:.4f} + shared GPU), "
              f"Moshi ≈ ${c['moshi']:.4f} (one GPU per call at ${o['cost_assumptions']['gpu_per_hour']}/h).", ""]
    L += ["## Best architecture per use case (measured systems)", "",
          "| Use case | Best | Fit | Runner-up | Deciding capability | What would change it |",
          "|---|---|---|---|---|---|"]
    for r in o["use_cases"]:
        m = r["measured"]
        L.append(f"| {r['name']} | **{m['best']}** | {m['fit']} | {m['runner_up']} ({m['runner_up_fit']}) "
                 f"| {m['deciding']} | {m['what_would_change']} |")
    L += ["", "## Fit scores, all systems (1-5)", "",
          "| Use case | " + " | ".join(names) + " | Duplex + LLM brain (what-if) |",
          "|---|" + "---|" * (len(names) + 1)]
    for r in o["use_cases"]:
        L.append(f"| {r['name']} | " + " | ".join(f"{r['fits'][n]:.2f}" for n in names)
                 + f" | {r['measured']['whatif_fit']:.2f} |")
    wi = o["whatif_duplex_llm"]
    L += ["", "What-if = best measured duplex turn-taking (latency " + f"{wi['latency']:g}, overlap {wi['overlap']:g})"
          " + pipeline-grade answers, tools, control and Hindi + duplex GPU cost. Optimistic: nobody has shipped it yet."]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
