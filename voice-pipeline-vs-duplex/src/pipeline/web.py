"""Talk to the pipeline from a browser: same agent, mic streamed over a WebSocket.

    scripts/run_pipeline.sh --web            # then open http://localhost:8770
    (on the cloud pod: ssh -L 8770:localhost:8770 ... and open the same address)

Why a browser? On the cloud GPU there is no microphone. The browser captures your
mic (with its built-in echo cancellation, so speakers can work), sends 32 ms
chunks to the server, and plays back whatever the agent says. Moshi's live mode
works the same way, so both systems are heard through the same kind of link.

Clock: for every 32 ms of your audio that arrives, the server feeds the engine and
sends back 32 ms of AI audio (often silence). Your browser's audio clock drives
everything, like a phone line. Each session is saved like a mic run (runs/..._web)
with timeline.html. The network round trip is measured and logged as `net_rtt`:
the saved recordings are server-side, so add it to latencies to get what you heard.
"""
from __future__ import annotations

import asyncio
import copy
import json
import time

import numpy as np
from aiohttp import WSMsgType, web

from common.events import EventLog

from .engine import FRAME_IN, FRAME_OUT, PipelineEngine
from .run import _save, new_run_dir

SHOW = {"stt_end": "heard", "llm_done": "reply", "barge_in": "barge", "turn_merged": "merge",
        "turn_held": "held", "tool_call": "tool", "normalized": "normalized"}


class StreamingLog(EventLog):
    """EventLog that also forwards a few events to the browser (from any thread)."""

    def __init__(self, path, loop, ws):
        super().__init__(path, echo=True)
        self.loop, self.ws = loop, ws

    def log(self, type_, t=None, **fields):
        e = super().log(type_, t, **fields)
        if type_ in SHOW and not self.ws.closed:
            msg = json.dumps({"type": "event", "kind": SHOW[type_], "text": fields.get("text", ""),
                              "t": round(e["t"], 2)}, ensure_ascii=False)
            self.loop.call_soon_threadsafe(asyncio.ensure_future, self.ws.send_str(msg))
        return e


async def session(request: web.Request) -> web.WebSocketResponse:
    app = request.app
    ws = web.WebSocketResponse(max_msg_size=1 << 20)
    await ws.prepare(request)
    if app["lock"].locked():
        await ws.send_json({"type": "error", "text": "Someone is already talking to the agent."})
        await ws.close()
        return ws
    async with app["lock"]:
        loop = asyncio.get_running_loop()
        cfg = copy.deepcopy(app["cfg"])
        out_dir = new_run_dir(cfg, app["label"])
        log = StreamingLog(out_dir / "events.jsonl", loop, ws)
        await ws.send_json({"type": "status", "text": "Loading models…"})
        eng = PipelineEngine(cfg, log)
        await loop.run_in_executor(None, eng.start)
        await ws.send_json({"type": "status", "text": "Listening. Speak naturally.", "ready": True})
        ins, outs = [], []
        log.t0 = time.monotonic()
        log.log("session_start", input="browser")
        pending = np.zeros(0, np.float32)
        try:
            async for msg in ws:
                if msg.type == WSMsgType.BINARY:
                    pending = np.concatenate([pending, np.frombuffer(msg.data, np.int16).astype(np.float32) / 32768])
                    while len(pending) >= FRAME_IN:
                        frame, pending = pending[:FRAME_IN], pending[FRAME_IN:]
                        t = log.now()
                        eng.on_input(frame, t)
                        out = eng.pull(FRAME_OUT, t)
                        ins.append(frame); outs.append(out)
                        await ws.send_bytes((np.clip(out, -1, 1) * 32767).astype(np.int16).tobytes())
                elif msg.type == WSMsgType.TEXT:
                    m = json.loads(msg.data)
                    if m.get("type") == "ping":
                        await ws.send_json({"type": "pong", "c": m.get("c")})
                    elif m.get("type") == "stats":     # measured in the browser
                        log.log("net_rtt", rtt_ms=m.get("rtt_ms"), play_buffer_ms=m.get("buf_ms"))
                    elif m.get("type") == "stop":
                        break
        finally:
            log.log("session_end")
            eng.stop()
            log.close()
            if ins:
                if not ws.closed:
                    await ws.send_json({"type": "status", "text": "Saving the run…"})
                await loop.run_in_executor(None, _save, out_dir, cfg, np.concatenate(ins), np.concatenate(outs))
                if not ws.closed:
                    await ws.send_json({"type": "saved", "dir": out_dir.name})
            await ws.close()
    return ws


async def index(_request):
    return web.Response(text=PAGE, content_type="text/html")


def serve(cfg: dict, host: str = "localhost", port: int = 8770, label: str = "web"):
    app = web.Application()
    app["cfg"], app["label"], app["lock"] = cfg, label, asyncio.Lock()
    app.router.add_get("/", index)
    app.router.add_get("/ws", session)
    print(f"\nPipeline web front end: open http://{host}:{port}  (Ctrl-C to stop)\n")
    web.run_app(app, host=host, port=port, print=None)


PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Talk to the pipeline</title>
<style>
:root{--bg:#fff;--fg:#191919;--muted:#666;--line:#e6e6e3;--card:#f6f6f4;--acc:#257de0;--ai:#00b894;--warn:#dc3c3d}
@media (prefers-color-scheme:dark){:root{--bg:#191919;--fg:#efefef;--muted:#9c9c9c;--line:#333;--card:#222;--acc:#338ced;--ai:#00a888;--warn:#e5484d}}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
main{max-width:720px;margin:0 auto;padding:28px 20px}
h1{font-size:22px;margin:0 0 4px}.sub{color:var(--muted);margin:0 0 18px}
button{font:inherit;font-size:16px;border:0;border-radius:10px;padding:10px 22px;cursor:pointer;background:var(--acc);color:#fff}
button.stop{background:var(--warn)}button:disabled{opacity:.5;cursor:default}
.row{display:flex;gap:16px;align-items:center;flex-wrap:wrap;margin:14px 0}
.stat{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:6px 12px;font-size:13px;color:var(--muted)}
.stat b{color:var(--fg);font-variant-numeric:tabular-nums}
#status{font-weight:600}
.meter{height:8px;border-radius:4px;background:var(--line);overflow:hidden;width:160px}.meter i{display:block;height:100%;width:0;background:var(--acc)}
#log{border-top:1px solid var(--line);margin-top:18px}
.ev{padding:8px 0;border-bottom:1px solid var(--line);font-size:14px}.ev .k{color:var(--muted);font-size:12px;display:block}
.ev.reply .k{color:var(--ai)}
</style></head><body><main>
<h1>Talk to the pipeline</h1>
<p class="sub">Whisper → Claude → Kokoro, running on the server. Headphones work best; speakers rely on your browser's echo cancellation.</p>
<div class="row"><button id="go">Start talking</button><span id="status">Not connected</span></div>
<div class="row">
 <span class="stat">You <span class="meter"><i id="lvl"></i></span></span>
 <span class="stat">Network round trip <b id="rtt">–</b></span>
 <span class="stat">Playback buffer <b id="buf">–</b></span>
</div>
<div id="log"></div>
</main>
<script>
const $ = id => document.getElementById(id);
let ws, capCtx, playCtx, stream, playNode, pingT, statT, running = false, rtt = null, bufMs = 0;
const CAPTURE = `class Cap extends AudioWorkletProcessor{constructor(){super();this.b=new Float32Array(512);this.n=0}
 process(i){const x=i[0][0];if(x){for(let k=0;k<x.length;k++){this.b[this.n++]=x[k];if(this.n===512){this.port.postMessage(this.b.slice());this.n=0}}}return true}}
 registerProcessor('cap',Cap);`;
const PLAY = `class Play extends AudioWorkletProcessor{constructor(){super();this.q=[];this.cur=null;this.i=0;this.size=0;this.started=false;
 this.port.onmessage=e=>{this.q.push(e.data);this.size+=e.data.length;
  while(this.size>24000*0.35&&this.q.length>1){this.size-=this.q.shift().length}};  // cap delay at ~350 ms
 this.t=0}
 process(_,o){const out=o[0][0];if(!this.started&&this.size<24000*0.06){out.fill(0);return true}this.started=true;
  for(let k=0;k<out.length;k++){if(!this.cur||this.i>=this.cur.length){this.cur=this.q.shift()||null;this.i=0;if(!this.cur){out.fill(0,k);this.started=false;break}}
   out[k]=this.cur[this.i++];this.size--}
  if((this.t+=out.length)>=2400){this.t=0;this.port.postMessage(this.size)}return true}}
 registerProcessor('play',Play);`;
const url = s => URL.createObjectURL(new Blob([s], {type:"application/javascript"}));
function addEv(kind, text) {
  const names = {heard:"Whisper heard", reply:"Claude replied", barge:"✋ You interrupted", merge:"↩ You kept talking: joined up",
                 held:"⏸ Sounded unfinished: waiting", tool:"🔧 Tool call", normalized:"🔢 Number fixed"};
  const d = document.createElement("div"); d.className = "ev " + kind;
  d.innerHTML = `<span class="k">${names[kind]||kind}</span>`; d.append(text || "");
  $("log").prepend(d);
}
async function start() {
  $("go").disabled = true; $("status").textContent = "Asking for the microphone…";
  stream = await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true, noiseSuppression:true, autoGainControl:true, channelCount:1}});
  capCtx = new AudioContext({sampleRate:16000}); playCtx = new AudioContext({sampleRate:24000});
  await capCtx.audioWorklet.addModule(url(CAPTURE)); await playCtx.audioWorklet.addModule(url(PLAY));
  const cap = new AudioWorkletNode(capCtx, "cap"); capCtx.createMediaStreamSource(stream).connect(cap);
  playNode = new AudioWorkletNode(playCtx, "play"); playNode.connect(playCtx.destination);
  playNode.port.onmessage = e => { bufMs = Math.round(e.data / 24); $("buf").textContent = bufMs + " ms"; };
  ws = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws"); ws.binaryType = "arraybuffer";
  ws.onmessage = e => {
    if (typeof e.data !== "string") { const s = new Int16Array(e.data), f = new Float32Array(s.length);
      for (let k = 0; k < s.length; k++) f[k] = s[k] / 32768; playNode.port.postMessage(f, [f.buffer]); return; }
    const m = JSON.parse(e.data);
    if (m.type === "status") { $("status").textContent = m.text; if (m.ready) running = true; }
    else if (m.type === "pong") { rtt = Math.round(performance.now() - m.c); $("rtt").textContent = rtt + " ms"; }
    else if (m.type === "event") addEv(m.kind, m.text);
    else if (m.type === "saved") { $("status").textContent = "Saved: runs/" + m.dir + " (open its timeline.html)"; }
    else if (m.type === "error") { $("status").textContent = m.text; }
  };
  ws.onclose = () => { cleanup(); };
  cap.port.onmessage = e => { const x = e.data; let pk = 0; const s = new Int16Array(x.length);
    for (let k = 0; k < x.length; k++) { const v = Math.max(-1, Math.min(1, x[k])); s[k] = v * 32767; pk = Math.max(pk, Math.abs(v)); }
    $("lvl").style.width = Math.min(100, pk * 160) + "%";
    if (running && ws.readyState === 1) ws.send(s.buffer); };
  pingT = setInterval(() => ws.readyState === 1 && ws.send(JSON.stringify({type:"ping", c:performance.now()})), 1000);
  statT = setInterval(() => ws.readyState === 1 && rtt !== null && ws.send(JSON.stringify({type:"stats", rtt_ms:rtt, buf_ms:bufMs})), 5000);
  $("go").textContent = "Stop and save"; $("go").className = "stop"; $("go").disabled = false;
  $("go").onclick = stop;
}
function stop() { running = false; $("go").disabled = true; $("status").textContent = "Stopping…";
  if (ws && ws.readyState === 1) ws.send(JSON.stringify({type:"stop"})); }
function cleanup() { running = false; clearInterval(pingT); clearInterval(statT);
  stream && stream.getTracks().forEach(t => t.stop()); capCtx && capCtx.close(); playCtx && playCtx.close();
  $("go").textContent = "Start talking"; $("go").className = ""; $("go").disabled = false; $("go").onclick = start;
  if (!/Saved/.test($("status").textContent)) $("status").textContent = "Disconnected"; }
$("go").onclick = start;
</script></body></html>
"""
