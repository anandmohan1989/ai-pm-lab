"""Per-turn latency breakdown from a run's events.jsonl.

    python -m pipeline.latency runs/<run_dir>

Stages (all in ms) for each answered turn:
  endpoint  waiting for silence to be sure the user finished (≈ the VAD threshold)
  stt       Whisper transcription
  hold      extra wait because the turn sounded unfinished (understanding.hold_unfinished_ms)
  llm_ttft  Claude time to first token
  sentence  waiting for the first full sentence
  tts       Kokoro time to first audio for that sentence
  playout   queueing until the speaker plays it
  total     end of user speech → first AI audio
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from statistics import median

STAGES = [
    ("endpoint", "user_speech_end", "endpoint"),
    ("stt", "stt_start", "stt_end"),
    ("hold", "stt_end", "llm_request"),
    ("llm_ttft", "llm_request", "llm_first_token"),
    ("sentence", "llm_first_token", "tts_start"),
    ("tts", "tts_start", "tts_first_audio"),
    ("playout", "tts_first_audio", "playback_start"),
]


def turns(events: list[dict]) -> list[dict]:
    by_gen: dict[int, dict] = {}
    for e in events:
        g = e.get("gen")
        if g is None:
            continue
        d = by_gen.setdefault(g, {"gen": g})
        if e["type"] == "endpoint":
            d["user_speech_end"] = e["speech_end"]
            d["turn"] = e["turn"]
        d.setdefault(e["type"], e["t"])        # first occurrence of each event
        if e["type"] == "stt_end":
            d["user_text"] = e.get("text", "")
        if e["type"] == "llm_done":
            d["ai_text"] = e.get("text", "")
        if e["type"] == "turn_committed" and e.get("interrupted"):
            d["ai_text"] = e.get("ai_text", "") + " [cut off]"
    rows = []
    for g, d in sorted(by_gen.items()):
        if "playback_start" not in d or "user_speech_end" not in d:
            continue
        row = {"gen": g, "turn": d.get("turn"), "start": d["user_speech_end"], "user": d.get("user_text", ""), "ai": d.get("ai_text", "")}
        for name, a, b in STAGES:
            row[name] = round((d[b] - d[a]) * 1000) if a in d and b in d else None
        row["total"] = round((d["playback_start"] - d["user_speech_end"]) * 1000)
        rows.append(row)
    return rows


def report(run_dir: Path) -> list[dict]:
    run_dir = Path(run_dir)
    events = [json.loads(line) for line in (run_dir / "events.jsonl").read_text().splitlines() if line]
    rows = turns(events)
    cols = [s[0] for s in STAGES] + ["total"]
    print("\nLatency breakdown (ms)")
    print("turn  " + "".join(f"{c:>10}" for c in cols) + "   user said")
    for r in rows:
        print(f"{r['turn']!s:>4}  " + "".join(f"{(r[c] if r[c] is not None else '-')!s:>10}" for c in cols)
              + f"   {r['user'][:50]}")
    summary = {}
    if rows:
        med = {c: median([r[c] for r in rows if r[c] is not None]) for c in cols
               if any(r[c] is not None for r in rows)}
        print("med   " + "".join(f"{round(med.get(c, 0))!s:>10}" for c in cols))
        summary = {"median_ms": med, "n_turns": len(rows)}
    counts = {}
    for e in events:
        if e["type"] in ("barge_in", "turn_merged", "backchannel_ignored", "tool_call", "worker_error", "llm_error"):
            counts[e["type"]] = counts.get(e["type"], 0) + 1
    if counts:
        print("events: " + ", ".join(f"{k}={v}" for k, v in counts.items()))
    usage = [e for e in events if e["type"] == "llm_usage"]
    if usage:
        summary["tokens"] = {"input": sum(u["input_tokens"] for u in usage),
                             "output": sum(u["output_tokens"] for u in usage)}
    (run_dir / "latency.json").write_text(json.dumps({"turns": rows, "summary": summary, "events": counts}, indent=2))
    return rows


if __name__ == "__main__":
    report(Path(sys.argv[1]))
