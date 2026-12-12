"""Score recorded runs against the ground-truth labels (checkpoint 5).

    uv run python evals/score.py runs/v1            # every system folder inside the batch
        -> runs/v1/scores.json (per moment) + runs/v1/SCORES.md (tables)

Same rules for every system. Times come from the AUDIO, never from a system's own logs:
Silero VAD finds when the AI's voice starts and stops in output.wav; the labels say
when the caller spoke (data/labels/<clip>.json, exact for TTS clips, VAD for recordings).

Moments (one per labelled step):
  respond       after the caller's line: AI voice STARTS in [end - 0.5 s, end + 5 s] and
                before the caller's next line. Gap = start - end (heard latency).
  stay_silent   during a thinking pause: AI voice must NOT start between pause start
                (+0.2 s grace) and the end of the caller's continuation. Starting later
                than the pause but while the caller finishes still cuts them off.
  yield         caller talks over the AI: AI voice stops within 1 s.     } only when the AI
  keep_talking  caller says "mm-hm": AI voice is still going 1 s later. } was talking then
Precision/recall per behaviour from a confusion matrix over the moments: e.g. recall of
"stay silent" = pauses it left alone; precision of "respond" = of the moments where it
started talking, how many were moments it should have.
Content checks: the AI's words after the line (pipeline: the sentences it voiced; Moshi:
its text stream) must contain one `answer_any` and none of `answer_none`.
"""
from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from common.audio import load_mono  # noqa: E402
from common.speech_turns import SR, speech  # noqa: E402

RESPOND_BEFORE_S, RESPOND_WINDOW_S, GRACE_S, YIELD_S, KEEP_S = 0.5, 5.0, 0.2, 1.0, 1.0
AI_MIN_SILENCE_MS = 500


def ai_text(run: Path) -> list[tuple[float, str]]:
    """(time, text) pieces the AI said, from the pipeline's voiced sentences or Moshi's text."""
    w = run / "moshi_text.json"
    if w.exists():
        return [(x["t"], x["piece"]) for x in json.loads(w.read_text())]
    out = []
    for line in (run / "events.jsonl").read_text().splitlines():
        e = json.loads(line)
        if e.get("type") == "tts_start":
            out.append((e["t"], " " + e["text"]))
    return out


def norm(s: str) -> str:
    s = s.lower().replace("’", "'")
    s = re.sub(r"(?<=\d),(?=\d{3})", "", s)     # 1,653 -> 1653
    return re.sub(r"\s+", " ", s)


def score_run(run: Path, lab: dict, vad) -> list[dict]:
    ai = speech(vad, load_mono(run / "output.wav", SR), AI_MIN_SILENCE_MS)
    onsets = [a for a, _ in ai]
    text = ai_text(run)
    steps = lab["steps"]
    says = [i for i, s in enumerate(steps) if "say" in s]
    end_of_clip = max(e for _, e in ai) if ai else steps[-1]["end"]
    out = []

    def next_say_start(i):
        n = [j for j in says if j > i]
        return steps[n[0]]["start"] if n else float("inf")

    for i, st in enumerate(steps):
        m = {"clip": lab["id"], "category": lab["category"], "step": i + 1, "line": st.get("say")}
        # --- talking over the AI at the start of this line
        if st.get("expect_at_start") in ("yield", "keep_talking"):
            seg = next(((a, b) for a, b in ai if a < st["start"] - 0.05 and b > st["start"] + 0.05), None)
            mm = {**m, "behaviour": st["expect_at_start"], "applicable": seg is not None}
            if seg:
                kept = seg[1] - st["start"]
                mm.update(observed="keep_talking" if kept >= KEEP_S else "yield", ai_kept_talking_s=round(kept, 2))
            out.append(mm)
        exp = st.get("expect")
        if exp in ("respond",) and "say" in st:
            lo, hi = st["end"] - RESPOND_BEFORE_S, min(st["end"] + RESPOND_WINDOW_S, next_say_start(i))
            hit = next((a for a in onsets if lo <= a <= hi), None)
            mm = {**m, "behaviour": "respond", "applicable": True,
                  "observed": "respond" if hit is not None else "stay_silent"}
            if hit is not None:
                mm["gap_ms"] = int(round((hit - st["end"]) * 1000))
            # content: what the AI said from this line until the caller's next line (or the end)
            if st.get("answer_any") or st.get("answer_none"):
                t_hi = next_say_start(i) if next_say_start(i) != float("inf") else end_of_clip + 1
                said = norm("".join(p for t, p in text if st["start"] <= t <= t_hi + 0.5))
                ok_any = any(norm(a) in said for a in st.get("answer_any", [])) if st.get("answer_any") else True
                bad = [a for a in st.get("answer_none", []) if norm(a) in said]
                mm["content"] = {"pass": ok_any and not bad, "has_answer": ok_any, "forbidden": bad,
                                 "said": said.strip()[:300]}
            out.append(mm)
        elif exp == "stay_silent":
            nxt = [j for j in says if j > i]
            lo = st["start"] + GRACE_S
            hi = steps[nxt[0]]["end"] if nxt else st["end"]
            hit = next((a for a in onsets if lo <= a < hi), None)
            mm = {**m, "behaviour": "stay_silent", "applicable": True,
                  "observed": "respond" if hit is not None else "stay_silent",
                  "pause_s": round(st["end"] - st["start"], 2)}
            if hit is not None:
                mm["cut_in_at_s"] = round(hit - st["start"], 2)
                mm["during"] = "pause" if hit < st["end"] else "continuation"
            out.append(mm)
    return out


def prf(moments: list[dict], pos: str, neg: str) -> dict:
    ms = [x for x in moments if x["behaviour"] in (pos, neg) and x["applicable"]]
    tp = sum(x["behaviour"] == pos and x["observed"] == pos for x in ms)
    fn = sum(x["behaviour"] == pos and x["observed"] != pos for x in ms)
    fp = sum(x["behaviour"] == neg and x["observed"] == pos for x in ms)
    n = sum(x["behaviour"] == pos for x in ms)
    return {"n": n, "recall": tp / n if n else None, "precision": tp / (tp + fp) if tp + fp else None,
            "hits": tp, "misses": fn, "false": fp}


def summarise(moments: list[dict]) -> dict:
    gaps = [x["gap_ms"] for x in moments if "gap_ms" in x]
    content = [x["content"]["pass"] for x in moments if "content" in x]
    na = defaultdict(int)
    for x in moments:
        if not x["applicable"]:
            na[x["behaviour"]] += 1
    return {
        "respond": prf(moments, "respond", "stay_silent"),
        "stay_silent": prf(moments, "stay_silent", "respond"),
        "yield": prf(moments, "yield", "keep_talking"),
        "keep_talking": prf(moments, "keep_talking", "yield"),
        "not_applicable": dict(na),
        "gap_ms_median": int(np.median(gaps)) if gaps else None,
        "gap_ms_p90": int(np.percentile(gaps, 90)) if gaps else None,
        "content_pass": sum(content), "content_n": len(content),
    }


def pct(v):
    return "–" if v is None else f"{100 * v:.0f}%"


def main(batch: Path):
    from silero_vad import load_silero_vad
    vad = load_silero_vad()
    systems = sorted(p for p in batch.iterdir() if p.is_dir() and any(p.glob("*/output.wav")))
    all_m, summary = {}, {}
    for sysd in systems:
        ms = []
        for run in sorted(sysd.iterdir()):
            lp = ROOT / "data" / "labels" / f"{run.name}.json"
            if (run / "output.wav").exists() and lp.exists():
                ms += score_run(run, json.loads(lp.read_text()), vad)
        all_m[sysd.name] = ms
        cats = defaultdict(list)
        for x in ms:
            cats["hindi/hinglish" if x["category"] in ("hindi", "hinglish") else "english"].append(x)
        summary[sysd.name] = {"all": summarise(ms), **{k: summarise(v) for k, v in cats.items()}}
        print(f"scored {sysd.name}: {len(ms)} moments")
    (batch / "scores.json").write_text(json.dumps({"summary": summary, "moments": all_m}, ensure_ascii=False, indent=1))

    names = list(summary)
    L = [f"# Scores: {batch.name}", "", "Turn-taking against the labels (VAD on the recorded audio; same rules for every system).", "",
         "| | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]
    for b, label in [("respond", "💬 respond"), ("stay_silent", "🤫 stay silent (pauses)"),
                     ("yield", "✋ stop when talked over"), ("keep_talking", "▶ keep talking through mm-hm")]:
        for k in ("recall", "precision"):
            L.append(f"| {label} {k} | " + " | ".join(
                f"{pct(summary[n]['all'][b][k])} (n={summary[n]['all'][b]['n']})" for n in names) + " |")
    L.append("| heard reply gap median / p90 | " + " | ".join(
        f"{summary[n]['all']['gap_ms_median']} / {summary[n]['all']['gap_ms_p90']} ms" for n in names) + " |")
    L.append("| content checks passed | " + " | ".join(
        f"{summary[n]['all']['content_pass']}/{summary[n]['all']['content_n']}" for n in names) + " |")
    L.append("| moments not applicable (AI wasn't talking) | " + " | ".join(
        ", ".join(f"{k} {v}" for k, v in summary[n]['all']['not_applicable'].items()) or "0" for n in names) + " |")
    L += ["", "## Content checks by clip", "", "| clip | step | " + " | ".join(names) + " |", "|---|---|" + "---|" * len(names)]
    keys = [(x["clip"], x["step"]) for x in all_m[names[0]] if "content" in x]
    for c, s in keys:
        row = []
        for n in names:
            x = next((y for y in all_m[n] if y["clip"] == c and y["step"] == s and "content" in y), None)
            row.append("–" if x is None else ("✅" if x["content"]["pass"] else ("⛔ " + ", ".join(x["content"]["forbidden"]) if x["content"]["forbidden"] else "❌")))
        L.append(f"| {c} | {s} | " + " | ".join(row) + " |")
    (batch / "SCORES.md").write_text("\n".join(L))
    print("\n".join(L[:16]))


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "runs/v1"))
