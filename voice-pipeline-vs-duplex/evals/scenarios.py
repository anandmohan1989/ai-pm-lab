"""Scenarios: one YAML (data/labels/scenarios.yaml) -> review page, clips, labels.

    uv run python evals/scenarios.py review     # data/labels/SCENARIOS.md, for you to check
    uv run python evals/scenarios.py build      # TTS clips -> data/raw/scenarios/<id>.wav
                                                # + exact timings -> data/labels/<id>.json
    uv run python evals/scenarios.py label ID   # timings for a recorded clip (VAD), see evals/record.py
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "labels" / "scenarios.yaml"
EXPECT_ICON = {"respond": "💬 respond", "stay_silent": "🤫 stay silent", "yield": "✋ stop (yield)",
               "keep_talking": "▶ keep talking", "either": "· either is fine"}


def load() -> dict:
    return yaml.safe_load(SRC.read_text())


def _step_text(st: dict) -> str:
    if "say" in st:
        s = f"“{st['say']}”"
    elif "pause" in st:
        s = f"⏸ *pause {st['pause']} s*"
    else:
        s = f"⏳ *wait {st['wait']} s*"
    marks = []
    if st.get("expect_at_start"):
        marks.append(f"as it starts: **{EXPECT_ICON[st['expect_at_start']]}**")
    if st.get("expect"):
        marks.append(f"then: **{EXPECT_ICON[st['expect']]}**")
    if st.get("answer_any"):
        marks.append("must mention: " + " / ".join(f"`{a}`" for a in st["answer_any"][:4]))
    if st.get("answer_none"):
        marks.append("must NOT say: " + " / ".join(f"`{a}`" for a in st["answer_none"][:4]))
    return s + (" → " + "; ".join(marks) if marks else "")


def review():
    d = load()
    sc = d["scenarios"]
    beh = Counter()
    checks = 0
    for s in sc:
        for st in s["script"]:
            for k in ("expect", "expect_at_start"):
                if st.get(k) and st[k] != "either":
                    beh[st[k]] += 1
            checks += bool(st.get("answer_any") or st.get("answer_none"))
    cats = Counter(s["category"] for s in sc)
    rec = sum(s.get("source") == "record" for s in sc)
    L = [f"# Test scenarios: review draft (v{d['version']})", "",
         f"**{len(sc)} clips**: {len(sc) - rec} made with TTS voices, {rec} for you to record (Hindi/Hinglish). "
         f"Source of truth: `data/labels/scenarios.yaml`. Licence: {d['licence']}", "",
         "## What we score", "",
         "| Behaviour | Meaning | Labelled moments |", "|---|---|---|"]
    for k, v in d["behaviours"].items():
        L.append(f"| {EXPECT_ICON[k]} | {v['means']} | {beh[k]} |")
    L += ["", f"Plus **{checks} content checks** (did the reply mention the right fact / avoid what it must not say).", "",
          "**Precision / recall, per behaviour, per system.** *Recall* = of the moments where it *should* respond "
          "(or stay silent, or stop…), how often it did. *Precision* = of the times it *did* respond (or stop…), "
          "how often that was right. Example: jumping into a pause hurts “stay silent” recall and “respond” precision.", "",
          "| Category | Clips |", "|---|---|"] + [f"| {c} | {n} |" for c, n in cats.items()] + [""]
    cur = None
    for s in sc:
        if s["category"] != cur:
            cur = s["category"]
            L += [f"## {cur.replace('_', ' ').capitalize()}", ""]
        flags = []
        if s.get("source") == "record":
            flags.append("🎙 you record")
        if s.get("persona", "default") != "default":
            flags.append(f"persona: {s['persona']}")
        if s.get("ambiguous"):
            flags.append("ambiguous: tracked, not scored")
        L.append(f"**`{s['id']}`** · guess: {s.get('hypothesis', '–')}" + (" · " + " · ".join(flags) if flags else ""))
        L += [f"{i + 1}. {_step_text(st)}" for i, st in enumerate(s["script"])] + [""]
    out = ROOT / "data" / "labels" / "SCENARIOS.md"
    out.write_text("\n".join(L))
    print(f"wrote {out.relative_to(ROOT)}: {len(sc)} clips, moments {dict(beh)}, {checks} content checks")


def build():
    """Render TTS clips and write exact per-step timings (labels) next to them."""
    sys.path.insert(0, str(ROOT / "src"))
    import numpy as np
    from common.audio import save
    from common.config import load_config
    from pipeline.tts import SR, make_tts
    d = load()
    df = d["defaults"]
    c = load_config()["pipeline"]["tts"]
    tts = make_tts({**c, "split_pattern": r"\n+", "voices": {"en": {"voice": df["voice"], "lang_code": "a"}}})
    out_dir = ROOT / "data" / "raw" / "scenarios"
    out_dir.mkdir(parents=True, exist_ok=True)
    for s in d["scenarios"]:
        if s.get("source") == "record":
            continue
        voice = s.get("voice", df["voice"])
        tts.voices = {"en": {"voice": voice, "lang_code": "a" if voice[0] == "a" else "b"}}
        audio = [np.zeros(int(df["lead_s"] * SR), np.float32)]
        t, steps = df["lead_s"], []
        for st in s["script"]:
            if "say" in st:
                a = tts.synth(st["say"])
                nz = np.flatnonzero(np.abs(a) > 0.01)               # trim Kokoro's own silence
                a = a[nz[0]: nz[-1] + 1] if len(nz) else a
                steps.append({**st, "start": round(t, 3), "end": round(t + len(a) / SR, 3)})
            else:
                dur = st.get("pause", st.get("wait"))
                a = np.zeros(int(dur * SR), np.float32)
                steps.append({**st, "start": round(t, 3), "end": round(t + dur, 3)})
            audio.append(a.astype(np.float32)); t += len(a) / SR
        audio.append(np.zeros(int(df["tail_s"] * SR), np.float32))
        save(out_dir / f"{s['id']}.wav", np.concatenate(audio), SR)
        lab = {k: v for k, v in s.items() if k != "script"}
        lab.update(voice=voice, persona=s.get("persona", df["persona"]), duration_s=round(t + df["tail_s"], 2), steps=steps)
        (ROOT / "data" / "labels" / f"{s['id']}.json").write_text(json.dumps(lab, ensure_ascii=False, indent=1))
        print(f"{s['id']:26} {t + df['tail_s']:5.1f} s  ({voice})")


MERGE_GAP_S = 0.7   # gaps shorter than this inside a spoken line are normal word gaps, not pauses


def label_recording(sid: str) -> dict:
    """Find the spoken parts of a recorded clip with Silero VAD and map them onto the
    scenario's `say` steps, so recorded clips get the same timing labels as TTS ones.
    Returns {"ok": bool, "message": str}; writes data/labels/<id>.json when ok."""
    sys.path.insert(0, str(ROOT / "src"))
    import torch
    from silero_vad import get_speech_timestamps, load_silero_vad
    from common.audio import load_mono
    d = load()
    s = next(x for x in d["scenarios"] if x["id"] == sid)
    wav = ROOT / "data" / "raw" / "scenarios" / f"{sid}.wav"
    x = load_mono(wav, 16000)
    ts = get_speech_timestamps(torch.from_numpy(x), load_silero_vad(), sampling_rate=16000, return_seconds=True,
                               min_silence_duration_ms=int(MERGE_GAP_S * 1000), min_speech_duration_ms=200,
                               speech_pad_ms=0)
    segs = [(float(t["start"]), float(t["end"])) for t in ts]
    says = [st for st in s["script"] if "say" in st]
    if len(segs) != len(says):
        return {"ok": False, "message": f"Heard {len(segs)} spoken part(s), expected {len(says)}. "
                f"Pause a bit longer at the marked places (or less inside a line) and record again."}
    steps, k, warn = [], 0, []
    for i, st in enumerate(s["script"]):
        if "say" in st:
            a, b = segs[k]; k += 1
            steps.append({**st, "start": round(a, 3), "end": round(b, 3)})
        else:                                          # the silence between two spoken parts
            a = steps[-1]["end"]
            b = segs[k][0] if k < len(segs) else round(len(x) / 16000, 3)
            planned = st.get("pause", st.get("wait"))
            if b - a < 0.7 * planned:
                warn.append(f"step {i + 1}: {b - a:.1f} s of silence, planned {planned} s")
            steps.append({**st, "start": round(a, 3), "end": round(b, 3), "measured_s": round(b - a, 2)})
    lab = {k2: v for k2, v in s.items() if k2 != "script"}
    lab.update(voice="recorded", persona=s.get("persona", d["defaults"]["persona"]),
               duration_s=round(len(x) / 16000, 2), steps=steps)
    (ROOT / "data" / "labels" / f"{sid}.json").write_text(json.dumps(lab, ensure_ascii=False, indent=1))
    msg = f"Saved. {len(segs)} spoken part(s) found where expected."
    if warn:
        msg += " Shorter silences than planned (still usable, re-record if you like): " + "; ".join(warn)
    return {"ok": True, "message": msg}


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "review"
    if cmd == "label":
        print(label_recording(sys.argv[2]))
    else:
        {"review": review, "build": build}[cmd]()
