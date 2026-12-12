"""Record the Hindi/Hinglish scenario clips with a teleprompter page.

    uv run python evals/record.py          # then open http://localhost:8780

For each clip the page shows one line at a time. Read it, press Space (or click Next)
when you finish the line; pauses and waits are counted down for you, then the next
line appears. When the clip ends it is saved to data/raw/scenarios/<id>.wav and the
timing labels are made automatically (VAD finds your spoken parts). If the parts
don't match the script, the page tells you to record that clip again.

Your voice goes into data/raw (git-ignored). It is only published with the dataset
if you say so.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from aiohttp import web

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "evals"))
from common.audio import save  # noqa: E402
from scenarios import label_recording, load  # noqa: E402

SR = 24000
OUT = ROOT / "data" / "raw" / "scenarios"


def clips() -> list[dict]:
    out = []
    for s in load()["scenarios"]:
        if s.get("source") == "record":
            out.append({"id": s["id"], "category": s["category"], "steps": s["script"],
                        "done": (OUT / f"{s['id']}.wav").exists()})
    return out


async def index(_):
    return web.Response(text=PAGE.replace("__CLIPS__", json.dumps(clips(), ensure_ascii=False)),
                        content_type="text/html")


async def save_clip(request: web.Request):
    sid = request.match_info["sid"]
    if sid not in {c["id"] for c in clips()}:
        raise web.HTTPNotFound()
    pcm = np.frombuffer(await request.read(), np.int16).astype(np.float32) / 32768
    OUT.mkdir(parents=True, exist_ok=True)
    save(OUT / f"{sid}.wav", pcm, SR)
    res = label_recording(sid)
    res["seconds"] = round(len(pcm) / SR, 1)
    return web.json_response(res)


def main():
    app = web.Application(client_max_size=50 << 20)
    app.router.add_get("/", index)
    app.router.add_post("/save/{sid}", save_clip)
    print("\nRecording page: open http://localhost:8780  (Ctrl-C to stop)\n")
    web.run_app(app, host="localhost", port=8780, print=None)


PAGE = r"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Record Hinglish clips</title>
<style>
:root{--bg:#fff;--fg:#191919;--muted:#666;--line:#e6e6e3;--card:#f6f6f4;--acc:#257de0;--good:#0aac23;--bad:#dc3c3d}
@media (prefers-color-scheme:dark){:root{--bg:#191919;--fg:#efefef;--muted:#9c9c9c;--line:#333;--card:#222;--acc:#338ced;--good:#2fbf4a;--bad:#e5484d}}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
main{max-width:860px;margin:0 auto;padding:24px 20px;display:grid;grid-template-columns:230px 1fr;gap:24px}
h1{font-size:20px;margin:0 0 6px;grid-column:1/3}.sub{grid-column:1/3;color:var(--muted);margin:0}
ul{list-style:none;margin:0;padding:0}li{padding:6px 10px;border-radius:8px;cursor:pointer;font-size:14px;display:flex;justify-content:space-between}
li:hover{background:var(--card)}li.sel{background:var(--card);font-weight:600}li .ok{color:var(--good)}
.stage{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:22px;min-height:300px}
.steps div{padding:6px 0;color:var(--muted);font-size:14px}.steps div.say{color:var(--fg)}
#prompt{font-size:28px;line-height:1.35;margin:18px 0;min-height:80px}#prompt.wait{color:var(--muted);font-size:22px}
button{font:inherit;border:0;border-radius:10px;padding:10px 20px;cursor:pointer;background:var(--acc);color:#fff;margin-right:8px}
button.ghost{background:none;color:var(--fg);border:1px solid var(--line)}button:disabled{opacity:.45;cursor:default}
#msg{margin-top:14px;font-size:14px}#msg.bad{color:var(--bad)}#msg.good{color:var(--good)}
.hint{color:var(--muted);font-size:13px;margin-top:10px}
</style></head><body><main>
<h1>Record the Hindi / Hinglish clips</h1>
<p class="sub">Speak naturally, like a real caller. Use the same mic for all clips; a quiet room is best, a little noise is fine.</p>
<ul id="list"></ul>
<div class="stage">
 <div id="title" style="font-weight:600"></div>
 <div class="steps" id="steps"></div>
 <div id="prompt"></div>
 <button id="rec">● Record this clip</button><button id="next" class="ghost" disabled>Next (Space)</button>
 <button id="play" class="ghost" disabled>▶ Listen</button>
 <div id="msg"></div>
 <div class="hint">After each line press <b>Space</b>. Pauses (⏸) and waits (⏳) are counted down for you: stay silent during them.</div>
</div></main>
<script>
const CLIPS = __CLIPS__;
const $ = id => document.getElementById(id);
let cur = 0, ctx, node, stream, buf = [], recording = false, stepI = 0, timer, lastBlob;
function renderList() {
  $("list").innerHTML = CLIPS.map((c, i) => `<li class="${i === cur ? "sel" : ""}" data-i="${i}">${c.id}<span class="ok">${c.done ? "✓" : ""}</span></li>`).join("");
  document.querySelectorAll("li").forEach(li => li.onclick = () => { if (!recording) { cur = +li.dataset.i; lastBlob = null; show(); } });
}
function stepLabel(s) { return s.say ? `“${s.say}”` : s.pause ? `⏸ pause ${s.pause} s` : `⏳ wait ${s.wait} s (the AI would be talking)`; }
function show() {
  const c = CLIPS[cur]; renderList();
  $("title").textContent = c.id + " · " + c.category;
  $("steps").innerHTML = c.steps.map(s => `<div class="${s.say ? "say" : ""}">${stepLabel(s)}</div>`).join("");
  $("prompt").textContent = ""; $("msg").textContent = ""; $("play").disabled = !lastBlob;
}
async function startRec() {
  stream = await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:false, noiseSuppression:false, autoGainControl:false, channelCount:1}});
  ctx = new AudioContext({sampleRate:24000});
  await ctx.audioWorklet.addModule(URL.createObjectURL(new Blob([
    `class R extends AudioWorkletProcessor{process(i){if(i[0][0])this.port.postMessage(i[0][0].slice());return true}};registerProcessor('r',R)`],
    {type:"application/javascript"})));
  node = new AudioWorkletNode(ctx, "r"); ctx.createMediaStreamSource(stream).connect(node);
  buf = []; node.port.onmessage = e => { if (recording) buf.push(e.data); };
  recording = true; $("rec").disabled = true; $("msg").textContent = ""; stepI = -1;
  $("prompt").className = "wait"; $("prompt").textContent = "Get ready…";
  setTimeout(advance, 1000);   // ~1 s of silence before the first line
}
function advance() {
  clearInterval(timer); stepI++;
  const steps = CLIPS[cur].steps;
  if (stepI >= steps.length) { $("prompt").className = "wait"; $("prompt").textContent = "Stay quiet…"; $("next").disabled = true;
    return setTimeout(finish, 2000); }
  const s = steps[stepI];
  if (s.say) { $("prompt").className = ""; $("prompt").textContent = s.say; $("next").disabled = false; return; }
  $("next").disabled = true; let left = s.pause || s.wait; $("prompt").className = "wait";
  const tick = () => { $("prompt").textContent = (s.pause ? "⏸ pause… " : "⏳ wait… ") + left.toFixed(1) + " s"; left -= 0.1;
    if (left <= 0) advance(); };
  tick(); timer = setInterval(tick, 100);
}
async function finish() {
  recording = false; stream.getTracks().forEach(t => t.stop()); await ctx.close();
  const n = buf.reduce((a, b) => a + b.length, 0), pcm = new Int16Array(n); let o = 0;
  for (const b of buf) { for (let k = 0; k < b.length; k++) pcm[o++] = Math.max(-1, Math.min(1, b[k])) * 32767; }
  lastBlob = pcm; $("play").disabled = false;
  $("prompt").textContent = "Saving…";
  const r = await fetch("/save/" + CLIPS[cur].id, {method:"POST", body:pcm.buffer}).then(r => r.json());
  $("prompt").textContent = ""; $("msg").className = r.ok ? "good" : "bad";
  $("msg").textContent = (r.ok ? "✓ " : "✗ ") + r.message + ` (${r.seconds} s)`;
  if (r.ok) { CLIPS[cur].done = true; renderList(); }
  $("rec").disabled = false; $("rec").textContent = r.ok ? "● Record again" : "● Try again";
}
function play() { if (!lastBlob) return; const c = new AudioContext({sampleRate:24000}), b = c.createBuffer(1, lastBlob.length, 24000), d = b.getChannelData(0);
  for (let k = 0; k < lastBlob.length; k++) d[k] = lastBlob[k] / 32768; const s = c.createBufferSource(); s.buffer = b; s.connect(c.destination); s.start(); }
$("rec").onclick = startRec; $("next").onclick = advance; $("play").onclick = play;
document.addEventListener("keydown", e => { if (e.code === "Space" && recording && !$("next").disabled) { e.preventDefault(); advance(); } });
show();
</script></body></html>"""

if __name__ == "__main__":
    main()
