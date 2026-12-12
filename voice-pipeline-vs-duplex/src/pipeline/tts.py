"""Local text-to-speech: Kokoro-82M (24 kHz). Two builds of the same model:

  mlx    Apple Silicon (mlx-audio)          -> the Mac
  torch  PyTorch (hexgrad kokoro), CUDA/CPU -> the cloud GPU

    tts = make_tts(cfg["pipeline"]["tts"])   # backend: auto picks by machine

CLI (also used to make test clips):
    python -m pipeline.tts "Hi, where is order 1234?" data/raw/smoke/hello.wav --lead 1.0
"""
from __future__ import annotations

import argparse
import logging
import sys

import numpy as np

SR = 24000
log = logging.getLogger(__name__)


MODELS = {"kokoro-82m": {"mlx": "prince-canuma/Kokoro-82M", "torch": "hexgrad/Kokoro-82M"}}


class _Kokoro:
    """Shared logic: pick the voice for a language, fall back to English if it fails."""
    name = "?"

    def __init__(self, voices: dict, speed: float = 1.0, split_pattern: str = r"\n+"):
        self.voices = voices
        self.speed = speed
        self.split_pattern = split_pattern
        self._broken_langs: set[str] = set()

    def _voice(self, lang: str) -> dict:
        if lang in self.voices and lang not in self._broken_langs:
            return self.voices[lang]
        return self.voices["en"]

    def _generate(self, text: str, voice: str, lang_code: str):
        raise NotImplementedError

    def stream(self, text: str, lang: str = "en"):
        """Yield float32 audio chunks for `text` as soon as each is ready."""
        v = self._voice(lang)
        try:
            yield from self._generate(text, v["voice"], v["lang_code"])
        except Exception as e:  # e.g. missing Hindi G2P: fall back to English voice
            if lang == "en":
                raise
            log.warning("TTS for %s failed (%s); using English voice", lang, e)
            self._broken_langs.add(lang)
            yield from self.stream(text, "en")

    def synth(self, text: str, lang: str = "en") -> np.ndarray:
        return np.concatenate(list(self.stream(text, lang)))

    def warmup(self):
        self.synth("Hello there.")


class MlxTTS(_Kokoro):
    name = "mlx"

    def __init__(self, model: str, voices: dict, speed: float = 1.0, split_pattern: str = r"\n+"):
        super().__init__(voices, speed, split_pattern)
        from mlx_audio.tts.utils import load_model
        self.model = load_model(MODELS.get(model, {}).get("mlx", model))

    def _generate(self, text, voice, lang_code):
        for r in self.model.generate(text=text, voice=voice, speed=self.speed, lang_code=lang_code,
                                     split_pattern=self.split_pattern):
            yield np.asarray(r.audio, dtype=np.float32).reshape(-1)


class TorchTTS(_Kokoro):
    name = "torch"

    def __init__(self, model: str, voices: dict, speed: float = 1.0, split_pattern: str = r"\n+", device=None):
        super().__init__(voices, speed, split_pattern)
        import torch
        self.repo = MODELS.get(model, {}).get("torch", "hexgrad/Kokoro-82M")
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self._pipes: dict = {}

    def _pipe(self, lang_code: str):
        if lang_code not in self._pipes:
            from kokoro import KPipeline
            self._pipes[lang_code] = KPipeline(lang_code=lang_code, repo_id=self.repo, device=self.device)
        return self._pipes[lang_code]

    def _generate(self, text, voice, lang_code):
        for r in self._pipe(lang_code)(text, voice=voice, speed=self.speed, split_pattern=self.split_pattern):
            if r.audio is not None:
                yield r.audio.detach().cpu().numpy().astype(np.float32).reshape(-1)


def make_tts(c: dict):
    backend = c.get("backend", "auto")
    if backend == "auto":
        backend = "mlx" if sys.platform == "darwin" else "torch"
    cls = {"mlx": MlxTTS, "torch": TorchTTS}[backend]
    return cls(c["model"], c["voices"], c.get("speed", 1.0), c.get("split_pattern", r"\n+"))


TTS = MlxTTS   # backwards-compatible name


def main():
    from common.audio import save
    from common.config import load_config
    ap = argparse.ArgumentParser()
    ap.add_argument("text")
    ap.add_argument("out")
    ap.add_argument("--lang", default="en")
    ap.add_argument("--lead", type=float, default=0.5, help="seconds of silence before speech")
    ap.add_argument("--tail", type=float, default=0.0, help="seconds of silence after speech")
    a = ap.parse_args()
    c = load_config()["pipeline"]["tts"]
    audio = make_tts({**c, "split_pattern": r"\n+"}).synth(a.text, a.lang)
    z = lambda s: np.zeros(int(s * SR), dtype=np.float32)
    save(a.out, np.concatenate([z(a.lead), audio, z(a.tail)]), SR)
    print(f"wrote {a.out} ({len(audio)/SR:.2f}s speech)")


if __name__ == "__main__":
    main()
