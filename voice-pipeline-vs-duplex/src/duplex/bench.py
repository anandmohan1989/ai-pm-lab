"""Can Moshi run in real time on this Mac? Measure it.

    .venv-duplex/bin/python -m duplex.bench --quant 8 --input data/raw/smoke/smoke_multi.wav

How Moshi works, in one loop (this is the whole "full-duplex" idea):
every 80 ms, no matter what,
  1. Mimi ENCODES the last 80 ms of your audio into 8 tokens   (your voice → numbers)
  2. the 7B model takes one STEP: it reads your tokens and writes
     one text token (its "inner monologue") + 8 audio tokens for its own voice
  3. Mimi DECODES those audio tokens into 80 ms of Moshi's voice (often silence)
There is no "has the user finished?" decision anywhere: listening and speaking
happen in the same step, 12.5 times a second. To be real time, one step must
take under 80 ms. This script runs the clip as fast as it can and times each part.
"""
from __future__ import annotations

import argparse
import json
import resource
import time
from datetime import datetime
from pathlib import Path

import mlx.core as mx
import mlx.nn as nn
import numpy as np
import rustymimi
import sentencepiece
from huggingface_hub import hf_hub_download
from moshi_mlx import models, utils

from common.audio import load_mono, save, stereo_mix
from common.config import PROJECT_ROOT, resolve

SR = 24000
FRAME = 1920            # 80 ms at 24 kHz
FRAME_MS = 80.0
REPOS = {8: "kyutai/moshika-mlx-q8", 4: "kyutai/moshika-mlx-q4"}


def peak_gpu_gb() -> float:
    for f in (getattr(mx, "get_peak_memory", None), getattr(getattr(mx, "metal", None), "get_peak_memory", None)):
        if f:
            return f() / 1e9
    return float("nan")


def load(quant: int, repo: str | None = None, weights: str | None = None, seed: int = 299792458):
    repo = repo or REPOS[quant]
    weights = weights or hf_hub_download(repo, f"model.q{quant}.safetensors")
    text_tok = sentencepiece.SentencePieceProcessor(hf_hub_download(repo, "tokenizer_spm_32k_3.model"))
    mimi = rustymimi.Tokenizer(hf_hub_download(repo, "tokenizer-e351c8d8-checkpoint125.safetensors"), num_codebooks=8)
    mx.random.seed(seed)
    model = models.Lm(models.config_v0_1())
    model.set_dtype(mx.bfloat16)
    nn.quantize(model, bits=quant, group_size=32 if quant == 4 else 64)
    model.load_weights(weights, strict=True)
    model.warmup()
    return model, text_tok, mimi


def generate(model, text_tok, mimi, pcm: np.ndarray, temp: float = 0.8, echo: bool = True):
    """Feed pcm (24 kHz mono) to Moshi 80 ms at a time, as fast as the Mac allows.

    Returns (Moshi's voice as one array aligned to the input, the words it chose with
    their step times, per-step timings). Moshi only knows "step i", never the clock,
    so this gives the same behaviour as a real-time run, just computed slower.
    """
    steps = len(pcm) // FRAME
    gen = models.LmGen(model=model, max_steps=steps + 5, text_sampler=utils.Sampler(temp=temp),
                       audio_sampler=utils.Sampler(temp=temp), check=False)
    enc_ms, lm_ms, dec_ms, out, words = [], [], [], [], []
    for i in range(steps):
        frame = pcm[i * FRAME:(i + 1) * FRAME]
        s = time.perf_counter()
        toks = mimi.encode_step(frame[None, None, :])                     # 1. your 80 ms -> 8 tokens
        toks = mx.array(toks).transpose(0, 2, 1)[:, :, :8]
        e = time.perf_counter()
        text_token = gen.step(toks[0])[0].item()                          # 2. one model step
        audio_tokens = gen.last_audio_tokens()                            #    (its voice tokens)
        l = time.perf_counter()
        if audio_tokens is not None:                                      # 3. tokens -> 80 ms of voice
            out.append(mimi.decode_step(np.array(audio_tokens[:, :, None]).astype(np.uint32))[0, 0])
        else:
            out.append(np.zeros(FRAME, np.float32))
        d = time.perf_counter()
        enc_ms.append((e - s) * 1000); lm_ms.append((l - e) * 1000); dec_ms.append((d - l) * 1000)
        if text_token not in (0, 3):                                      # 0/3 = "no word this step"
            piece = text_tok.id_to_piece(text_token).replace("▁", " ")
            words.append({"t": round(i * FRAME_MS / 1000, 2), "piece": piece})
            if echo:
                print(piece, end="", flush=True)
    if echo:
        print()
    return np.concatenate(out).astype(np.float32), words, (enc_ms, lm_ms, dec_ms)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quant", type=int, choices=[4, 8], default=8)
    ap.add_argument("--repo", default=None)
    ap.add_argument("--weights", default=None, help="local .safetensors (e.g. a converted Moshi RL)")
    ap.add_argument("--input", default="data/raw/smoke/smoke_multi.wav")
    ap.add_argument("--label", default=None)
    a = ap.parse_args()

    t0 = time.time()
    model, text_tok, mimi = load(a.quant, a.repo, a.weights)
    load_s = time.time() - t0
    print(f"loaded + warmed up in {load_s:.1f} s, GPU peak so far {peak_gpu_gb():.2f} GB")

    pcm = load_mono(resolve(a.input), SR)
    steps = len(pcm) // FRAME
    out, words, (enc_ms, lm_ms, dec_ms) = generate(model, text_tok, mimi, pcm)
    ai = out
    total = np.array(enc_ms) + np.array(lm_ms) + np.array(dec_ms)
    warm = total[10:] if len(total) > 20 else total            # skip first few steps
    res = {
        "quant": a.quant, "repo": a.repo or REPOS[a.quant], "steps": steps,
        "load_s": round(load_s, 1),
        "step_ms": {"median": round(float(np.median(warm)), 1), "p90": round(float(np.percentile(warm, 90)), 1),
                    "max": round(float(warm.max()), 1)},
        "parts_median_ms": {"mimi_encode": round(float(np.median(enc_ms)), 1),
                            "lm_step": round(float(np.median(lm_ms)), 1),
                            "mimi_decode": round(float(np.median(dec_ms)), 1)},
        "real_time_factor": round(float(np.median(warm)) / FRAME_MS, 2),   # < 1.0 = faster than real time
        "steps_over_80ms_pct": round(100 * float((warm > FRAME_MS).mean()), 1),
        "gpu_peak_gb": round(peak_gpu_gb(), 2),
        "process_peak_rss_gb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e9, 2),
    }
    label = a.label or f"moshi_q{a.quant}_bench"
    d = PROJECT_ROOT / "runs" / f"{datetime.now():%Y%m%d-%H%M%S}_{label}"
    d.mkdir(parents=True, exist_ok=True)
    save(d / "input.wav", pcm, SR); save(d / "output.wav", ai, SR)
    save(d / "mix.wav", stereo_mix(pcm, SR, ai, SR), SR)
    (d / "bench.json").write_text(json.dumps(res, indent=2))
    (d / "moshi_text.json").write_text(json.dumps(words, ensure_ascii=False, indent=1))
    print(json.dumps(res, indent=2))
    verdict = "REAL TIME ✓" if res["real_time_factor"] < 1 and res["steps_over_80ms_pct"] < 5 else "NOT real time ✗"
    print(f"\n{verdict}: a step takes {res['step_ms']['median']} ms (budget 80 ms). Saved {d}")


if __name__ == "__main__":
    main()
