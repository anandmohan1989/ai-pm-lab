"""Live Moshi on the GPU pod: Kyutai's PyTorch server with our temperature.

    scripts/run_duplex.sh live [--set duplex.model=moshika-rl] [--set duplex.temp=0.4]
    (from the Mac: scripts/cloud/pod.sh tunnel, then open http://localhost:8998)

moshi.server builds LMGen with the model's defaults; we wrap LMGen so our
duplex.temp wins for both text and voice (same idea as duplex/live.py on the Mac).
"""
import os
import sys

from common.config import load_config

cfg = load_config(overrides=[s for s in os.environ.get("DUPLEX_SET", "").split() if s])
dc = cfg["duplex"]
TEMP = float(dc["temp"])
REPO = dc["torch_repos"][dc.get("model", "moshika")]

import moshi.server as server  # noqa: E402

_LMGen = server.LMGen


def _patched(*a, **kw):
    kw["temp"] = kw["temp_text"] = TEMP
    return _LMGen(*a, **kw)


server.LMGen = _patched

# ---- record every live chat (Kyutai's server doesn't) -------------------------------
# Each 80 ms step: your frame goes into Mimi encode, Moshi's frame comes out of Mimi
# decode. We keep both on that model clock (frame i in <-> frame i out), like the offline
# runs, so common.speech_turns can referee live chats the same way. Network delay to the
# browser is not in these files (add the page's round trip for "as heard").
import json  # noqa: E402
import time  # noqa: E402
from datetime import datetime  # noqa: E402

import numpy as np  # noqa: E402
import yaml  # noqa: E402

from common.audio import save, stereo_mix  # noqa: E402
from common.config import PROJECT_ROOT  # noqa: E402

_Init = server.ServerState.__init__


def _init(self, *a, **kw):
    _Init(self, *a, **kw)
    self._rec = None
    enc, dec = self.mimi.encode, self.mimi.decode

    def encode(x):
        if self._rec is not None:
            self._rec["in"].append(x[0, 0].float().cpu().numpy().copy())
            self._rec["out"].append(np.zeros(x.shape[-1], np.float32))
        return enc(x)

    def decode(codes):
        y = dec(codes)
        if self._rec is not None and self._rec["out"]:
            self._rec["out"][-1] = y[0, 0].float().cpu().numpy().copy()
        return y
    self.mimi.encode, self.mimi.decode = encode, decode


server.ServerState.__init__ = _init
_send = server.ServerState.decode_and_send


async def _decode_and_send(self, tokens, ws, opus_writer):
    if self._rec is not None:
        t = tokens[0, 0, 0].item()
        if t not in (0, 3):
            self._rec["words"].append({"t": round((len(self._rec["in"]) - 1) * 0.08, 2),
                                       "piece": self.text_tokenizer.id_to_piece(t).replace("▁", " ")})
    return await _send(self, tokens, ws, opus_writer)


server.ServerState.decode_and_send = _decode_and_send
_chat = server.ServerState.handle_chat


async def _handle_chat(self, request):
    self._rec = {"in": [], "out": [], "words": [], "started": time.time()}
    try:
        return await _chat(self, request)
    finally:
        rec, self._rec = self._rec, None
        if rec and len(rec["in"]) > 25:                      # > 2 s: worth keeping
            sr = self.mimi.sample_rate
            d = PROJECT_ROOT / "runs" / f"{datetime.now():%Y%m%d-%H%M%S}_live_{dc.get('model', 'moshika')}"
            d.mkdir(parents=True, exist_ok=True)
            x, y = np.concatenate(rec["in"]), np.concatenate(rec["out"])
            save(d / "input.wav", x, sr); save(d / "output.wav", y, sr)
            save(d / "mix.wav", stereo_mix(x, sr, y, sr), sr)
            (d / "moshi_text.json").write_text(json.dumps(rec["words"], ensure_ascii=False, indent=1))
            c = {**cfg, "system": "duplex", "live": True}
            c["duplex"] = {**dc, "backend": "torch", "repo_used": REPO}
            (d / "config.yaml").write_text(yaml.safe_dump(c, sort_keys=False, allow_unicode=True))
            print(f"saved live chat: {len(x) / sr:.0f} s -> {d}", flush=True)


server.ServerState.handle_chat = _handle_chat

if __name__ == "__main__":
    print(f"Moshi live ({REPO}), temperature {TEMP}. Ctrl+C to stop.")
    sys.argv = ["moshi.server", "--hf-repo", REPO, "--host", "localhost", "--port", "8998"] + sys.argv[1:]
    server.main()
