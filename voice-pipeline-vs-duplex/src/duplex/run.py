"""Run Moshi offline on a scripted clip and record it like a pipeline run.
Picks the library by machine: MLX on the Mac (duplex/bench.py), PyTorch on a
Linux GPU (duplex/moshi_torch.py). `duplex.model`: moshika (base) | moshika-rl.

    scripts/run_duplex.sh offline --input data/raw/smoke/pause_in_number.wav
    scripts/run_duplex.sh offline --input ... --set duplex.temp=0.5
    scripts/run_duplex.sh offline --batch NAME --input a.wav b.wav ...   # load once, many clips
                                  -> runs/NAME/<model>_s<seed>/<clip>/

Writes runs/<time>_<label>/: input.wav, output.wav (Moshi's voice, aligned to the
input), mix.wav, moshi_text.json (the words Moshi chose, with times), bench.json,
config.yaml. Then the main env analyses both channels with the same VAD the
metrics use (common.speech_turns) and builds timeline.html.
"""
from __future__ import annotations

import argparse
import json
import os
import time
from datetime import datetime

import numpy as np
import sys

import yaml

from common.audio import load_mono, save, stereo_mix
from common.config import PROJECT_ROOT, load_config, resolve
SR, FRAME_MS = 24000, 80.0
BACKEND = "mlx" if sys.platform == "darwin" else "torch"


def load_backend(dc: dict, weights: str | None):
    """Returns (generate(pcm) -> (voice, words, timings), peak_gb(), repo)."""
    if BACKEND == "mlx":
        from duplex import bench
        if dc.get("model", "moshika") != "moshika":
            raise SystemExit("Only base Moshi has a Mac (MLX) build. Run Moshi RL on the GPU pod.")
        model, text_tok, mimi = bench.load(dc["quant"], dc["repo"], weights, dc.get("seed", 299792458))
        return (lambda pcm: bench.generate(model, text_tok, mimi, pcm, temp=dc["temp"])), bench.peak_gpu_gb, dc["repo"]
    from duplex import moshi_torch
    repo = dc["torch_repos"][dc.get("model", "moshika")]
    m = moshi_torch.load(repo, dc["temp"], dc.get("seed", 299792458))
    print(f"model defaults from its config: {m['lm_gen_config'] or 'none'}")
    return (lambda pcm: moshi_torch.generate(m, pcm)), moshi_torch.peak_gpu_gb, repo


def reseed(seed: int):
    if BACKEND == "torch":
        from moshi.run_inference import seed_all
        seed_all(seed)
    else:
        import mlx.core as mx
        mx.random.seed(seed)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, nargs="+")
    ap.add_argument("--batch", default=None, help="save under runs/<batch>/<model>_s<seed>/<clip>/")
    ap.add_argument("--label", default=None)
    ap.add_argument("--weights", default=None)
    ap.add_argument("--set", action="append", default=[], metavar="key=value")
    a = ap.parse_args()
    cfg = load_config(overrides=a.set)
    dc = cfg["duplex"]

    t0 = time.time()
    gen_fn, peak_gb, repo = load_backend(dc, a.weights)
    print(f"Moshi ({repo}, {BACKEND}) loaded in {time.time() - t0:.1f} s")

    for inp in a.input:
        print(f"\n=== {inp}")
        pcm = load_mono(resolve(inp), SR)
        pcm = np.concatenate([pcm, np.zeros(int(dc["tail_s"] * SR), np.float32)])
        reseed(dc.get("seed", 299792458))      # same seed for every clip: each clip is reproducible on its own
        t1 = time.time()
        ai, words, (enc, lm, dec) = gen_fn(pcm)
        compute_s = time.time() - t1
        pcm = pcm[: len(ai)]
        step = np.array(enc) + np.array(lm) + np.array(dec)

        stem = os.path.splitext(os.path.basename(inp))[0]
        if a.batch:
            d = PROJECT_ROOT / "runs" / a.batch / f"{dc.get('model', 'moshika')}_s{dc.get('seed', 299792458)}" / stem
        else:
            d = PROJECT_ROOT / "runs" / f"{datetime.now():%Y%m%d-%H%M%S}_{a.label or '%s_%s_%s' % (dc.get('model', 'moshika'), BACKEND, stem)}"
        d.mkdir(parents=True, exist_ok=True)
        save(d / "input.wav", pcm, SR); save(d / "output.wav", ai, SR)
        save(d / "mix.wav", stereo_mix(pcm, SR, ai, SR), SR)
        (d / "moshi_text.json").write_text(json.dumps(words, ensure_ascii=False, indent=1))
        (d / "bench.json").write_text(json.dumps({
            "audio_s": round(len(pcm) / SR, 1), "compute_s": round(compute_s, 1),
            "step_ms_median": round(float(np.median(step)), 1),
            "real_time_factor": round(float(np.median(step)) / FRAME_MS, 2),
            "gpu_peak_gb": round(peak_gb(), 2), "backend": BACKEND, "repo": repo}, indent=2))
        cfg["system"] = "duplex"; cfg["input"] = inp; cfg["duplex"]["backend"] = BACKEND
        cfg["duplex"]["repo_used"] = repo
        (d / "config.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True))
        print(f"{len(pcm) / SR:.1f} s of audio took {compute_s:.1f} s to compute (offline). Saved {d}")

        # Analysis (Silero + Whisper, main env) runs AFTER this process exits, so Moshi's ~9 GB
        # is freed first: scripts/run_duplex.sh does it. Never hold both models at once.
        print(f"RUN_DIR={d}")


if __name__ == "__main__":
    main()
