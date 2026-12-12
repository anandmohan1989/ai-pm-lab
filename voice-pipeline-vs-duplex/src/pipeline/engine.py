"""The cascaded voice agent: VAD → STT → LLM → TTS, with barge-in.

Threads:
  * IO thread (the caller) feeds 32 ms mic frames to `on_input` and pulls
    speaker audio with `pull`. VAD, endpointing, barge-in and playback live here.
  * Worker thread runs the slow stages (Whisper, Claude, Kokoro) for each turn.

Every stage logs a timestamp so `pipeline.latency` can show where time goes.
A "generation" (gen) is one attempt at answering; bumping `self.gen` cancels
whatever the worker is doing and makes queued audio stale.
"""
from __future__ import annotations

import queue
import threading
import time
from dataclasses import dataclass, field

import numpy as np

from common.config import resolve
from common.events import EventLog

from .llm import make_llm, split_sentences
from .stt import make_stt
from .tts import SR as OUT_SR
from .tts import make_tts
from .understand import join_order_numbers, keep_talking, unfinished_reason
from .vad import FRAME, Endpointer

IN_SR = 16000


@dataclass
class Chunk:
    gen: int
    sent_idx: int
    text: str
    audio: np.ndarray
    pos: int = 0


@dataclass
class End:
    gen: int


@dataclass
class Gen:
    turn: int
    user_text: str = ""
    lang: str = "en"
    spoken: dict = field(default_factory=dict)   # sent_idx -> text that started playing
    tool_msgs: list = field(default_factory=list)  # assistant tool_use + user tool_result pairs
    started: bool = False
    committed: bool = False


class PipelineEngine:
    def __init__(self, cfg: dict, log: EventLog):
        self.cfg = cfg
        p = cfg["pipeline"]
        self.p = p
        self.log = log
        self.vad = Endpointer(**p["vad"])
        self.barge = p["barge_in"]
        self.gen = 0
        self.turn = 0
        self.gens: dict[int, Gen] = {}
        self.history: list[dict] = []
        self._hist_lock = threading.Lock()
        self._play: list = []
        self._play_lock = threading.Lock()
        self._merge_audio: np.ndarray | None = None
        self._barged_this_speech = False
        # "duck and check" barge-in: while the user talks over the AI we lower the AI's
        # voice and decide from their words whether to keep going or stop (see on_input).
        self._duck: dict | None = None
        self._duck_n = 0
        self._jobs: queue.Queue = queue.Queue()
        self._ready = threading.Event()
        self._worker = threading.Thread(target=self._run_worker, daemon=True)

    # ---------- lifecycle ----------
    def start(self, timeout: float = 900):
        """Load models in the worker thread (MLX prefers one thread per model) and wait."""
        self._worker.start()
        if not self._ready.wait(timeout):
            raise TimeoutError("models did not load")

    def stop(self):
        self._jobs.put(None)

    # ---------- IO thread ----------
    def on_input(self, frame: np.ndarray, t: float):
        for kind, et, data in self.vad.step(frame, t):
            if kind == "speech_start":
                self._barged_this_speech = False
                self.log.log("user_speech_start", t=et)
                if self._pending_unplayed():
                    # User kept talking after a pause we mistook for end of turn:
                    # drop the half-made answer and re-transcribe everything together.
                    self.log.log("turn_merged", t=t, gen=self.gen)
                    self.gen += 1
            elif kind == "endpoint":
                audio, speech_end = data
                speech_s = len(audio) / IN_SR
                self.log.log("user_speech_end", t=speech_end)
                if self._duck is not None:
                    # They stopped talking while the AI was ducked: what did they say?
                    d = self._duck
                    if d["audio"] is None:
                        d["audio"], d["speech_end"] = audio, speech_end
                        self._jobs.put(("classify", d["id"], audio))
                        self.log.log("backchannel_check", t=t, speech_s=round(speech_s, 2))
                    else:                      # they spoke again before we decided: a real turn
                        d["audio"] = np.concatenate([d["audio"], audio]); d["speech_end"] = speech_end
                        d["decision"] = ("interrupt", "")
                    continue
                if (self._is_playing() and not self._barged_this_speech
                        and self.barge.get("ignore_short_speech_while_speaking", True)):
                    # short sound over the AI ("mm-hm") that did not trigger barge-in
                    self.log.log("backchannel_ignored", t=t, speech_s=round(speech_s, 2))
                    continue
                self._new_turn(audio, t, speech_end)

        bi = self.barge
        # barge-in: user has been talking over the AI long enough
        if (bi["enabled"] and self.vad.in_speech and not self._barged_this_speech
                and self._is_playing() and t - self.vad.speech_start_t >= bi["min_speech_ms"] / 1000):
            self._barged_this_speech = True
            if bi.get("mode", "stop") == "duck_and_check":
                self._duck_n += 1
                self._duck = {"id": self._duck_n, "audio": None, "decision": None, "speech_end": None}
                self.log.log("barge_duck", t=t, gen=self.gen, user_speech_start=round(self.vad.speech_start_t, 4))
            else:
                self._hard_barge(t, reason="speech")

        if self._duck is not None:
            d = self._duck
            # voiced time only (the VAD keeps "in speech" during its end-of-turn wait)
            if (self.vad.in_speech and d["audio"] is None and self.vad.speech_start_t is not None
                    and self.vad.last_voice_t - self.vad.speech_start_t >= bi.get("max_backchannel_ms", 900) / 1000):
                # Too long for "mm-hm": a real interruption. Stop now, answer when they finish.
                self._duck = None
                self._hard_barge(t, reason="long")
            elif d["decision"] is not None:
                kind, text = d["decision"]
                self._duck = None
                if kind == "keep":
                    self.log.log("backchannel_kept", t=t, text=text)
                else:
                    self.log.log("backchannel_rejected", t=t, text=text)
                    self._hard_barge(t, reason="words")
                    self._new_turn(d["audio"], t, d["speech_end"])

    def _hard_barge(self, t: float, reason: str):
        old = self.gen
        playing = self._is_playing()
        self.gen += 1
        with self._play_lock:
            self._play.clear()
        if playing:
            self.log.log("barge_in", t=t, gen=old, reason=reason,
                         user_speech_start=round(self.vad.speech_start_t or t, 4))
            self._commit(old, interrupted=True)

    def _new_turn(self, audio: np.ndarray, t: float, speech_end: float):
        if self._merge_audio is not None:
            audio = np.concatenate([self._merge_audio, audio])
        self._merge_audio = audio
        self.turn += 1
        self.gen += 1
        self.gens[self.gen] = Gen(turn=self.turn)
        self.log.log("endpoint", t=t, gen=self.gen, turn=self.turn, speech_end=round(speech_end, 4),
                     audio_s=round(len(audio) / IN_SR, 2))
        self._jobs.put((self.gen, audio))

    def pull(self, n: int, t: float) -> np.ndarray:
        """Return the next n speaker samples (24 kHz). `t` = time this block starts playing."""
        out = np.zeros(n, dtype=np.float32)
        filled = 0
        with self._play_lock:
            while filled < n and self._play:
                item = self._play[0]
                if item.gen != self.gen:          # stale (cancelled) audio
                    self._play.pop(0)
                    continue
                if isinstance(item, End):
                    self._play.pop(0)
                    self.log.log("ai_turn_end", t=t + filled / OUT_SR, gen=item.gen)
                    self._commit(item.gen, interrupted=False)
                    continue
                g = self.gens.get(item.gen)
                if item.pos == 0 and g is not None:
                    if not g.started:
                        g.started = True
                        self._merge_audio = None   # this turn is now answered
                        self.log.log("playback_start", t=t + filled / OUT_SR, gen=item.gen)
                    g.spoken.setdefault(item.sent_idx, item.text)
                take = min(n - filled, len(item.audio) - item.pos)
                out[filled:filled + take] = item.audio[item.pos:item.pos + take]
                item.pos += take
                filled += take
                if item.pos >= len(item.audio):
                    self._play.pop(0)
        if self._duck is not None:
            out *= self.barge.get("duck_gain", 0.3)
        return out

    def _is_playing(self) -> bool:
        g = self.gens.get(self.gen)
        return bool(g and g.started and not g.committed)

    def _pending_unplayed(self) -> bool:
        g = self.gens.get(self.gen)
        return bool(g and not g.started and not g.committed)

    def _commit(self, gen: int, interrupted: bool):
        g = self.gens.get(gen)
        if not g or g.committed or not g.user_text:
            return
        g.committed = True
        spoken = " ".join(g.spoken[k] for k in sorted(g.spoken))
        if interrupted:
            spoken = (spoken + " —").strip()
        with self._hist_lock:
            self.history += ([{"role": "user", "content": g.user_text}] + g.tool_msgs
                             + [{"role": "assistant", "content": spoken or "…"}])
        self.log.log("turn_committed", gen=gen, interrupted=interrupted, ai_text=spoken)

    # ---------- worker thread ----------
    def _run_worker(self):
        p = self.p
        self.log.log("models_loading")
        self.stt = make_stt(p["stt"])
        self.tts = make_tts(p["tts"])
        self.log.log("backends", stt=self.stt.name, tts=self.tts.name)
        self.llm = make_llm(self.cfg, resolve(p["tools"]["orders_file"]))
        self.stt.warmup()
        self.tts.warmup()
        self.log.log("models_ready")
        self._ready.set()
        while True:
            job = self._jobs.get()
            if job is None:
                return
            try:
                if job[0] == "classify":
                    self._classify(*job[1:])
                    continue
                self._respond(*job)
            except Exception as e:  # keep the agent alive; the log shows what broke
                self.log.log("worker_error", error=repr(e)[:300])

    def _classify(self, duck_id: int, audio: np.ndarray):
        """Backchannel or interruption? Runs on the worker (idle while the AI plays)."""
        d = self._duck
        if d is None or d["id"] != duck_id or d["decision"] is not None:
            return
        self.log.log("stt_start", gen=self.gen, purpose="backchannel_check")
        # Short sounds fool Whisper's language guess ("Mm-hm" -> French "Mame."): fix the
        # language and hint the usual listening noises.
        bi = self.barge
        r = self.stt.transcribe(audio, language=bi.get("check_language", "en"),
                                prompt=bi.get("check_prompt", "Mm-hm. Uh-huh. Okay. Yeah. Got it. Haan. Accha. Wait. Stop."))
        self.log.log("stt_end", gen=self.gen, text=r["text"], lang=r["language"], purpose="backchannel_check")
        if self._duck is d and d["decision"] is None:
            d["decision"] = ("keep" if keep_talking(r["text"]) else "interrupt", r["text"])

    def _respond(self, gen: int, audio: np.ndarray):
        live = lambda: gen == self.gen
        if not live():
            return
        L = self.log
        L.log("stt_start", gen=gen)
        r = self.stt.transcribe(audio)
        L.log("stt_end", gen=gen, text=r["text"], lang=r["language"])
        if not live():
            return
        if not r["text"]:
            L.log("empty_transcript", gen=gen)
            return
        u = self.p.get("understanding", {})
        n = u.get("order_digits", 4)
        if u.get("join_order_numbers"):
            fixed = join_order_numbers(r["text"], n)
            if fixed != r["text"]:
                L.log("normalized", gen=gen, before=r["text"], text=fixed)
                r["text"] = fixed
        hold_s = u.get("hold_unfinished_ms", 0) / 1000
        reason = unfinished_reason(r["text"], n) if hold_s else None
        if reason:
            # Sounds cut off: give the user extra time. If they speak again, the IO thread
            # bumps self.gen (turn_merged) and this answer is abandoned.
            L.log("turn_held", gen=gen, reason=reason, hold_ms=round(hold_s * 1000))
            deadline = time.monotonic() + hold_s
            while time.monotonic() < deadline:
                if not live():
                    return
                time.sleep(0.02)
            L.log("hold_expired", gen=gen)
        g = self.gens[gen]
        g.user_text, g.lang = r["text"], r["language"]
        with self._hist_lock:
            messages = list(self.history) + [{"role": "user", "content": r["text"]}]

        L.log("llm_request", gen=gen)
        buf, idx, first, full = "", 0, True, []
        on_event = lambda kind, **kw: L.log(kind, gen=gen, **kw)
        for delta in self.llm.stream(messages, cancelled=lambda: not live(), on_event=on_event,
                                     tool_msgs=g.tool_msgs):
            if first:
                L.log("llm_first_token", gen=gen)
                first = False
            buf += delta
            full.append(delta)
            sents, buf = split_sentences(buf)
            for s in sents:
                if not live():
                    return
                self._speak(gen, idx, s, g.lang)
                idx += 1
        if not live():
            return
        if buf.strip():
            self._speak(gen, idx, buf.strip(), g.lang)
        L.log("llm_done", gen=gen, text="".join(full).strip())
        with self._play_lock:
            if live():
                self._play.append(End(gen))

    def _speak(self, gen: int, idx: int, text: str, lang: str):
        self.log.log("tts_start", gen=gen, sent=idx, text=text)
        first = True
        for chunk in self.tts.stream(text, lang):
            if gen != self.gen:
                return
            if first:
                self.log.log("tts_first_audio", gen=gen, sent=idx, audio_s=round(len(chunk) / OUT_SR, 2))
                first = False
            with self._play_lock:
                if gen == self.gen:
                    self._play.append(Chunk(gen, idx, text, chunk))


FRAME_IN = FRAME
FRAME_OUT = FRAME * OUT_SR // IN_SR   # 768 samples = 32 ms at 24 kHz
