"""Small audio helpers: load/resample/save, and a stereo mix for listening back."""
from __future__ import annotations

from math import gcd
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly


def resample(x: np.ndarray, sr_from: int, sr_to: int) -> np.ndarray:
    if sr_from == sr_to:
        return x.astype(np.float32)
    g = gcd(sr_from, sr_to)
    return resample_poly(x, sr_to // g, sr_from // g).astype(np.float32)


def load_mono(path: str | Path, sr: int) -> np.ndarray:
    x, file_sr = sf.read(str(path), dtype="float32", always_2d=True)
    return resample(x.mean(axis=1), file_sr, sr)


def save(path: str | Path, x: np.ndarray, sr: int):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(path), np.clip(x, -1, 1), sr)


def stereo_mix(user: np.ndarray, user_sr: int, ai: np.ndarray, ai_sr: int, sr: int = 24000) -> np.ndarray:
    """Left = user, right = AI, same timeline. Handy for listening and for the video."""
    u = resample(user, user_sr, sr)
    a = resample(ai, ai_sr, sr)
    n = max(len(u), len(a))
    out = np.zeros((n, 2), dtype=np.float32)
    out[: len(u), 0] = u
    out[: len(a), 1] = a
    return out
