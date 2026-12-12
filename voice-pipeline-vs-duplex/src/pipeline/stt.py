"""Speech-to-text with Whisper. Two builds of the same model:

  mlx             Apple Silicon (mlx-whisper)            -> the Mac
  faster_whisper  CTranslate2, NVIDIA GPU (or CPU)       -> the cloud GPU

    stt = make_stt(cfg["pipeline"]["stt"])   # backend: auto picks by machine
"""
from __future__ import annotations

import sys

import numpy as np

MLX_MODELS = {"small": "mlx-community/whisper-small-mlx", "medium": "mlx-community/whisper-medium-mlx",
              "large-v3-turbo": "mlx-community/whisper-large-v3-turbo"}


def _keep(no_speech_prob: float, avg_logprob: float) -> bool:
    # Whisper "hears" words in noise ("Thank you."): drop segments it thinks are silence.
    return not (no_speech_prob > 0.6 and avg_logprob < -1.0)


class MlxSTT:
    name = "mlx"

    def __init__(self, model: str, language: str | None = None, prompt: str | None = None):
        self.model = MLX_MODELS.get(model, model)
        self.language = language
        self.prompt = prompt or None   # hint text: biases Whisper's spelling (e.g. digits)

    def warmup(self):
        self.transcribe(np.zeros(16000, dtype=np.float32))

    def transcribe(self, audio16k: np.ndarray, language: str | None = None, prompt: str | None = None) -> dict:
        import mlx_whisper
        r = mlx_whisper.transcribe(audio16k.astype(np.float32), path_or_hf_repo=self.model, language=language or self.language,
                                   fp16=True, condition_on_previous_text=False, initial_prompt=prompt or self.prompt, verbose=None)
        kept = [s for s in r.get("segments", []) if _keep(s.get("no_speech_prob", 0), s.get("avg_logprob", 0))]
        return {"text": " ".join(s["text"].strip() for s in kept).strip(), "language": r.get("language") or "en"}


class FasterWhisperSTT:
    name = "faster_whisper"

    def __init__(self, model: str, language: str | None = None, prompt: str | None = None, device: str = "auto"):
        import ctranslate2
        from faster_whisper import WhisperModel
        if device == "auto":
            device = "cuda" if ctranslate2.get_cuda_device_count() > 0 else "cpu"
        self.device = device
        size = model.split("whisper-")[-1].replace("-mlx", "") if "/" in model else model
        self.model = WhisperModel(size, device=device, compute_type="float16" if device == "cuda" else "int8")
        self.language = language
        self.prompt = prompt or None

    def warmup(self):
        self.transcribe(np.zeros(16000, dtype=np.float32))

    def transcribe(self, audio16k: np.ndarray, language: str | None = None, prompt: str | None = None) -> dict:
        segs, info = self.model.transcribe(audio16k.astype(np.float32), language=language or self.language, beam_size=1,
                                           condition_on_previous_text=False, initial_prompt=prompt or self.prompt,
                                           vad_filter=False)
        kept = [s for s in segs if _keep(s.no_speech_prob, s.avg_logprob)]   # segs is lazy: this runs the model
        return {"text": " ".join(s.text.strip() for s in kept).strip(), "language": info.language or "en"}


def make_stt(c: dict):
    backend = c.get("backend", "auto")
    if backend == "auto":
        backend = "mlx" if sys.platform == "darwin" else "faster_whisper"
    cls = {"mlx": MlxSTT, "faster_whisper": FasterWhisperSTT}[backend]
    return cls(c["model"], c.get("language"), c.get("prompt"))


STT = MlxSTT   # backwards-compatible name
