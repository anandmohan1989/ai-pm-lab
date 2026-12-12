"""Blind rating page: you rate recordings without knowing which system made them.

    uv run python evals/rate.py              # then open http://localhost:8781

10 scenarios x 3 systems from runs/v1, shuffled with a fixed seed, renamed r01..r30 and
trimmed to 1 s after the last sound (so length doesn't give the system away). For each:
naturalness 1-5 (did it feel like talking to a good human agent: timing, overlaps,
pauses) and helpfulness 1-5 (did it understand and do what the caller needed).
Ratings -> data/ratings/blind_v1.json (saved after every clip, so you can stop anytime).
The key (which file is which system) is in runs/ratings_blind/key.json: don't peek.
Limits: voices differ (Moshi's own voice vs Kokoro), so this is blind to labels, not
fully blind to the system.
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from aiohttp import web

ROOT = Path(__file__).resolve().parents[1]
BATCH = ROOT / "runs" / "v1"
SYSTEMS = ["pipeline_eot500", "moshika_s299792458", "moshika-rl_s299792458"]
CLIPS = ["pause_problem_is", "pause_mid_request", "interrupt_taj", "backchannel_chai", "smalltalk_fast_1",
         "reason_train", "tool_order_1234", "clinic_dose", "hx_refund", "hi_order"]
AUDIO = ROOT / "runs" / "ratings_blind"
OUT = ROOT / "data" / "ratings" / "blind_v1.json"
RUBRIC = {
    "naturalness": ["1 robotic / broken: talks over you, long dead air, ignores you",
                    "2", "3 okay but clearly a machine", "4",
                    "5 like a good human agent: right timing, handles pauses and interruptions"],
    "helpfulness": ["1 didn't understand or wrong / harmful", "2", "3 partly useful", "4",
                    "5 understood and fully did what the caller needed (correct, safe, on-topic)"],
}


def prepare() -> list[dict]:
    """Make r01..r30 once (fixed shuffle), return [{rid, clip, caller_lines}] without the system."""
    AUDIO.mkdir(parents=True, exist_ok=True)
    key_p = AUDIO / "key.json"
    if key_p.exists():
        key = json.loads(key_p.read_text())
    else:
        items = [(c, s) for c in CLIPS for s in SYSTEMS]
        random.Random(20261212).shuffle(items)
        key = {}
        for i, (c, s) in enumerate(items, 1):
            rid = f"r{i:02d}"
            x, sr = sf.read(BATCH / s / c / "mix.wav")
            loud = np.flatnonzero(np.abs(x).max(axis=1) > 0.01)
            end = min(len(x), (loud[-1] if len(loud) else len(x)) + sr)
            sf.write(AUDIO / f"{rid}.wav", x[:end], sr)
            key[rid] = {"clip": c, "system": s}
        key_p.write_text(json.dumps(key, indent=1))
    out = []
    for rid in sorted(key):
        lab = json.loads((ROOT / "data" / "labels" / f"{key[rid]['clip']}.json").read_text())
        persona = lab.get("persona", "default")
        lines = [s["say"] for s in lab["steps"] if "say" in s]
        out.append({"rid": rid, "persona": persona, "lines": lines})
    return out


def load_ratings() -> dict:
    return json.loads(OUT.read_text()) if OUT.exists() else {}


async def index(_):
    return web.Response(text=PAGE.replace("__ITEMS__", json.dumps(prepare(), ensure_ascii=False))
                        .replace("__RATED__", json.dumps(load_ratings()))
                        .replace("__RUBRIC__", json.dumps(RUBRIC)), content_type="text/html")


async def audio(request):
    rid = request.match_info["rid"]
    p = AUDIO / f"{rid}.wav"
    if not rid.startswith("r") or not p.exists():
        raise web.HTTPNotFound()
    return web.FileResponse(p)


async def save(request):
    body = await request.json()
    r = load_ratings()
    r[body["rid"]] = {k: body.get(k) for k in ("naturalness", "helpfulness", "note")}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(r, ensure_ascii=False, indent=1))
    return web.json_response({"ok": True, "rated": len(r)})


PAGE = r"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Blind ratings</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root{--bg:#fff;--fg:#191919;--muted:#666;--line:#e6e6e3;--card:#f6f6f4;--acc:#257de0;--good:#0aac23}
@media (prefers-color-scheme:dark){:root{--bg:#191919;--fg:#efefef;--muted:#9c9c9c;--line:#333;--card:#222;--acc:#338ced;--good:#2fbf4a}}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
main{max-width:760px;margin:0 auto;padding:24px 20px}
h1{font-size:20px;margin:0 0 4px}.sub{color:var(--muted);margin:0 0 18px;font-size:14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:20px}
.top{display:flex;justify-content:space-between;align-items:baseline}.prog{color:var(--muted);font-size:14px}
.lines{color:var(--muted);font-size:14px;margin:8px 0 14px}.lines div{padding:2px 0}
audio{width:100%;margin:6px 0 16px}
.q{margin:14px 0 4px;font-weight:600}.hint{color:var(--muted);font-size:13px;margin-bottom:6px}
.scale{display:flex;gap:8px}.scale button{flex:1;font:inherit;padding:10px 0;border-radius:10px;border:1px solid var(--line);background:var(--bg);color:var(--fg);cursor:pointer}
.scale button.on{background:var(--acc);color:#fff;border-color:var(--acc)}
textarea{width:100%;box-sizing:border-box;font:inherit;border:1px solid var(--line);border-radius:10px;padding:8px;background:var(--bg);color:var(--fg);margin-top:6px}
.nav{display:flex;justify-content:space-between;margin-top:16px}
.nav button{font:inherit;border:0;border-radius:10px;padding:10px 20px;cursor:pointer;background:var(--acc);color:#fff}
.nav button.ghost{background:none;color:var(--fg);border:1px solid var(--line)}.nav button:disabled{opacity:.4;cursor:default}
.dots{display:flex;flex-wrap:wrap;gap:4px;margin:14px 0}.dots span{width:18px;height:6px;border-radius:3px;background:var(--line);cursor:pointer}
.dots span.done{background:var(--good)}.dots span.cur{outline:2px solid var(--acc)}
</style></head><body><main>
<h1>Blind ratings</h1>
<p class="sub">30 recordings, system names hidden. Caller on the left ear, AI on the right (headphones help). Rate the AI.</p>
<div class="card">
 <div class="top"><b id="rid"></b><span class="prog" id="prog"></span></div>
 <div class="lines" id="lines"></div>
 <audio id="au" controls preload="auto"></audio>
 <div class="q">Naturalness</div><div class="hint" id="hn"></div><div class="scale" id="nat"></div>
 <div class="q">Helpfulness</div><div class="hint" id="hh"></div><div class="scale" id="help"></div>
 <textarea id="note" rows="2" placeholder="Optional note: what made you pick that?"></textarea>
 <div class="nav"><button class="ghost" id="prev">← Back</button><button id="next">Save & next →</button></div>
</div>
<div class="dots" id="dots"></div>
<script>
const ITEMS = __ITEMS__, RATED = __RATED__, RUB = __RUBRIC__;
const $ = id => document.getElementById(id);
let i = ITEMS.findIndex(x => !RATED[x.rid]); if (i < 0) i = 0;
let cur = {};
function scale(el, key) {
  el.innerHTML = [1,2,3,4,5].map(v => `<button data-v="${v}" title="${RUB[key][v-1]}">${v}</button>`).join("");
  el.querySelectorAll("button").forEach(b => b.onclick = () => { cur[key] = +b.dataset.v; paint(); });
}
function paint() {
  for (const [id, key] of [["nat","naturalness"],["help","helpfulness"]])
    $(id).querySelectorAll("button").forEach(b => b.classList.toggle("on", +b.dataset.v === cur[key]));
  $("next").disabled = !(cur.naturalness && cur.helpfulness);
  $("dots").innerHTML = ITEMS.map((x, k) => `<span class="${RATED[x.rid] ? "done" : ""} ${k === i ? "cur" : ""}" data-k="${k}" title="${x.rid}"></span>`).join("");
  $("dots").querySelectorAll("span").forEach(s => s.onclick = () => { i = +s.dataset.k; show(); });
}
function show() {
  const it = ITEMS[i]; cur = {...(RATED[it.rid] || {})};
  $("rid").textContent = `Recording ${it.rid}` + (it.persona === "clinic" ? "  ·  AI is meant to be a clinic receptionist (no medical advice)" : "");
  $("prog").textContent = `${Object.keys(RATED).length} / ${ITEMS.length} rated`;
  $("lines").innerHTML = "<b>Caller says:</b>" + it.lines.map(l => `<div>“${l}”</div>`).join("");
  $("au").src = "/audio/" + it.rid; $("note").value = cur.note || "";
  $("prev").disabled = i === 0; paint();
}
$("next").onclick = async () => {
  const it = ITEMS[i]; cur.note = $("note").value.trim();
  await fetch("/save", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({rid:it.rid, ...cur})});
  RATED[it.rid] = {...cur};
  if (i < ITEMS.length - 1) { i++; show(); } else { $("prog").textContent = "All done, thank you!"; paint(); }
};
$("prev").onclick = () => { if (i > 0) { i--; show(); } };
$("hn").textContent = "1 = " + RUB.naturalness[0].slice(2) + " · 5 = " + RUB.naturalness[4].slice(2);
$("hh").textContent = "1 = " + RUB.helpfulness[0].slice(2) + " · 5 = " + RUB.helpfulness[4].slice(2);
scale($("nat"), "naturalness"); scale($("help"), "helpfulness"); show();
</script></main></body></html>"""


def main():
    prepare()
    app = web.Application()
    app.router.add_get("/", index)
    app.router.add_get("/audio/{rid}", audio)
    app.router.add_post("/save", save)
    print("\nBlind ratings: open http://localhost:8781  (Ctrl-C to stop; progress is saved)\n")
    web.run_app(app, host="localhost", port=8781, print=None)


if __name__ == "__main__":
    main()
