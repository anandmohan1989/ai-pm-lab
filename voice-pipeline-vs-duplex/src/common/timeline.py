"""Behind-the-scenes viewer for one run: runs/<run>/timeline.html

    python -m common.timeline runs/<run_dir>

Shows, on one time axis: your voice, each stage of the system working
(VAD waiting for silence, Whisper, Claude, Kokoro), the AI's voice, and
events such as barge-in. Press play to hear the run with a moving playhead.
Works for any system that writes the shared events.jsonl + input/output wavs.
"""
from __future__ import annotations

import base64
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
import yaml

BUCKET_S = 0.02  # waveform resolution


def _envelope(path: Path) -> list[float]:
    if not path.exists():
        return []
    x, sr = sf.read(str(path), dtype="float32", always_2d=True)
    x = np.abs(x.mean(axis=1))
    n = int(sr * BUCKET_S)
    k = len(x) // n
    env = x[: k * n].reshape(k, n).max(axis=1) if k else np.zeros(0)
    peak = max(float(env.max()) if len(env) else 0.0, 1e-6)
    return [round(float(v) / peak, 3) for v in env]


def _mp3_b64(path: Path) -> str:
    if not path.exists():
        return ""
    try:
        mp3 = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(path), "-b:a", "64k", "-f", "mp3", "-"],
                             check=True, capture_output=True).stdout
        return "data:audio/mpeg;base64," + base64.b64encode(mp3).decode()
    except (OSError, subprocess.CalledProcessError):
        return ""


def _segments(events: list[dict]) -> tuple[list[dict], list[dict]]:
    segs, marks = [], []
    open_speech = None
    by_gen: dict[int, dict] = {}
    tts_open: dict[tuple, dict] = {}
    play_open: dict[int, float] = {}
    handoffs: list[dict] = []
    words: list[tuple[float, str]] = []      # Moshi's inner-monologue tokens          # moments Claude finished a sentence and passed it to Kokoro

    def seg(lane, a, b, label, kind="main", tag=""):
        if a is not None and b is not None and b >= a:
            segs.append({"lane": lane, "a": round(a, 3), "b": round(b, 3), "label": label, "kind": kind, "tag": tag})

    for e in events:
        t, ty, g = e["t"], e["type"], e.get("gen")
        d = by_gen.setdefault(g, {}) if g is not None else {}
        if ty == "user_speech_start":
            open_speech = t
        elif ty == "user_speech_end":
            seg("you", open_speech, t, "You are speaking")
            open_speech = None
        elif ty == "endpoint":
            seg("vad", e["speech_end"], t, f"Waiting {round((t - e['speech_end']) * 1000)} ms of silence to be sure you finished", tag="wait")
        elif ty in ("stt_start", "llm_request", "llm_first_token"):
            d[ty] = t
        elif ty == "stt_end":
            seg("whisper", d.get("stt_start"), t, f"Whisper heard: “{e.get('text', '')}”", tag="transcribe")
        if ty == "llm_first_token":
            seg("claude", d.get("llm_request"), t, "Claude thinking until its first word", tag="thinking")
        if ty == "llm_done":
            seg("claude", d.get("llm_first_token"), t, f"Claude writing: “{e.get('text', '')}”", kind="soft", tag="writing…")
            d["llm_done"] = t
        if ty == "tool_call":
            marks.append({"t": t, "kind": "tool", "label": f"Tool call: {e.get('name')}({json.dumps(e.get('input'))}) → {json.dumps(e.get('result'))}"})
        if ty == "tts_start":
            tts_open[(g, e.get("sent"))] = {"t": t, "text": e.get("text", "")}
            handoffs.append({"t": t, "n": e.get("sent", 0) + 1, "text": e.get("text", "")})
        if ty == "tts_first_audio":
            o = tts_open.get((g, e.get("sent")))
            if o:
                seg("kokoro", o["t"], t, f"Kokoro preparing sentence {e.get('sent', 0) + 1} (bar ends when its first audio is ready): “{o['text']}”", tag=f"s{e.get('sent', 0) + 1}")
        if ty == "playback_start":
            play_open[g] = t
        if ty in ("ai_turn_end", "barge_in") and g in play_open:
            end_label = "finished" if ty == "ai_turn_end" else "cut off by you"
            seg("ai", play_open.pop(g), t, f"AI speaking ({end_label})")
        if ty == "barge_in":
            marks.append({"t": t, "kind": "barge", "label": "Barge-in: you talked over the AI for 250 ms, so it stopped"})
        if ty == "turn_merged":
            marks.append({"t": t, "kind": "merge", "label": "You kept talking before the AI replied: answer cancelled, your words joined up"})
        if ty == "normalized":
            marks.append({"t": t, "kind": "normalized", "label": f"Number fixed: “{e.get('before')}” → “{e.get('text')}”"})
        if ty == "turn_held":
            marks.append({"t": t, "kind": "held", "label": f"Sounds unfinished ({e.get('reason')}): waiting up to {e.get('hold_ms')} ms more"})
        # --- full-duplex runs (common.speech_turns) ---
        if ty == "ai_speech_start":
            play_open["ai"] = t
        if ty == "ai_speech_end" and "ai" in play_open:
            seg("ai", play_open.pop("ai"), t, "AI speaking")
        if ty == "moshi_word":
            words.append((t, e.get("text", "")))
        if ty == "overlap":
            marks.append({"t": t, "kind": "overlap", "label": f"Moshi started talking while you were still speaking: “{e.get('text', '')[:80]}”"})
        if ty == "user_over_ai":
            ms = e.get("ai_kept_talking_ms", 0)
            how = f"it stopped within {ms} ms" if ms < 600 else f"it kept talking for {ms / 1000:.1f} s more"
            marks.append({"t": t, "kind": "barge", "label": f"You started talking while Moshi was speaking: {how}"})
        if ty == "missed_turn":
            marks.append({"t": t, "kind": "missed", "label": "Missed turn: you stopped talking 2 s ago and the AI still said nothing"})
        if ty == "ai_spoke_first":
            marks.append({"t": t, "kind": "first", "label": f"Moshi spoke before you said anything: “{e.get('text', '')[:80]}”"})
        if ty == "backchannel_ignored":
            marks.append({"t": t, "kind": "backchannel", "label": f"Short sound while AI talked ({e.get('speech_s')} s) treated as “mm-hm”: ignored"})
    for i, (t, w) in enumerate(words):    # each word lasts until the next one (max 0.4 s)
        nxt = words[i + 1][0] if i + 1 < len(words) else t + 0.4
        seg("text", t, min(nxt, t + 0.4), f"Moshi's inner text: “{w.strip()}”", tag=w.strip())
    return segs, marks, handoffs


def build(run_dir: Path) -> Path:
    from pipeline.latency import turns  # shared turn table
    run_dir = Path(run_dir)
    events = [json.loads(line) for line in (run_dir / "events.jsonl").read_text().splitlines() if line]
    cfg = yaml.safe_load((run_dir / "config.yaml").read_text()) if (run_dir / "config.yaml").exists() else {}
    p = cfg.get("pipeline", {})
    segs, marks, handoffs = _segments(events)
    end = max([e["t"] for e in events] + [0])
    system = cfg.get("system", "pipeline")
    data = {
        "system": system,
        "run": run_dir.name,
        "duration": end,
        "bucket": BUCKET_S,
        "user_env": _envelope(run_dir / "input.wav"),
        "ai_env": _envelope(run_dir / "output.wav"),
        "segments": segs,
        "marks": marks,
        "handoffs": handoffs,
        "turns": json.loads((run_dir / "turns.json").read_text()) if system == "duplex" else turns(events),
        "config": {
            "End-of-turn silence": f"{p.get('vad', {}).get('end_of_turn_silence_ms', '?')} ms",
            "Speech-to-text": p.get("stt", {}).get("model", "?"),
            "LLM": (p.get("llm", {}).get("model", "?") if p.get("llm", {}).get("provider") != "fake"
                    else "fake (free test stand-in)"),
            "Text-to-speech": p.get("tts", {}).get("model", "?"),
        },
    }
    if system == "duplex":
        dc = cfg.get("duplex", {})
        b = json.loads((run_dir / "bench.json").read_text()) if (run_dir / "bench.json").exists() else {}
        data["config"] = {"Model": dc.get("repo_used", dc.get("repo", "?")),
                          "Weights": "bf16 (GPU)" if dc.get("backend") == "torch" else f"{dc.get('quant', '?')}-bit (Mac)",
                          "Temperature": dc.get("temp", "?"),
                          "Computed": f"offline: {b.get('audio_s', '?')} s of audio took {b.get('compute_s', '?')} s "
                                      f"({b.get('step_ms_median', '?')} ms per 80 ms step)"}
        data["duration"] = max(end, b.get("audio_s", 0))
    html = (TEMPLATE.replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
            .replace("__AUDIO__", _mp3_b64(run_dir / "mix.wav")))
    out = run_dir / "timeline.html"
    out.write_text(html)
    return out


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Behind the scenes: voice pipeline run</title>
<style>
.viz-root{color-scheme:light;
 --surface-1:#ffffff;--surface-2:#f6f6f4;--grid:#e6e6e3;--text-primary:#191919;--text-secondary:#666666;
 --s1:#257de0;--s2:#f47230;--s3:#00b894;--s4:#f2a600;--s5:#ee7fac;--you:#8a8a86;
 --critical:#dc3c3d;--serious:#f18a59;--good:#0aac23}
@media (prefers-color-scheme:dark){:root:where(:not([data-theme="light"])) .viz-root{color-scheme:dark;
 --surface-1:#191919;--surface-2:#222222;--grid:#333333;--text-primary:#efefef;--text-secondary:#9c9c9c;
 --s1:#338ced;--s2:#e76624;--s3:#00a888;--s4:#d28e05;--s5:#e24d8b;--you:#8d8d8d}}
*{box-sizing:border-box}
body{margin:0;font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
.viz-root{background:var(--surface-1);color:var(--text-primary);min-height:100vh;padding:24px clamp(12px,3vw,40px) 60px}
h1{font-size:22px;margin:0 0 4px}h2{font-size:17px;margin:32px 0 8px}
.sub{color:var(--text-secondary);margin:0 0 18px}
.flow{display:flex;flex-wrap:wrap;align-items:stretch;gap:6px;margin:8px 0 6px}
.box{border:1px solid var(--grid);border-radius:10px;padding:8px 10px;background:var(--surface-2);min-width:120px;flex:1}
.box b{display:block;font-size:14px}.box span{font-size:12.5px;color:var(--text-secondary)}
.box .sw{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:6px;vertical-align:-1px}
.arrow{align-self:center;color:var(--text-secondary);font-size:18px}
.note{font-size:13.5px;color:var(--text-secondary);max-width:900px}
.cfg{display:flex;flex-wrap:wrap;gap:6px 18px;font-size:13px;color:var(--text-secondary);margin:6px 0 0}
.cfg b{color:var(--text-primary);font-weight:600}
.controls{display:flex;flex-wrap:wrap;align-items:center;gap:12px;margin:10px 0}
button{font:inherit;border:1px solid var(--grid);background:var(--surface-2);color:var(--text-primary);border-radius:8px;padding:6px 14px;cursor:pointer}
button:hover{border-color:var(--text-secondary)}
.time{font-variant-numeric:tabular-nums;color:var(--text-secondary);font-size:13px}
.scroller{overflow-x:auto;border:1px solid var(--grid);border-radius:10px;position:relative}
svg text{font-size:11px;fill:var(--text-secondary)}
.lane-label{font-size:12px;fill:var(--text-primary);font-weight:600}
.lane-sub{font-size:10.5px}
.seg{cursor:pointer}.seg:hover{stroke:var(--text-primary);stroke-width:1.5}
#tip{position:fixed;pointer-events:none;background:var(--surface-1);color:var(--text-primary);border:1px solid var(--grid);
 border-radius:8px;padding:8px 10px;font-size:12.5px;max-width:360px;box-shadow:0 4px 16px rgba(0,0,0,.15);display:none;z-index:9}
#tip .k{color:var(--text-secondary)}
.legend{display:flex;flex-wrap:wrap;gap:4px 16px;font-size:12.5px;color:var(--text-secondary);margin:6px 0 10px}
.legend i{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:6px;vertical-align:-2px}
.turn{display:grid;grid-template-columns:62px 1fr;gap:4px 12px;padding:10px 0;border-top:1px solid var(--grid);cursor:pointer}
.turn:hover{background:var(--surface-2)}
.turn .n{font-weight:600}.turn .said{font-size:13.5px}.turn .said .k{color:var(--text-secondary)}
.bar{display:flex;gap:2px;height:22px;align-items:stretch;margin-top:4px}
.bar div{border-radius:4px;min-width:2px;font-size:11px;color:#fff;display:flex;align-items:center;justify-content:center;overflow:hidden;white-space:nowrap}
.bar .tot{background:none;color:var(--text-primary);font-weight:600;font-size:12.5px;padding-left:6px;min-width:60px;justify-content:flex-start}
table{border-collapse:collapse;font-size:13px;margin-top:8px}td,th{border-bottom:1px solid var(--grid);padding:4px 10px;text-align:right}
th:first-child,td:first-child{text-align:left}
details summary{cursor:pointer;color:var(--text-secondary);font-size:13px;margin-top:10px}
</style></head>
<body><div class="viz-root">
<h1>Behind the scenes of one conversation</h1>
<p class="sub" id="runname"></p>

<div class="flow" id="flow"></div>
<p class="note" id="note">The pipeline is a relay race. Each runner waits for the one before it, so the delay you feel after you stop talking is the
sum of the coloured boxes. One overlap hides some of the wait: Kokoro does <b>not</b> wait for Claude to finish. Each time
Claude completes a sentence (○ on the timeline), it is handed to Kokoro straight away while Claude keeps writing the next one.
A full-duplex model (Moshi, next checkpoint) has no relay: one model hears and speaks at the same time.</p>
<div class="cfg" id="cfg"></div>

<h2>Timeline</h2>
<div class="controls">
 <button id="play">▶ Play</button><span class="time" id="clock">0.0 s</span>
 <label class="time">Zoom <input id="zoom" type="range" min="20" max="160" value="60"></label>
 <span class="time">Left ear = you, right ear = AI. Click the timeline to jump; hover a bar for details.</span>
</div>
<div class="scroller" id="scroller"><svg id="svg"></svg></div>
<audio id="audio" preload="auto" src="__AUDIO__"></audio>

<h2>Where the time went, turn by turn</h2>
<p class="note">From the moment you stopped talking to the AI's first sound. Click a turn to hear it.</p>
<div class="legend" id="legend"></div>
<div id="turns"></div>
<details><summary>Show the numbers as a table</summary><div id="table"></div></details>
<div id="tip"></div>
</div>
<script>
const D = __DATA__;
const DUPLEX = D.system === "duplex";
const LANES = DUPLEX ? [
 {id:"you", name:"You", sub:"your voice", color:"var(--you)", env:"user_env"},
 {id:"text", name:"Moshi's text", sub:"words it plans to say", color:"var(--s3)"},
 {id:"ai", name:"Moshi", sub:"what you hear", color:"var(--s5)", env:"ai_env"},
] : [
 {id:"you", name:"You", sub:"your voice", color:"var(--you)", env:"user_env"},
 {id:"vad", name:"1 · VAD", sub:"has the user finished?", color:"var(--s1)"},
 {id:"whisper", name:"2 · Whisper", sub:"speech → text", color:"var(--s2)"},
 {id:"claude", name:"3 · Claude", sub:"writes the reply", color:"var(--s3)"},
 {id:"kokoro", name:"4 · Kokoro", sub:"text → speech", color:"var(--s4)"},
 {id:"ai", name:"AI", sub:"what you hear", color:"var(--s5)", env:"ai_env"},
];
const STAGES = DUPLEX ? [
 {k:"gap", name:"Silence between your last sound and Moshi's first sound", color:"var(--s3)"},
] : [
 {k:"endpoint", name:"Waiting for silence (VAD)", color:"var(--s1)"},
 {k:"stt", name:"Whisper transcribing", color:"var(--s2)"},
 {k:"hold", name:"Extra wait (sounded unfinished)", color:"var(--s1)", soft:true},
 {k:"llm_ttft", name:"Claude's first word", color:"var(--s3)"},
 {k:"sentence", name:"Finishing first sentence", color:"var(--s3)", soft:true},
 {k:"tts", name:"Kokoro first audio", color:"var(--s4)"},
 {k:"playout", name:"Queue to speaker", color:"var(--you)"},
];
const $ = id => document.getElementById(id);
$("runname").textContent = "Run " + D.run + " · " + D.duration.toFixed(1) + " s";
$("cfg").innerHTML = Object.entries(D.config).map(([k,v]) => `<span>${k}: <b>${v}</b></span>`).join("");
if (DUPLEX) {
 $("flow").innerHTML = [
  `<div class="box"><b>🎤 You speak</b><span>every 80 ms, always</span></div>`,
  `<div class="box"><b>Mimi encodes</b><span>80 ms of you → 8 tokens</span></div>`,
  `<div class="box"><b><i class="sw" style="background:var(--s3)"></i>Moshi 7B: one step</b><span>reads your tokens, writes 1 text token + 8 voice tokens</span></div>`,
  `<div class="box"><b>Mimi decodes</b><span>8 tokens → 80 ms of Moshi's voice (often silence)</span></div>`,
  `<div class="box"><b>🔊 Moshi speaks</b><span>no turn rules: it decides every step</span></div>`
 ].join('<div class="arrow">→</div>');
 $("note").innerHTML = `There is no relay and no "has the user finished?" rule. 12.5 times a second Moshi hears 80 ms of you and
 produces 80 ms of itself, so listening and speaking happen together. The green lane is its <b>inner text</b>, the words it
 plans; its voice follows a moment later. Everything below was measured from the two recordings alone (VAD on your track and on Moshi's),
 the same way for both systems. This run was computed offline (slower than real time on this Mac), but Moshi's behaviour is the same:
 it lives in 80 ms steps, not clock time.`;
} else
$("flow").innerHTML = [
 `<div class="box"><b>🎤 You speak</b><span>microphone, 32 ms slices</span></div>`,
 ...LANES.slice(1,5).map(l => `<div class="box"><b><i class="sw" style="background:${l.color}"></i>${l.name}</b><span>${l.sub}</span></div>`),
 `<div class="box"><b>🔊 AI speaks</b><span>barge-in: talk over it and it stops</span></div>`
].join('<div class="arrow">→</div>');

// ---------- timeline ----------
const LABEL_W = 128, LANE_H = 34, ENV_H = 46, TOP = 22, PAD = 8;
const svg = $("svg"), scroller = $("scroller"), tip = $("tip"), audio = $("audio");
let pps = 60;  // pixels per second
const laneY = []; { let y = TOP; for (const l of LANES) { laneY.push(y); y += (l.env ? ENV_H : LANE_H) + PAD; } }
const H = laneY[laneY.length-1] + ENV_H + 10;
const NS = "http://www.w3.org/2000/svg";
const el = (tag, attrs, parent) => { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); (parent||svg).appendChild(e); return e; };
const x = t => LABEL_W + t * pps;
let playhead;

function draw() {
  const W = Math.ceil(x(D.duration) + 30);
  svg.setAttribute("width", W); svg.setAttribute("height", H); svg.innerHTML = "";
  // grid + axis
  const step = pps >= 50 ? 1 : 2, lab = pps >= 50 ? 5 : 10;
  for (let t = 0; t <= D.duration; t += step) {
    el("line", {x1:x(t), x2:x(t), y1:TOP-4, y2:H, stroke:"var(--grid)", "stroke-width": t % lab === 0 ? 1 : 0.5});
    if (t % lab === 0) { const tx = el("text", {x:x(t)+3, y:13}); tx.textContent = t + " s"; }
  }
  LANES.forEach((l, i) => {
    const y = laneY[i], h = l.env ? ENV_H : LANE_H;
    el("rect", {x:0, y:y, width:LABEL_W-6, height:h, fill:"var(--surface-1)"});
    const a = el("text", {x:8, y:y+h/2-2, class:"lane-label"}); a.textContent = l.name;
    const b = el("text", {x:8, y:y+h/2+12, class:"lane-sub"}); b.textContent = l.sub;
    if (l.env) {  // waveform
      const env = D[l.env], mid = y + h/2; let dpath = "";
      for (let k = 0; k < env.length; k++) { const xx = x(k*D.bucket), a2 = Math.max(0.5, env[k] * (h/2 - 2));
        dpath += `M${xx.toFixed(1)},${(mid-a2).toFixed(1)}V${(mid+a2).toFixed(1)}`; }
      el("path", {d:dpath, stroke:l.color, "stroke-width":Math.max(1, pps*D.bucket*0.8), opacity:0.55});
    }
  });
  for (const s of D.segments) {
    const i = LANES.findIndex(l => l.id === s.lane); if (i < 0) continue;
    const l = LANES[i], h = l.env ? ENV_H : LANE_H, y = laneY[i];
    const bh = l.env ? 8 : h - 10, by = l.env ? y + h - bh : y + 5;
    const r = el("rect", {x:x(s.a), y:by, width:Math.max(2, (s.b - s.a)*pps - 2), height:bh, rx:4,
      fill:l.color, opacity: s.kind === "soft" ? 0.4 : 0.95, class:"seg"});
    r.addEventListener("mousemove", ev => showTip(ev, `${s.label}<br><span class="k">${s.a.toFixed(2)} s → ${s.b.toFixed(2)} s · ${Math.round((s.b-s.a)*1000)} ms</span>`));
    r.addEventListener("mouseleave", hideTip);
    const w = (s.b - s.a) * pps - 2;
    if (s.tag && w > s.tag.length * 6.5 + 8) {
      const tx = el("text", {x:x(s.a) + 5, y:by + bh/2 + 4, style:`font-size:11px;font-weight:600;pointer-events:none;fill:${s.kind === "soft" ? "var(--text-primary)" : "#141414"}`});
      tx.textContent = s.tag;
    }
  }
  // hand-offs: the moment Claude finishes a sentence, Kokoro starts on it (Claude keeps writing)
  const ci = LANES.findIndex(l => l.id === "claude"), ki = LANES.findIndex(l => l.id === "kokoro");
  for (const h of (D.handoffs || [])) {
    const cy = laneY[ci] + 5, ky = laneY[ki] + 5;
    el("line", {x1:x(h.t), x2:x(h.t), y1:cy, y2:ky, stroke:"var(--text-primary)", "stroke-width":1, "stroke-dasharray":"2 2", opacity:0.7});
    const dot = el("circle", {cx:x(h.t), cy:cy, r:4, fill:"var(--surface-1)", stroke:"var(--text-primary)", "stroke-width":1.5, style:"cursor:pointer"});
    dot.addEventListener("mousemove", ev => showTip(ev, `Sentence ${h.n} written → handed to Kokoro right away, while Claude keeps writing the next one<br><span class="k">“${h.text}”</span>`));
    dot.addEventListener("mouseleave", hideTip);
  }
  const icon = {barge:"✋", merge:"↩", backchannel:"👂", tool:"🔧", normalized:"🔢", held:"⏸", overlap:"🗣", first:"👋", missed:"💤"},
        mcol = {barge:"var(--critical)", merge:"var(--serious)", backchannel:"var(--good)", tool:"var(--s3)", normalized:"var(--s2)", held:"var(--s1)", overlap:"var(--serious)", first:"var(--s3)", missed:"var(--critical)"};
  for (const m of D.marks) {
    el("line", {x1:x(m.t), x2:x(m.t), y1:TOP-4, y2:H, stroke:mcol[m.kind], "stroke-width":1.5, "stroke-dasharray":"4 3"});
    const g = el("text", {x:x(m.t)-7, y:TOP+LANE_H/2+5, style:"font-size:14px;cursor:pointer"}); g.textContent = icon[m.kind];
    g.addEventListener("mousemove", ev => showTip(ev, `${icon[m.kind]} ${m.label}<br><span class="k">at ${m.t.toFixed(2)} s</span>`));
    g.addEventListener("mouseleave", hideTip);
  }
  playhead = el("line", {x1:x(0), x2:x(0), y1:0, y2:H, stroke:"var(--text-primary)", "stroke-width":1.5});
}
function showTip(ev, html) { tip.innerHTML = html; tip.style.display = "block";
  tip.style.left = Math.min(ev.clientX + 14, innerWidth - 380) + "px"; tip.style.top = (ev.clientY + 14) + "px"; }
function hideTip() { tip.style.display = "none"; }
svg.addEventListener("click", ev => { const r = svg.getBoundingClientRect(); const t = (ev.clientX - r.left - LABEL_W) / pps;
  if (t >= 0) { audio.currentTime = t; tick(true); } });
$("zoom").addEventListener("input", e => { pps = +e.target.value; draw(); tick(true); });
$("play").addEventListener("click", () => audio.paused ? audio.play() : audio.pause());
audio.addEventListener("play", () => $("play").textContent = "❚❚ Pause");
audio.addEventListener("pause", () => $("play").textContent = "▶ Play");
if (!audio.getAttribute("src")) { $("play").disabled = true; $("play").textContent = "No audio (ffmpeg missing)"; }
function tick(once) {
  const t = audio.currentTime || 0, px = x(t);
  playhead.setAttribute("x1", px); playhead.setAttribute("x2", px);
  $("clock").textContent = t.toFixed(1) + " s";
  if (!audio.paused && (px > scroller.scrollLeft + scroller.clientWidth - 80 || px < scroller.scrollLeft + LABEL_W))
    scroller.scrollLeft = px - LABEL_W - 40;
  if (!once) requestAnimationFrame(() => tick());
}
draw(); tick();

// ---------- per-turn bars ----------
$("legend").innerHTML = STAGES.map(s => `<span><i style="background:${s.color};opacity:${s.soft?0.4:1}"></i>${s.name}</span>`).join("");
const maxTot = Math.max(1, ...D.turns.map(t => t.total));
const esc = s => (s||"").replace(/[&<>]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;"}[c]));
$("turns").innerHTML = D.turns.map((t, i) => {
  const parts = STAGES.map(s => { const v = Math.max(0, t[s.k] || 0); const w = 100 * v / maxTot;
    return v ? `<div title="${s.name}: ${v} ms" style="flex:0 0 calc(${w}% * 0.85);background:${s.color};opacity:${s.soft?0.4:1}">${w > 7 ? v + " ms" : ""}</div>` : ""; }).join("");
  return `<div class="turn" data-t="${t.start}"><div class="n">Turn ${t.turn}</div>
   <div><div class="said"><span class="k">You:</span> ${esc(t.user)}</div>
   <div class="said"><span class="k">AI:</span> ${esc(t.ai) || (t.missed ? "<i>(stayed silent)</i>" : "<i>(cut off before finishing)</i>")}</div>
   <div class="bar">${parts}<div class="tot">${t.total == null ? "no reply (missed turn)" : (t.total/1000).toFixed(2) + " s"}</div></div></div></div>`;
}).join("");
document.querySelectorAll(".turn").forEach(d => d.addEventListener("click", () => {
  audio.currentTime = Math.max(0, +d.dataset.t - 2); audio.play(); }));
const cols = DUPLEX ? ["gap"] : ["endpoint","stt","hold","llm_ttft","sentence","tts","playout","total"];
$("table").innerHTML = `<table><tr><th>Turn</th>${cols.map(c=>`<th>${c} (ms)</th>`).join("")}</tr>` +
  D.turns.map(t => `<tr><td>${t.turn}</td>${cols.map(c=>`<td>${t[c] ?? "–"}</td>`).join("")}</tr>`).join("") + "</table>";
</script></body></html>
"""

if __name__ == "__main__":
    print(build(Path(sys.argv[1])))
