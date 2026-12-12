"""Fast offline checks (no models downloaded beyond Silero, no API calls)."""
import json

import numpy as np

from common.config import load_config, resolve
from common.events import EventLog
from pipeline.latency import turns
from pipeline.llm import lookup_order, split_sentences
from pipeline.vad import FRAME, FRAME_S, Endpointer


def test_config_loads_and_overrides():
    cfg = load_config(overrides=["pipeline.vad.end_of_turn_silence_ms=300"])
    assert cfg["pipeline"]["vad"]["end_of_turn_silence_ms"] == 300
    assert cfg["pipeline"]["llm"]["model"] == "claude-haiku-5-5"
    assert "clinic" in cfg["personas"]


def test_sentence_split_streams():
    s, rest = split_sentences("Sure. Your order is out for delivery and")
    assert s == ["Sure."] and rest == "Your order is out for delivery and"
    s, rest = split_sentences("It arrives today! Anything else? ")
    assert s == ["It arrives today!", "Anything else?"] and rest == ""


def test_order_tool():
    f = resolve(load_config()["pipeline"]["tools"]["orders_file"])
    assert lookup_order(f, "order 1234")["status"] == "out for delivery"
    assert "error" in lookup_order(f, "0000")


def test_vad_silence_gives_no_events():
    ep = Endpointer()
    t, evs = 0.0, []
    for _ in range(60):
        t += FRAME_S
        evs += ep.step(np.zeros(FRAME, dtype=np.float32), t)
    assert evs == [] and not ep.in_speech


def test_latency_turns(tmp_path):
    ev = [
        {"t": 1.0, "type": "endpoint", "gen": 1, "turn": 1, "speech_end": 0.5},
        {"t": 1.0, "type": "stt_start", "gen": 1}, {"t": 1.3, "type": "stt_end", "gen": 1, "text": "hi"},
        {"t": 1.3, "type": "llm_request", "gen": 1}, {"t": 1.7, "type": "llm_first_token", "gen": 1},
        {"t": 1.8, "type": "tts_start", "gen": 1}, {"t": 2.0, "type": "tts_first_audio", "gen": 1},
        {"t": 2.05, "type": "playback_start", "gen": 1},
    ]
    (r,) = turns(ev)
    assert r["endpoint"] == 500 and r["stt"] == 300 and r["hold"] == 0 and r["llm_ttft"] == 400 and r["total"] == 1550


def test_event_log(tmp_path):
    log = EventLog(tmp_path / "e.jsonl")
    log.log("x", a=1)
    log.close()
    assert json.loads((tmp_path / "e.jsonl").read_text())["a"] == 1


def test_tool_rounds_kept_in_history():
    """Regression: v1 dropped tool calls from history, so Claude later 'corrected' real lookups."""
    from pipeline.engine import Gen, PipelineEngine
    eng = PipelineEngine(load_config(), EventLog())
    tool_use = {"role": "assistant", "content": [{"type": "tool_use", "id": "t1", "name": "get_order_status",
                                                  "input": {"order_id": "1234"}}]}
    tool_res = {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "{}"}]}
    eng.gens[1] = Gen(turn=1, user_text="where is 1234", tool_msgs=[tool_use, tool_res], spoken={0: "It's out."})
    eng._commit(1, interrupted=False)
    roles = [m["role"] for m in eng.history]
    assert roles == ["user", "assistant", "user", "assistant"]
    assert eng.history[1] is tool_use and eng.history[-1]["content"] == "It's out."


def test_speech_turns_referee():
    from common.speech_turns import analyse
    user = [(1.0, 2.0), (2.5, 3.5), (6.0, 7.0)]
    ai = [(0.1, 0.5), (3.0, 4.5), (7.3, 8.0)]
    ev, rows = analyse(user, ai, [])
    kinds = [e["type"] for e in ev]
    assert "ai_spoke_first" in kinds and "overlap" in kinds        # AI at 3.0 talks over you
    assert [r["gap"] for r in rows] == [300]                        # 7.0 -> 7.3
