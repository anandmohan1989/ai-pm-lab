"""Run the pipeline agent on a WAV file (played in real time) or on the live mic.

    python -m pipeline.run --input data/raw/smoke/order.wav --label smoke
    python -m pipeline.run                       # live mic; use headphones; Ctrl-C to stop
    python -m pipeline.run --input x.wav --set pipeline.vad.end_of_turn_silence_ms=300
    python -m pipeline.run --web                 # browser front end at http://localhost:8770

Each run writes runs/<timestamp>_<label>/ with input.wav (16 kHz), output.wav
(24 kHz), mix.wav (left = user, right = AI), events.jsonl, config.yaml and latency.json.
"""
from __future__ import annotations

import argparse
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import yaml

from common.audio import load_mono, save, stereo_mix
from common.config import load_config, resolve
from common.events import EventLog

from .engine import FRAME_IN, FRAME_OUT, IN_SR, OUT_SR, PipelineEngine
from .latency import report


def new_run_dir(cfg: dict, label: str) -> Path:
    d = resolve(cfg["runs_dir"]) / f"{datetime.now():%Y%m%d-%H%M%S}_{label}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def run_file(cfg: dict, input_path: Path, out_dir: Path, tail_s: float = 6.0, max_extra_s: float = 20.0):
    log = EventLog(out_dir / "events.jsonl", echo=True)
    eng = PipelineEngine(cfg, log)
    eng.start()
    x = load_mono(input_path, IN_SR)
    x = np.concatenate([x, np.zeros(int(tail_s * IN_SR), dtype=np.float32)])
    n = len(x) // FRAME_IN
    frame_s = FRAME_IN / IN_SR

    log.t0 = time.monotonic()          # audio time 0 == session start
    log.log("session_start", input=str(input_path))
    outs = [np.zeros(FRAME_OUT, dtype=np.float32)]   # output lags input by one block
    k = 0
    while True:
        t = (k + 1) * frame_s           # this frame has fully "arrived" at time t
        delay = log.t0 + t - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        frame = x[k * FRAME_IN:(k + 1) * FRAME_IN] if k < n else np.zeros(FRAME_IN, dtype=np.float32)
        eng.on_input(frame, t)
        outs.append(eng.pull(FRAME_OUT, t))
        k += 1
        if k >= n:  # input finished: keep going while the AI is still busy, up to a limit
            busy = eng._is_playing() or eng._pending_unplayed() or not eng._jobs.empty()
            if not busy or (k - n) * frame_s > max_extra_s:
                break
    log.log("session_end")
    eng.stop()
    log.close()
    user = np.concatenate([x, np.zeros(max(0, k * FRAME_IN - len(x)), dtype=np.float32)])
    _save(out_dir, cfg, user, np.concatenate(outs))


def run_mic(cfg: dict, out_dir: Path, speakers: bool = False):
    """Live mic. With speakers=True (no headphones) the mic is muted while the AI talks,
    because without echo cancellation the AI would hear itself and stop. That also
    disables barge-in: a real product needs echo cancellation (AEC) to have both."""
    import sounddevice as sd
    if speakers:  # mic is muted while the AI talks, so "talking over it" can't be detected honestly
        cfg["pipeline"]["barge_in"]["enabled"] = False
    log = EventLog(out_dir / "events.jsonl", echo=True)
    eng = PipelineEngine(cfg, log)
    eng.start()
    ins, outs = [], []
    mode = ("SPEAKER mode: mic muted while the AI talks, so you can't interrupt it"
            if speakers else "HEADPHONE mode: talk over the AI to interrupt it")
    print(f"\nListening ({mode}). Speak naturally. Press Ctrl-C to stop and save.\n")
    last_ai_sound = -10.0
    log.t0 = time.monotonic()
    log.log("session_start", input="mic")
    try:
        with sd.InputStream(samplerate=IN_SR, channels=1, blocksize=FRAME_IN, dtype="float32") as mic, \
             sd.OutputStream(samplerate=OUT_SR, channels=1, blocksize=FRAME_OUT, dtype="float32",
                             latency="low") as spk:
            while True:
                frame, _ = mic.read(FRAME_IN)
                t = log.now()
                frame = frame[:, 0].copy()
                heard = frame
                if speakers and t - last_ai_sound < 0.4:   # AI audio (plus room echo tail)
                    heard = np.zeros_like(frame)
                eng.on_input(heard, t)
                out = eng.pull(FRAME_OUT, t)
                if np.abs(out).max() > 1e-3:
                    last_ai_sound = t
                spk.write(out.reshape(-1, 1))
                ins.append(frame)
                outs.append(out)
    except KeyboardInterrupt:
        pass
    log.log("session_end")
    eng.stop()
    log.close()
    _save(out_dir, cfg, np.concatenate(ins), np.concatenate(outs))


def _save(out_dir: Path, cfg: dict, user: np.ndarray, ai: np.ndarray):
    save(out_dir / "input.wav", user, IN_SR)
    save(out_dir / "output.wav", ai, OUT_SR)
    save(out_dir / "mix.wav", stereo_mix(user, IN_SR, ai, OUT_SR), OUT_SR)
    (out_dir / "config.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True))
    report(out_dir)
    from common.timeline import build
    print(f"\nSaved run to {out_dir}\nBehind-the-scenes view: {build(out_dir)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", help="WAV to play into the agent in real time (omit for live mic)")
    ap.add_argument("--label", default=None)
    ap.add_argument("--config", default=None)
    ap.add_argument("--speakers", action="store_true",
                    help="no headphones: mute the mic while the AI talks (disables barge-in)")
    ap.add_argument("--web", action="store_true", help="serve a browser page instead of using this machine's mic")
    ap.add_argument("--host", default="localhost")
    ap.add_argument("--port", type=int, default=8770)
    ap.add_argument("--set", action="append", default=[], metavar="key=value",
                    help="override config, e.g. pipeline.vad.end_of_turn_silence_ms=300")
    a = ap.parse_args()
    cfg = load_config(a.config, a.set)
    if a.web:
        from .web import serve
        return serve(cfg, a.host, a.port, a.label or "web")
    label = a.label or (Path(a.input).stem if a.input else "mic")
    out_dir = new_run_dir(cfg, label)
    if a.input:
        run_file(cfg, resolve(a.input), out_dir)
    else:
        run_mic(cfg, out_dir, speakers=a.speakers)


if __name__ == "__main__":
    main()
