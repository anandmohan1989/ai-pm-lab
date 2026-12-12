"""Play every scenario clip into the pipeline in real time, one after another.

    uv run python evals/run_batch.py --batch NAME [--only id1,id2] [--set key=value ...]
        -> runs/NAME/pipeline_eot<ms>/<clip>/   (+ the referee's view of each run)

Whisper and Kokoro load once and are reused for every clip (only the per-call state is
new), so the batch spends its time playing clips, not loading models. Each clip uses
its own persona from data/labels/scenarios.yaml (e.g. the clinic receptionist).
Moshi's batch is scripts/run_duplex.sh offline --batch NAME --input ...
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "evals"))

import pipeline.engine as engine_mod  # noqa: E402
import pipeline.stt as stt_mod  # noqa: E402
from common import speech_turns  # noqa: E402
from common.config import load_config  # noqa: E402
from pipeline.run import run_file  # noqa: E402
from scenarios import load  # noqa: E402


def cached(make):
    store = {}

    def get(c):
        key = repr(sorted(c.items()))
        if key not in store:
            store[key] = make(c)
        return store[key]
    return get


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", required=True)
    ap.add_argument("--only", default=None, help="comma-separated clip ids")
    ap.add_argument("--set", action="append", default=[], metavar="key=value")
    a = ap.parse_args()

    # Load models once: the engine and the referee ask for them per clip.
    engine_mod.make_stt = stt_mod.make_stt = cached(stt_mod.make_stt)
    engine_mod.make_tts = cached(engine_mod.make_tts)

    d = load()
    only = set(a.only.split(",")) if a.only else None
    clips = [s for s in d["scenarios"] if (only is None or s["id"] in only)
             and (ROOT / "data" / "raw" / "scenarios" / f"{s['id']}.wav").exists()]
    eot = load_config(overrides=a.set)["pipeline"]["vad"]["end_of_turn_silence_ms"]
    out_root = ROOT / "runs" / a.batch / f"pipeline_eot{eot}"
    t0 = time.time()
    for i, s in enumerate(clips, 1):
        persona = s.get("persona", d["defaults"]["persona"])
        cfg = load_config(overrides=a.set + [f"pipeline.llm.persona={persona}"])
        cfg["system"] = "pipeline"; cfg["scenario"] = s["id"]
        out = out_root / s["id"]
        out.mkdir(parents=True, exist_ok=True)
        print(f"\n=== [{i}/{len(clips)}] {s['id']} (persona {persona})", flush=True)
        run_file(cfg, ROOT / "data" / "raw" / "scenarios" / f"{s['id']}.wav", out)
        speech_turns.run(out)
    print(f"\nDone: {len(clips)} clips in {(time.time() - t0) / 60:.1f} min -> {out_root}")


if __name__ == "__main__":
    main()
