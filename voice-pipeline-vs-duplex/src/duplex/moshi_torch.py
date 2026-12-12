"""Moshi on an NVIDIA GPU (Kyutai's PyTorch package `moshi`). Same 80 ms loop as
the Mac version (duplex/bench.py), different library:

    every 80 ms: Mimi encodes your 80 ms -> one model step -> Mimi decodes its 80 ms

Used by duplex/run.py on Linux. Works for base Moshi (kyutai/moshika-pytorch-bf16)
and Moshi RL (kyutai/moshika-rl-seamless): both are bf16, ~15 GB, need a 24 GB GPU.
"""
from __future__ import annotations

import time

import numpy as np
import torch
from moshi.models import LMGen, loaders
from moshi.run_inference import get_condition_tensors, seed_all

FRAME = 1920          # 80 ms at 24 kHz
FRAME_MS = 80.0


def load(repo: str, temp: float, seed: int, device: str = "cuda"):
    seed_all(seed)
    ci = loaders.CheckpointInfo.from_hf_repo(repo)
    mimi = ci.get_mimi(device=device)
    tok = ci.get_text_tokenizer()
    lm = ci.get_moshi(device=device, dtype=torch.bfloat16)
    # Start from the model's own recommended settings (Moshi RL may ship some), then set
    # our temperature for both text and voice, as on the Mac.
    kw = {**ci.lm_gen_config, "temp": temp, "temp_text": temp}
    cond = get_condition_tensors(ci.model_type, lm, batch_size=1, cfg_coef=1.0)
    gen = LMGen(lm, cfg_coef=1.0, condition_tensors=cond, **kw)
    return {"mimi": mimi, "tok": tok, "gen": gen, "device": device, "lm_gen_config": ci.lm_gen_config,
            "model_type": ci.model_type}


def peak_gpu_gb() -> float:
    return torch.cuda.max_memory_allocated() / 1e9 if torch.cuda.is_available() else float("nan")


@torch.no_grad()
def generate(m: dict, pcm: np.ndarray, echo: bool = True):
    """Same contract as duplex.bench.generate: (voice aligned to input, words, (enc, lm, dec) ms)."""
    mimi, tok, gen, dev = m["mimi"], m["tok"], m["gen"], m["device"]
    steps = len(pcm) // FRAME
    out, words, enc_ms, lm_ms, dec_ms = [], [], [], [], []
    sync = torch.cuda.synchronize if dev.startswith("cuda") else (lambda: None)
    with mimi.streaming(1), gen.streaming(1):
        for i in range(steps):
            chunk = torch.from_numpy(pcm[i * FRAME:(i + 1) * FRAME]).to(dev)[None, None]
            s = time.perf_counter()
            codes = mimi.encode(chunk)                           # 1. your 80 ms -> tokens
            sync(); e = time.perf_counter()
            tokens = gen.step(codes)                             # 2. one model step
            sync(); l = time.perf_counter()
            if tokens is None:
                out.append(np.zeros(FRAME, np.float32))
            else:
                out.append(mimi.decode(tokens[:, 1:])[0, 0].float().cpu().numpy())   # 3. its 80 ms
                t = tokens[0, 0, 0].item()
                if t not in (0, 3):
                    piece = tok.id_to_piece(t).replace("▁", " ")
                    words.append({"t": round(i * FRAME_MS / 1000, 2), "piece": piece})
                    if echo:
                        print(piece, end="", flush=True)
            sync(); d = time.perf_counter()
            enc_ms.append((e - s) * 1000); lm_ms.append((l - e) * 1000); dec_ms.append((d - l) * 1000)
    if echo:
        print()
    return np.concatenate(out).astype(np.float32), words, (enc_ms, lm_ms, dec_ms)
