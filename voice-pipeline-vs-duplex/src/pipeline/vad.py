"""Silero VAD + silence-based endpointing.

The pipeline's whole idea of "the user has finished" lives here: speech is
detected per 32 ms frame, and a turn ends after `end_of_turn_silence_ms` of
silence. That single number is the main lever between cutting people off
(too short) and feeling slow (too long).
"""
from __future__ import annotations

from collections import deque

import numpy as np
import torch
from silero_vad import load_silero_vad

SR = 16000
FRAME = 512                 # Silero's native frame at 16 kHz
FRAME_S = FRAME / SR        # 0.032 s


class Endpointer:
    def __init__(self, threshold=0.5, neg_threshold=0.35, end_of_turn_silence_ms=500,
                 min_speech_ms=150, preroll_ms=300):
        torch.set_num_threads(1)
        self.model = load_silero_vad()
        self.th, self.neg_th = threshold, neg_threshold
        self.eot_s = end_of_turn_silence_ms / 1000
        self.min_speech_s = min_speech_ms / 1000
        self.preroll = deque(maxlen=max(1, int(preroll_ms / 1000 / FRAME_S)))
        self.reset()

    def reset(self):
        self.model.reset_states()
        self.in_speech = False
        self.speech_start_t: float | None = None
        self.last_voice_t: float | None = None
        self.silence_s = 0.0
        self._candidate: list[np.ndarray] = []
        self._cand_start: float | None = None
        self._buf: list[np.ndarray] = []
        self.preroll.clear()
        self.last_prob = 0.0

    def prob(self, frame: np.ndarray) -> float:
        with torch.no_grad():
            return float(self.model(torch.from_numpy(frame.astype(np.float32)), SR))

    def step(self, frame: np.ndarray, t: float) -> list[tuple[str, float, object]]:
        """Feed one 512-sample frame that *ends* at time t.

        Returns events: ("speech_start", t, None), ("endpoint", t, (audio, speech_end_t)).
        """
        p = self.last_prob = self.prob(frame)
        frame_start = t - FRAME_S
        events: list[tuple[str, float, object]] = []

        if not self.in_speech:
            if p >= self.th:
                if self._cand_start is None:
                    self._cand_start = frame_start
                self._candidate.append(frame)
                if t - self._cand_start >= self.min_speech_s:
                    self.in_speech = True
                    self.speech_start_t = self._cand_start
                    self.last_voice_t = t
                    self.silence_s = 0.0
                    self._buf = list(self.preroll) + self._candidate
                    self._candidate, self._cand_start = [], None
                    events.append(("speech_start", self.speech_start_t, None))
            else:
                self.preroll.extend(self._candidate)
                self.preroll.append(frame)
                self._candidate, self._cand_start = [], None
            return events

        # in speech
        self._buf.append(frame)
        if p >= self.neg_th:
            self.silence_s = 0.0
            self.last_voice_t = t
        else:
            self.silence_s += FRAME_S
            if self.silence_s >= self.eot_s:
                audio = np.concatenate(self._buf)
                events.append(("endpoint", t, (audio, self.last_voice_t)))
                self.in_speech = False
                self.speech_start_t = None
                self._buf = []
                self.preroll.clear()
        return events

    @property
    def pausing(self) -> bool:
        """User is mid-turn but currently silent (a pause the AI should not jump into)."""
        return self.in_speech and self.silence_s > 0
