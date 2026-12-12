"""Who spoke when? Turn-taking from the recorded audio alone, for ANY system.

    python -m common.speech_turns runs/<run_dir>

Runs Silero VAD on input.wav (you) and output.wav (the AI), then reads the two
tracks like a referee:
  - each time you go quiet and the AI starts talking before you do -> a "turn"
    (response gap = your last sound -> the AI's first sound)
  - the AI starts while you are mid-speech            -> "overlap" (it talked over you)
  - you start while the AI is talking                  -> did it stop (yield) or keep going?
Writes events.jsonl + turns.json and builds timeline.html. Needs no knowledge of
how the system works inside, which is why Moshi and the pipeline can be compared.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import torch
import yaml
from silero_vad import get_speech_timestamps, load_silero_vad

from common.audio import load_mono

SR = 16000
TURN_MAX_GAP_S = 5.0     # the AI starting later than this after you is not counted as an answer
MISSED_S = 2.0           # you stopped, silence > this, AI said nothing: a missed turn (metric 3)


def speech(model, x: np.ndarray, min_silence_ms: int) -> list[tuple[float, float]]:
    ts = get_speech_timestamps(torch.from_numpy(x), model, sampling_rate=SR, min_silence_duration_ms=min_silence_ms,
                               min_speech_duration_ms=150, speech_pad_ms=0, return_seconds=True)
    return [(float(t["start"]), float(t["end"])) for t in ts]


def analyse(user: list, ai: list, words: list[dict]) -> tuple[list[dict], list[dict]]:
    """Return (events, turn rows). user/ai = [(start, end)] in seconds."""
    ev: list[dict] = []
    for a, b in user:
        ev += [{"t": a, "type": "user_speech_start"}, {"t": b, "type": "user_speech_end"}]
    for a, b in ai:
        ev += [{"t": a, "type": "ai_speech_start"}, {"t": b, "type": "ai_speech_end"}]
    for w in words:
        ev.append({"t": w["t"], "type": "moshi_word", "text": w["piece"]})

    def ai_words(a, b):
        return "".join(w["piece"] for w in words if a - 0.4 <= w["t"] <= b).strip()

    if ai and (not user or ai[0][0] < user[0][0]):
        ev.append({"t": ai[0][0], "type": "ai_spoke_first", "text": ai_words(*ai[0])})
    for a0, a1 in ai:                                   # AI starts while you are talking
        for u0, u1 in user:
            if u0 < a0 < u1 - 0.05:
                ev.append({"t": a0, "type": "overlap", "text": ai_words(a0, a1)})
    for u0, u1 in user:                                 # you start while the AI is talking
        for a0, a1 in ai:
            if a0 < u0 < a1 - 0.05:
                ev.append({"t": u0, "type": "user_over_ai", "ai_kept_talking_ms": round((a1 - u0) * 1000)})

    rows, group_start = [], user[0][0] if user else 0
    for i, (u0, u1) in enumerate(user):
        nxt = user[i + 1][0] if i + 1 < len(user) else float("inf")
        reply = next(((a0, a1) for a0, a1 in ai if u1 < a0 < min(nxt, u1 + TURN_MAX_GAP_S)), None)
        ai_busy = any(a0 <= u1 <= a1 for a0, a1 in ai)
        if not reply and not ai_busy and min(nxt, u1 + TURN_MAX_GAP_S) - u1 > MISSED_S + 0.05:
            rows.append({"turn": len(rows) + 1, "start": round(u1, 2), "user_from": round(group_start, 2),
                         "user_to": round(u1, 2), "ai": "", "gap": None, "total": None, "missed": True})
            ev.append({"t": round(u1 + MISSED_S, 2), "type": "missed_turn"})
            if i + 1 < len(user):
                group_start = user[i + 1][0]
        if reply:
            gap = round((reply[0] - u1) * 1000)
            rows.append({"turn": len(rows) + 1, "start": round(u1, 2), "user_from": round(group_start, 2),
                         "user_to": round(u1, 2), "ai": ai_words(*reply), "gap": gap, "total": gap,
                         "interrupted_by_you": nxt < reply[1]})
            ev.append({"t": reply[0], "type": "ai_reply", "gap_ms": gap})
            if i + 1 < len(user):
                group_start = user[i + 1][0]
    ev.sort(key=lambda e: e["t"])
    return ev, rows


_STT = {}


def _stt(c: dict):
    """Whisper for the user side, loaded once per process (batches analyse many runs)."""
    key = json.dumps(c, sort_keys=True)
    if key not in _STT:
        from pipeline.stt import make_stt
        _STT[key] = make_stt(c)
    return _STT[key]


def run(run_dir: Path) -> Path:
    from common.timeline import build
    run_dir = Path(run_dir)
    cfg = yaml.safe_load((run_dir / "config.yaml").read_text())
    an = cfg.get("analysis", {})
    vad = load_silero_vad()
    x_user = load_mono(run_dir / "input.wav", SR)
    x_ai = load_mono(run_dir / "output.wav", SR)
    user = speech(vad, x_user, an.get("user_min_silence_ms", 200))
    ai = speech(vad, x_ai, an.get("ai_min_silence_ms", 500))
    wp = run_dir / "moshi_text.json"
    words = json.loads(wp.read_text()) if wp.exists() else []
    events, rows = analyse(user, ai, words)

    # What did you say in each turn? (Whisper, same settings as the pipeline)
    stt = _stt(cfg["pipeline"]["stt"])
    for r in rows:
        r["user"] = stt.transcribe(x_user[int(r["user_from"] * SR): int(r["user_to"] * SR) + SR // 10])["text"]

    duplex = cfg.get("system") == "duplex"
    # Pipeline runs already have their own detailed events.jsonl: keep it, write the referee's view beside it.
    with open(run_dir / ("events.jsonl" if duplex else "referee_events.jsonl"), "w") as f:
        for e in events:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    (run_dir / ("turns.json" if duplex else "referee_turns.json")).write_text(json.dumps(rows, ensure_ascii=False, indent=1))
    gaps = [r["gap"] for r in rows if r["gap"] is not None]
    n = lambda t: sum(e["type"] == t for e in events)
    summary = {"turns": len(rows), "median_gap_ms": int(np.median(gaps)) if gaps else None,
               "missed_turns": n("missed_turn"), "overlaps": n("overlap"), "you_over_ai": n("user_over_ai"), "ai_spoke_first": n("ai_spoke_first")}
    (run_dir / "turns_summary.json").write_text(json.dumps(summary, indent=2))
    for r in rows:
        print(f"turn {r['turn']:>2}  gap {str(r['gap']):>5} ms  you: {r['user'][:60]!r:62}  AI: {r['ai'][:60]!r}")
    print(summary)
    return build(run_dir) if duplex else run_dir / "turns_summary.json"


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        print(run(Path(arg)))
