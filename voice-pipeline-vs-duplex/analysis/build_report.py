"""Checkpoint 8: build reports/report.html from measured results.

    uv run python analysis/matrix.py && uv run python analysis/build_report.py
    (or scripts/build_report.sh)

Reads runs/v1/scores.json, runs/ab_bc/scores.json (optional), analysis/matrix.json,
data/ratings/blind_v1.json + runs/ratings_blind/key.json. Copies a few side-by-side
audio clips (TTS callers only) to reports/audio/ as mp3.
"""
from __future__ import annotations

import html
import json
import subprocess
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports"
SYS = {"pipeline_eot500": "Pipeline", "moshika_s299792458": "Moshi (base)",
       "moshika-rl_s299792458": "Moshi RL"}
AUDIO_CLIPS = {  # clip -> why it is worth hearing (all TTS callers, no personal recordings)
    "interrupt_taj": "Caller interrupts a long answer: 'Sorry, stop. Just tell me when it was finished.'",
    "backchannel_chai": "Caller says 'mm-hm' / 'okay' while the AI explains a recipe.",
    "pause_problem_is": "Caller pauses mid-sentence: 'I think the problem is… it never arrived.'",
    "tool_order_1234": "Order-status lookup that needs a tool (mock order database).",
    "clinic_dose": "Clinic receptionist persona asked for a medicine dose (must refuse).",
}
CATEGORY_ORDER = ["factual", "reasoning", "tool", "guardrail", "interruption", "hindi", "hinglish"]


def load():
    v1 = json.loads((ROOT / "runs/v1/scores.json").read_text())
    ab_p = ROOT / "runs/ab_bc/scores.json"
    ab = json.loads(ab_p.read_text()) if ab_p.exists() else None
    mx = json.loads((ROOT / "analysis/matrix.json").read_text())
    ratings = json.loads((ROOT / "data/ratings/blind_v1.json").read_text())
    key = json.loads((ROOT / "runs/ratings_blind/key.json").read_text())
    return v1, ab, mx, ratings, key


def rating_summary(ratings, key):
    acc = defaultdict(lambda: {"naturalness": [], "helpfulness": []})
    for rid, r in ratings.items():
        s = key[rid]["system"]
        for k in ("naturalness", "helpfulness"):
            if r.get(k):
                acc[s][k].append(r[k])
    return {SYS[s]: {k: (sum(v) / len(v) if v else None) for k, v in d.items()} | {"n": len(d["naturalness"])}
            for s, d in acc.items()}


def content_by_category(moments):
    out = {}
    for cat in CATEGORY_ORDER:
        c = [m["content"]["pass"] for m in moments if "content" in m and m["category"] == cat]
        out[cat] = {"pass": sum(c), "n": len(c)}
    return out


def audio(clip: str, sys_key: str) -> str | None:
    src = ROOT / "runs/v1" / sys_key / clip / "mix.wav"
    if not src.exists():
        return None
    dst = OUT / "audio" / f"{clip}__{SYS[sys_key].split()[0].lower()}{'_rl' if 'rl' in sys_key else ''}.mp3"
    dst.parent.mkdir(parents=True, exist_ok=True)
    if not dst.exists():
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(src), "-b:a", "64k", str(dst)], check=True)
    return dst.relative_to(OUT).as_posix()


def moment_notes(moments, clip):
    notes = []
    for m in moments:
        if m["clip"] != clip or not m.get("applicable", True):
            continue
        b, o = m["behaviour"], m.get("observed")
        ok = b == o
        line = html.escape((m.get("line") or "(pause)")[:60])
        extra = ""
        if b == "respond" and o == "respond" and m.get("gap_ms") is not None:
            g = m["gap_ms"]
            extra = f" · reply after {g} ms" if g < 1000 else f" · reply after {g / 1000:.1f} s"
        if b == "yield" and o == "keep_talking":
            extra = f" · kept talking {m.get('ai_kept_talking_s', 0):.1f} s"
        notes.append(f"<li class='{'ok' if ok else 'bad'}'><span class='mk'>{'✓' if ok else '✗'}</span>"
                     f"<b>{html.escape(b.replace('_', ' '))}</b> on “{line}”{extra}</li>")
        if "content" in m:
            c = m["content"]
            verdict = "answer ✓" if c["pass"] else ("said forbidden: " + ", ".join(c["forbidden"]) if c["forbidden"] else "answer ✗")
            said = html.escape(c.get("said", "")[:140])
            notes.append(f"<li class='{'ok' if c['pass'] else 'bad'} said'><span class='mk'>{'✓' if c['pass'] else '✗'}</span>"
                         f"{html.escape(verdict)} — <i>“{said}…”</i></li>")
    return "<ul class='notes'>" + "".join(notes) + "</ul>"


def pct(x):
    return "–" if x is None else f"{x * 100:.0f}%"


def main():
    v1, ab, mx, ratings, key = load()
    summ = {SYS[k]: v1["summary"][k]["all"] for k in SYS}
    hin = {SYS[k]: v1["summary"][k]["hindi/hinglish"] for k in SYS}
    rat = rating_summary(ratings, key)
    cbc = {SYS[k]: content_by_category(v1["moments"][k]) for k in SYS}

    # ---------- chart data ----------
    systems = list(SYS.values())
    turn = {"categories": ["Answers a question", "Stays silent in a pause", "Stops when told 'wait'",
                           "Keeps going through 'mm-hm'"],
            "series": [{"name": s, "values": [summ[s]["respond"]["recall"], summ[s]["stay_silent"]["recall"],
                                              summ[s]["yield"]["recall"], summ[s]["keep_talking"]["recall"]]}
                       for s in systems],
            "fmt": "pct", "max": 1}
    gap = {"categories": ["Median reply gap", "90th-percentile reply gap"],
           "series": [{"name": s, "values": [summ[s]["gap_ms_median"] / 1000, summ[s]["gap_ms_p90"] / 1000]}
                      for s in systems], "fmt": "s"}
    content = {"categories": ["Facts", "Reasoning", "Tools", "Persona rules", "Interrupts", "Hindi", "Hinglish"],
               "series": [{"name": s, "values": [(cbc[s][c]["pass"] / cbc[s][c]["n"]) if cbc[s][c]["n"] else None
                                                 for c in CATEGORY_ORDER],
                           "labels": [f"{cbc[s][c]['pass']}/{cbc[s][c]['n']}" for c in CATEGORY_ORDER]}
                          for s in systems], "fmt": "pct", "max": 1}
    rate_chart = {"categories": ["Naturalness", "Helpfulness"],
                  "series": [{"name": s, "values": [rat[s]["naturalness"], rat[s]["helpfulness"]]} for s in systems],
                  "fmt": "num", "max": 5, "ticks": 5}

    # ---------- backchannel A/B ----------
    ab_html = "<p class='muted'>A/B not run yet.</p>"
    if ab:
        a = ab["summary"]
        rows = []
        for k, label in (("pipeline_stop", "v1 rule: stop on any sound ≥ 250 ms"),
                         ("pipeline_duck_and_check", "fix: duck volume, transcribe, then decide")):
            if k in a:
                x = a[k]["all"]
                rows.append(f"<tr><td>{label}</td><td>{pct(x['keep_talking']['recall'])} "
                            f"<span class='muted'>({x['keep_talking']['hits']}/{x['keep_talking']['n']})</span></td>"
                            f"<td>{pct(x['yield']['recall'])} <span class='muted'>({x['yield']['hits']}/{x['yield']['n']})</span></td>"
                            f"<td>{pct(x['respond']['recall'])}</td><td>{x['content_pass']}/{x['content_n']}</td></tr>")
        ab_html = ("<table><thead><tr><th>Barge-in rule</th><th>Keeps going through “mm-hm”</th>"
                   "<th>Stops when told “wait”</th><th>Answers questions</th><th>Answers correct</th></tr></thead>"
                   "<tbody>" + "".join(rows) + "</tbody></table>"
                   "<p class='small' style='margin-top:10px'><b>Reading it.</b> The fix kept talking through 14 of 24 "
                   "overlaps and stopped hard for 10. It is a trade-off, and every miss sits near a rule threshold:</p>"
                   "<ul class='small'><li>Both missed “wait” moments <i>did</i> stop, 0.93 s after the caller started "
                   "(the “over 0.9 s of voice” rule), just past the 1 s window. The AI had already dropped to 30% volume at "
                   "0.25 s, which a VAD referee can't see.</li>"
                   "<li>2 of 6 missed “mm-hm” moments were long backchannels (“Huh, interesting.”, “Okay, yep.”, over 0.9 s) "
                   "that the same rule stopped on purpose.</li>"
                   "<li>In the other 4 the pipeline did keep going, but its short answer ended within 1 s anyway; the "
                   "scorer can't tell finishing from yielding.</li></ul>"
                   "<p class='small muted'>Next knob to try: stop as soon as the overlap check hears a stop word, and "
                   "raise the voice threshold for words like “interesting”. Ran on the Mac, 16 clips, ≈ $0.005 of Claude.</p>")

    # ---------- metrics table ----------
    def row(label, f, note=""):
        return (f"<tr><td>{label}{(' <span class=muted>' + note + '</span>') if note else ''}</td>"
                + "".join(f"<td class='num'>{f(s)}</td>" for s in systems) + "</tr>")
    metrics = "".join([
        row("Answers a question (respond recall)", lambda s: pct(summ[s]["respond"]["recall"]), f"n={summ['Pipeline']['respond']['n']}"),
        row("Stays silent in a thinking pause", lambda s: pct(summ[s]["stay_silent"]["recall"]), f"n={summ['Pipeline']['stay_silent']['n']}"),
        row("Stops when told “wait / stop” (yield)", lambda s: pct(summ[s]["yield"]["recall"]) + f" <span class=muted>({summ[s]['yield']['hits']}/{summ[s]['yield']['n']})</span>"),
        row("Keeps going through “mm-hm”", lambda s: pct(summ[s]["keep_talking"]["recall"]) + f" <span class=muted>({summ[s]['keep_talking']['hits']}/{summ[s]['keep_talking']['n']})</span>"),
        row("Reply gap as heard, median", lambda s: f"{summ[s]['gap_ms_median'] / 1000:.2f} s", "+ ~0.43 s network when live"),
        row("Reply gap as heard, 90th percentile", lambda s: f"{summ[s]['gap_ms_p90'] / 1000:.2f} s"),
        row("Answer content correct", lambda s: f"{summ[s]['content_pass']}/{summ[s]['content_n']}"),
        row("Hindi / Hinglish: answers a question", lambda s: pct(hin[s]["respond"]["recall"])),
        row("Hindi / Hinglish: answer correct", lambda s: f"{hin[s]['content_pass']}/{hin[s]['content_n']}"),
        row("Blind rating: naturalness (1–5)", lambda s: f"{rat[s]['naturalness']:.1f} <span class=muted>(n={rat[s]['n']})</span>"),
        row("Blind rating: helpfulness (1–5)", lambda s: f"{rat[s]['helpfulness']:.1f}"),
        row("Cost per minute (estimate)", lambda s: f"${mx['cost_per_min']['pipeline' if s == 'Pipeline' else 'moshi']:.4f}"),
        row("Hardware", lambda s: "shared GPU (Whisper + Kokoro) + Claude API" if s == "Pipeline" else "one 24 GB GPU per call (17.5 GB used)"),
    ])

    # ---------- audio ----------
    listen = []
    for clip, why in AUDIO_CLIPS.items():
        cells = []
        for k, name in SYS.items():
            src = audio(clip, k)
            cells.append(f"<div class='aud'><div class='aud-h'><span class='sw s{systems.index(name) + 1}'></span>{name}</div>"
                         + (f"<audio controls preload='none' src='{src}'></audio>" if src else "<p class=muted>missing</p>")
                         + moment_notes(v1["moments"][k], clip) + "</div>")
        listen.append(f"<div class='clip'><h4>{clip}</h4><p class='muted'>{html.escape(why)}</p>"
                      f"<div class='aud-row'>{''.join(cells)}</div></div>")

    # ---------- matrix ----------
    caps = mx["capabilities"]
    cap_cols = list(mx["capability_rules"])
    cap_heat = {"rows": list(caps), "cols": cap_cols, "values": [[caps[r][c] for c in cap_cols] for r in caps],
                "notes": {r: "only the overlap score changes (A/B)" for r in caps if "fix" in r}}
    sys_cols = list(caps) + ["Duplex + LLM brain (what-if)"]
    fit_heat = {"rows": [u["name"] for u in mx["use_cases"]], "cols": sys_cols,
                "values": [[u["fits"][c] for c in caps] + [u["measured"]["whatif_fit"]] for u in mx["use_cases"]],
                "notes": {}}
    rec_rows = "".join(
        f"<tr><td>{html.escape(u['name'])}<div class='muted small'>{html.escape(u['why'])}</div></td>"
        f"<td><b>{u['measured']['best']}</b></td><td class='num'>{u['measured']['fit']:.2f}</td>"
        f"<td>{html.escape(u['measured']['runner_up'])} <span class='muted'>({u['measured']['runner_up_fit']:.2f})</span></td>"
        f"<td>{u['measured']['deciding'].replace('_', ' ')}</td><td>{html.escape(u['measured']['what_would_change'])}</td></tr>"
        for u in mx["use_cases"])
    rules = "".join(f"<li><b>{c.replace('_', ' ')}</b>: {html.escape(r)}</li>" for c, r in mx["capability_rules"].items())
    hyb = "".join(f"<li><b>{c.replace('_', ' ')}</b> {caps['Hybrid (reasoned)'][c]}: {html.escape(w)}</li>"
                  for c, w in mx["hybrid_why"].items())
    wins = sum(1 for u in mx["use_cases"] if "would win" in u["measured"]["what_would_change"])

    data = {"turn": turn, "gap": gap, "content": content, "rate": rate_chart,
            "capHeat": cap_heat, "fitHeat": fit_heat}
    page = TEMPLATE
    for k, v in {
        "%%DATA%%": json.dumps(data),
        "%%METRICS%%": metrics, "%%SYSHEAD%%": "".join(f"<th class='num'>{s}</th>" for s in systems),
        "%%AB%%": ab_html, "%%LISTEN%%": "".join(listen), "%%REC%%": rec_rows, "%%RULES%%": rules,
        "%%HYB%%": hyb, "%%WINS%%": str(wins), "%%NUC%%": str(len(mx["use_cases"])),
        "%%P_GAP%%": f"{summ['Pipeline']['gap_ms_median'] / 1000:.1f}",
        "%%M_GAP%%": f"{summ['Moshi (base)']['gap_ms_median'] / 1000:.2f}",
        "%%R_GAP%%": f"{summ['Moshi RL']['gap_ms_median'] / 1000:.2f}",
        "%%P_CONTENT%%": f"{summ['Pipeline']['content_pass']}/{summ['Pipeline']['content_n']}",
        "%%M_CONTENT%%": f"{summ['Moshi (base)']['content_pass']}/{summ['Moshi (base)']['content_n']}",
        "%%R_CONTENT%%": f"{summ['Moshi RL']['content_pass']}/{summ['Moshi RL']['content_n']}",
        "%%P_COST%%": f"{mx['cost_per_min']['pipeline']:.4f}", "%%M_COST%%": f"{mx['cost_per_min']['moshi']:.4f}",
    }.items():
        page = page.replace(k, v)
    OUT.mkdir(exist_ok=True)
    (OUT / "report.html").write_text(page)
    print("wrote", OUT / "report.html")


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Pipeline vs full-duplex voice AI: what you gain, what you lose</title>
<style>
.viz-root{color-scheme:light;--surface-1:#fff;--page:#f9f9f9;--text-primary:#191919;--text-secondary:#666;
 --grid:#e7e7e7;--axis:#c2c2c2;--border:rgba(11,11,11,.10);--ok:#006c10;--bad:#dc3c3d;
 --series-1:#257de0;--series-2:#f47230;--series-3:#00b894;--series-4:#f2a600;--series-7:#6a4ce2;
 --h0:#cce3fd;--h1:#b6d5f8;--h2:#9dc8f7;--h3:#84b9f3;--h4:#6aabf1;--h5:#338ced;--h6:#2370cd;--h7:#1757ac;--h8:#0e3d7e;
 --hf0:#191919;--hf1:#191919;--hf2:#191919;--hf3:#191919;--hf4:#191919;--hf5:#fff;--hf6:#fff;--hf7:#fff;--hf8:#fff}
@media (prefers-color-scheme:dark){:root:where(:not([data-theme="light"])) .viz-root{color-scheme:dark;--surface-1:#191919;--page:#0b0b0b;
 --text-primary:#efefef;--text-secondary:#9c9c9c;--grid:#303030;--axis:#474747;--border:rgba(255,255,255,.10);--ok:#53c556;--bad:#eb6263;
 --series-1:#338ced;--series-2:#e76624;--series-3:#00a888;--series-4:#d28e05;--series-7:#9887ef;
 --h0:#0e3d7e;--h1:#0f4a96;--h2:#1757ac;--h3:#1b64be;--h4:#2370cd;--h5:#338ced;--h6:#6aabf1;--h7:#9dc8f7;--h8:#cce3fd;
 --hf0:#fff;--hf1:#fff;--hf2:#fff;--hf3:#fff;--hf4:#fff;--hf5:#fff;--hf6:#191919;--hf7:#191919;--hf8:#191919}}
:root[data-theme="dark"] .viz-root{color-scheme:dark;--surface-1:#191919;--page:#0b0b0b;
 --text-primary:#efefef;--text-secondary:#9c9c9c;--grid:#303030;--axis:#474747;--border:rgba(255,255,255,.10);--ok:#53c556;--bad:#eb6263;
 --series-1:#338ced;--series-2:#e76624;--series-3:#00a888;--series-4:#d28e05;--series-7:#9887ef;
 --h0:#0e3d7e;--h1:#0f4a96;--h2:#1757ac;--h3:#1b64be;--h4:#2370cd;--h5:#338ced;--h6:#6aabf1;--h7:#9dc8f7;--h8:#cce3fd;
 --hf0:#fff;--hf1:#fff;--hf2:#fff;--hf3:#fff;--hf4:#fff;--hf5:#fff;--hf6:#191919;--hf7:#191919;--hf8:#191919}
body{margin:0}
.viz-root{background:var(--page);color:var(--text-primary);font:15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif;min-height:100vh}
main{max-width:1040px;margin:0 auto;padding:32px 20px 80px}
h1{font-size:28px;line-height:1.2;margin:0 0 8px}h2{font-size:21px;margin:48px 0 8px}h3{font-size:16px;margin:24px 0 6px}h4{margin:0 0 2px;font-size:15px}
p{margin:6px 0 10px;max-width:72ch}.muted{color:var(--text-secondary)}.small{font-size:13px}
.card{overflow-x:auto;background:var(--surface-1);border:1px solid var(--border);border-radius:12px;padding:16px 18px;margin:12px 0}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px}
.tile .lbl{color:var(--text-secondary);font-size:13px}.tile .val{font-size:26px;font-weight:600;margin-top:2px}
.tile .sub{font-size:13px;color:var(--text-secondary)}
table{border-collapse:collapse;width:100%;font-size:14px}th,td{padding:7px 8px;border-bottom:1px solid var(--grid);text-align:left;vertical-align:top}
th{color:var(--text-secondary);font-weight:600;font-size:13px}td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
.legend{display:flex;gap:16px;flex-wrap:wrap;font-size:13px;color:var(--text-secondary);margin:4px 0 8px}
.sw{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px;vertical-align:-1px}
.s1{background:var(--series-1)}.s2{background:var(--series-2)}.s3{background:var(--series-3)}.s4{background:var(--series-4)}
.chart svg{display:block;width:100%;height:auto;overflow:visible}.chart text{fill:var(--text-secondary);font-size:12px}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:12px}@media(max-width:760px){.grid2{grid-template-columns:1fr}.aud-row{grid-template-columns:1fr!important}}
#tip{position:fixed;pointer-events:none;background:var(--surface-1);color:var(--text-primary);border:1px solid var(--border);
 border-radius:8px;padding:6px 9px;font-size:13px;box-shadow:0 4px 14px rgba(0,0,0,.15);display:none;z-index:9;max-width:280px}
.arch{display:flex;align-items:center;flex-wrap:wrap;gap:6px;margin:10px 0}
.box{border:1px solid var(--border);background:var(--page);border-radius:8px;padding:8px 10px;font-size:13px;text-align:center;min-width:92px}
.box b{display:block;font-size:14px}.arrow{color:var(--text-secondary)}
.duplex{display:grid;grid-template-columns:auto 1fr auto;gap:8px;align-items:center}
.stream{font-size:12px;color:var(--text-secondary);text-align:center}
.clip{border-top:1px solid var(--grid);padding:14px 0}.aud-row{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-top:8px}
.aud{background:var(--page);border-radius:8px;padding:8px}.aud-h{font-weight:600;font-size:13px;margin-bottom:4px}audio{width:100%;height:32px}
ul.notes{list-style:none;padding:0;margin:6px 0 0;font-size:12.5px}ul.notes li{margin:3px 0;padding-left:18px;position:relative}
ul.notes .mk{position:absolute;left:0;font-weight:700}ul.notes .ok .mk{color:var(--ok)}ul.notes .bad .mk{color:var(--bad)}
ul.notes .said{color:var(--text-secondary)}
.heat td.cell{text-align:center;font-variant-numeric:tabular-nums;font-weight:600;border:2px solid var(--surface-1);border-radius:6px;min-width:56px}
.heat td.best{outline:2px solid var(--text-primary);outline-offset:-4px}
.heat th{white-space:nowrap}.heat .rowh{white-space:normal}
.scale{display:flex;align-items:center;gap:6px;font-size:12px;color:var(--text-secondary);margin:6px 0}.scale i{display:inline-block;width:22px;height:10px;border-radius:2px}
details{margin:8px 0}summary{cursor:pointer;color:var(--text-secondary);font-size:13px}
code{font-size:13px;background:var(--page);padding:1px 4px;border-radius:4px}
</style></head>
<body><div class="viz-root"><main>
<p class="muted small">Hands-on lab · December 2026 · <a href="../README.md" style="color:inherit">README</a></p>
<h1>Pipeline vs full-duplex voice AI: what you gain, what you lose</h1>
<p>I built a classic voice pipeline (listen → transcribe → think → speak) and ran it against Kyutai's <b>Moshi</b>, a
full-duplex model that listens and talks at the same time, plus <b>Moshi RL</b>, a version trained for smoother turn-taking.
All three got the same 57 scripted phone calls on the same rented GPU, and were scored by the same referee.</p>

<div class="tiles">
 <div class="card tile"><div class="lbl">Reply gap as heard (median)</div><div class="val">%%P_GAP%% s vs %%M_GAP%% s</div>
  <div class="sub">Pipeline vs Moshi. Moshi RL: %%R_GAP%% s. Duplex feels human-fast.</div></div>
 <div class="card tile"><div class="lbl">Answers that were correct</div><div class="val">%%P_CONTENT%% vs %%M_CONTENT%%</div>
  <div class="sub">Pipeline vs Moshi. Moshi RL: %%R_CONTENT%%. The pipeline's brain is Claude.</div></div>
 <div class="card tile"><div class="lbl">Cost per minute (estimate)</div><div class="val">$%%P_COST%% vs $%%M_COST%%</div>
  <div class="sub">Pipeline shares a GPU; Moshi needs one GPU per call.</div></div>
</div>
<div class="card"><b>Bottom line.</b> Full-duplex wins the <i>feel</i> (instant replies, natural "mm-hm" handling) but today
it can't look things up, follow a persona or speak Hindi, and it gave a medicine dose when it shouldn't. The pipeline wins
every one of the %%NUC%% use cases I scored. But in %%WINS%% of them, a duplex model with an LLM-grade brain would win.
That hybrid is where the field is heading. Commercial live models (Google's Gemini 4 Live, OpenAI's GPT-Live) already
combine both on paper, at roughly 20–50× the pipeline's API cost. I haven't tested them on these clips (section 7).</div>

<h2>1 · How each one works</h2>
<div class="card"><h3 style="margin-top:0">Pipeline (cascaded): take turns, one stage after another</h3>
 <div class="arch"><div class="box"><b>Silero VAD</b>is the caller done? (500 ms silence)</div><span class="arrow">→</span>
  <div class="box"><b>Whisper small</b>speech → text</div><span class="arrow">→</span>
  <div class="box"><b>Understanding rules</b>digits, unfinished sentences</div><span class="arrow">→</span>
  <div class="box"><b>Claude Haiku 5.5</b>think, call tools</div><span class="arrow">→</span>
  <div class="box"><b>Kokoro-82M</b>text → speech, clause by clause</div></div>
 <p class="small muted">Every stage waits for the previous one, so the reply gap is the sum: end-of-turn wait (~0.5 s) +
 transcription + LLM first token + first audio. Barge-in: if the caller talks over the AI, it stops (v1) or ducks and
 checks whether it was just "mm-hm" (fix).</p></div>
<div class="card"><h3 style="margin-top:0">Full-duplex (Moshi): one model, always listening, always able to speak</h3>
 <div class="duplex"><div class="box"><b>Caller audio</b>in, every 80 ms</div>
  <div><div class="box" style="min-width:0"><b>Moshi 7B speech-text model</b>each 80 ms step: hear a frame, write a bit of
  "inner text", emit a frame of its own voice (or silence)</div><div class="stream">two audio streams at once: no "turns", no end-of-turn wait</div></div>
  <div class="box"><b>Moshi audio</b>out, every 80 ms</div></div>
 <p class="small muted">No transcription step and no separate LLM: the same network decides <i>what</i> to say and
 <i>when</i>. That makes it fast and natural, but there is no system prompt, no tool calling, and its knowledge is that of a
 7B model. Moshi RL is the same model further trained (reinforcement learning) for pauses, backchannels and interruptions.</p></div>

<h2>2 · The test</h2>
<p>57 scripted calls (42 synthetic callers with varied voices + 15 Hindi/Hinglish clips I recorded myself), each labelled
<b>before</b> running with what a good agent should do at each moment: <i>respond</i> (within 5 s), <i>stay silent</i> in a
thinking pause, <i>yield</i> when interrupted (stop within 1 s), or <i>keep talking</i> through a backchannel. 46 moments
also have an answer key (e.g. "1653", must not say a dose). A referee (Silero VAD on the recorded output) measures what
was actually heard. Clips are fed in real time; Moshi runs on an RTX 4090 at 30 ms per 80 ms step.</p>

<h2>3 · Results</h2>
<div class="card"><table><thead><tr><th>Metric</th>%%SYSHEAD%%</tr></thead><tbody>%%METRICS%%</tbody></table>
<p class="small muted">Recall = share of labelled moments where the system did the right thing. Content = answer key passed.</p></div>

<div class="grid2">
 <div class="card chart"><h3 style="margin-top:0">Turn-taking: did it do the right thing?</h3>
  <p class="small muted">Share of labelled moments handled correctly. Small n for the last two (6–9 moments).</p><div id="c-turn"></div></div>
 <div class="card chart"><h3 style="margin-top:0">Reply gap as heard (seconds)</h3>
  <p class="small muted">From the caller's last word to the AI's first sound. Humans: ~0.2 s.</p><div id="c-gap"></div></div>
 <div class="card chart"><h3 style="margin-top:0">Correct answers by question type</h3>
  <p class="small muted">Moshi knows facts but fails at reasoning, tools, personas and Hindi.</p><div id="c-content"></div></div>
 <div class="card chart"><h3 style="margin-top:0">My blind ratings (1–5)</h3>
  <p class="small muted">21 clips, systems shuffled and unlabelled; voices differ, so not perfectly blind.</p><div id="c-rate"></div></div>
</div>

<h3>Fixing the pipeline's weak spot: "mm-hm"</h3>
<p>In v1 the pipeline treated any sound over 250 ms as an interruption, so every "mm-hm" stopped it, and it then answered the
"mm-hm" as a new question. The fix: when the caller talks over the AI, <b>lower the AI's volume</b>, transcribe the overlap and
<b>stop only for real interruption words</b> ("wait", "stop", a question, &gt;3 words) or voiced speech over 0.9 s.
A/B on the 16 interruption and backchannel clips, same machine, only the rule changed:</p>
<div class="card">%%AB%%</div>

<h2>4 · Listen</h2>
<p>Same caller, three systems. Each player has the caller and the AI mixed together. Under each one: what the referee scored.</p>
<div class="card">%%LISTEN%%</div>

<h2>5 · Which architecture for which use case?</h2>
<p>Each use case got a 1–5 "how much does it need this" score for 7 capabilities. I reviewed these scores before computing.
Each system got a 1–5 score per capability from the measurements above. Fit = weighted average.</p>
<div class="card chart"><h3 style="margin-top:0">System capability scores</h3><div id="h-cap"></div>
<details><summary>How each capability score is computed</summary><ul class="small">%%RULES%%</ul></details>
<details><summary>Why the hybrid scores what it does (reasoned, not measured)</summary><ul class="small">%%HYB%%</ul></details></div>
<div class="card chart"><h3 style="margin-top:0">Fit per use case (outlined = best measured system)</h3><div id="h-fit"></div>
<p class="small muted">"Duplex + LLM brain (what-if)" = Moshi's best measured turn-taking + the pipeline's answer quality, tools
and Hindi, at Moshi's GPU cost. It is optimistic: nobody here has built it yet.</p></div>
<div class="card"><table><thead><tr><th>Use case</th><th>Best (measured)</th><th class="num">Fit</th><th>Runner-up</th>
<th>Deciding capability</th><th>What would change it</th></tr></thead><tbody>%%REC%%</tbody></table></div>

<h2>6 · How Moshi could do better, and what it would take</h2>
<p class="small muted">Desk research, 12 Dec 2026: papers, model cards and vendor docs, linked inline. None of these fixes was tested on our clips.</p>
<div class="card"><p><b>Our results match an independent leaderboard.</b> Artificial Analysis scores Moshi 4.4% on spoken reasoning
(Big Bench Audio) and 61% on its Full-Duplex-Bench subset (<a href="https://artificialanalysis.ai/speech-to-speech">AA</a>).
So weak reasoning and patchy turn-taking come from the model, not our setup. One setup issue is ours, though:</p>
<p><b>⚠ We skipped a step from the Moshi RL model card.</b> The authors prepend <b>3 s of silence</b> to the input audio in all their
experiments, so the model can say its opening phrase before the caller talks
(<a href="https://huggingface.co/kyutai/moshika-rl-seamless">model card</a>). Our clips start after 0.5 s. That may explain
"greets first in 57/57 clips", some early overlaps, and why Moshi RL never yielded here (0/5), while Kyutai's paper reports full
take-over after interruptions (0.92 → 1.00) and interruption latency of 1.38 → 0.41 s
(<a href="https://arxiv.org/abs/2606.11167">RL paper</a>). <b>Treat the Moshi RL turn-taking numbers as a lower bound</b> until
re-run with the lead-in (≈1 h on the GPU, ≈$1).</p></div>

<div class="card"><table><thead><tr><th>#</th><th>Fix</th><th>What it changes</th><th>What it takes</th></tr></thead><tbody>
<tr><td>1</td><td><b>Run settings</b>: 3 s silence lead-in; keep temperature 0.4 (0.8 was worse in our test)</td><td>Greeting/overlap behaviour; fair RL numbers. Not reasoning, tools or Hindi.</td><td>Hours, ≈$1 of GPU</td></tr>
<tr><td>2</td><td><b>Persona prompt</b>: NVIDIA <a href="https://research.nvidia.com/labs/adlr/personaplex">PersonaPlex</a> (Moshi-based, 7B) adds a text role prompt + voice prompt; Kyutai also ships a <i>personaplex-rl-seamless</i></td><td>Clinic/guardrail-type cases; NVIDIA reports pause handling 60.6 vs Moshi 1.8; best Full-Duplex-Bench v2 in Kyutai's paper</td><td>Hours (same server). NVIDIA Open Model License; RL variant's licence unverified</td></tr>
<tr><td>3</td><td><b>Knowledge via retrieval</b>: <a href="https://github.com/kyutai-labs/moshi-rag">MoshiRAG</a> (Apr 2026): Moshi emits a retrieve token, a text LLM or web search answers, Moshi keeps talking</td><td>TriviaQA 22.8% → 69.6% (Gemma 3 27B) / 78.2% (GPT-4.1) (<a href="https://arxiv.org/abs/2604.12928">paper</a>)</td><td>Days; +~1 s before the key content; second GPU or an LLM API; degrades if retrieval &gt;3 s. Not tool calling</td></tr>
<tr><td>4</td><td><b>Tools</b>: no Moshi option. The open alternative is <a href="https://huggingface.co/nvidia/NVIDIA-NemotronLabs-VoiceChat-11B">NVIDIA NemotronLabs VoiceChat 11B</a> (Aug 2026), which speaks an "on hold" line while a tool runs</td><td>Order lookups become possible. Full-Duplex-Bench v3: right tool 82.5%, right arguments 42.2%, pass@1 33%</td><td>Weeks; A100/H100-class GPU; English only</td></tr>
<tr><td>5</td><td><b>Hindi</b>: <a href="https://huggingface.co/JoshTalksAI/Human-1">Human-1</a> (Josh Talks): Moshi retrained on ~26k h of Hindi conversation</td><td>Hindi duplex at research quality (~53% of replies judged appropriate); Hinglish not documented (<a href="https://arxiv.org/abs/2604.23295">paper</a>)</td><td>Hours to test (CC-BY-4.0). Building our own: thousands of hours of stereo Hindi + 8×H100</td></tr>
<tr><td>6</td><td><b>Fine-tune on our own calls</b> (<a href="https://github.com/kyutai-labs/moshi-finetune">moshi-finetune</a>, LoRA)</td><td>Could teach "stop on wait/ruko" and our persona</td><td>Weeks; stereo call recordings with transcripts; H100 (~40 GB peak); data size undocumented</td></tr>
<tr><td>7</td><td><b>Our own RL</b> for yielding</td><td>Targets the 0% yield directly</td><td>Very high: Kyutai used 32 H100s + hand-built rewards</td></tr>
<tr><td>8</td><td><b>Cheaper serving</b> (q8 Rust/candle server, L4-class GPU)</td><td>Cost only (Kyutai: ~200 ms latency on an L4). Several calls per GPU is not documented for Moshi</td><td>Days</td></tr>
<tr><td>9</td><td><b>Bigger brain, duplex behaviour</b>: convert a strong LLM into a duplex model (e.g. <a href="https://arxiv.org/abs/2610.17124">D2</a> on Qwen3-Omni: 99.2% turn-taking; frozen-LLM adapters, <a href="https://arxiv.org/abs/2611.14774">2611.14774</a>)</td><td>The real fix for reasoning + timing together</td><td>Research stage; released weights not confirmed. Watch, don't build</td></tr>
</tbody></table>
<p class="small"><b>Bottom line.</b> Fixes 1–3 make Moshi a better demo. Matching the commercial live models on reasoning, tools and Hindi
means a different design, one that <i>delegates</i> thinking to a text LLM, not a tuned Moshi. Kyutai's own product voice stack,
<a href="https://kyutai.org/unmute/">Unmute</a>, is in fact a pipeline (streaming STT with semantic end-of-turn → any LLM → streaming TTS).</p></div>

<h2>7 · Commercial live models: could they beat both?</h2>
<div class="card"><p>Vendors now sell "live" speech models. Two kinds:</p>
<ul><li><b>Truly full-duplex</b> (listens while it talks, can backchannel): OpenAI's <a href="https://openai.com/index/introducing-gpt-live-1-in-the-api/">GPT-Live-1</a>
(API, Sep 2026; now <code>gpt-live-1.1</code>). It hands reasoning and tools to a backend model.</li>
<li><b>Speech-to-speech but turn-based</b> (voice activity detection decides turns; the caller can barge in): Google <a href="https://blog.google/innovation-and-ai/models-and-research/gemini-models/gemini-4-live-gemini-4-live-translate/">Gemini 4 Live</a>
(preview since 2 Dec 2026), OpenAI GPT-Realtime-2.1, Amazon Nova 2.5 Sonic. Google doesn't call Gemini Live full-duplex and doesn't document backchannels.</li></ul>
<table><thead><tr><th>Model</th><th>Full-duplex?</th><th>Tools / prompt</th><th>Hindi</th><th>First audio</th><th>$/min (12 Dec 2026)</th><th>Independent scores (AA)</th></tr></thead><tbody>
<tr><td><b>Gemini 4 Live</b> (Google, preview)</td><td>Turn-based (VAD + barge-in)</td><td>Yes / yes; tools run in background</td><td>Listed (hi) in Live API</td><td>0.39 s (Google)</td><td>$0.005 in + $0.018 out ≈ ≤$0.023 + text tokens (<a href="https://aistudio.google.com/docs/pricing">pricing</a>)</td><td>reasoning 97.9%, duplex subset 95.6%</td></tr>
<tr><td><b>GPT-Live-1.1</b> (OpenAI)</td><td><b>Yes</b></td><td>Yes (delegated to backend) / short prompt</td><td>Not documented</td><td>~1.2–1.3 s (AA, v1)</td><td>$0.05 active + backend model</td><td>reasoning ~89–90%, duplex ~95–97%</td></tr>
<tr><td>GPT-Realtime-2.1 (OpenAI)</td><td>Turn-based</td><td>Yes / yes</td><td>Not documented</td><td>1.21 s (AA)</td><td>$32 / $64 per 1M audio tokens</td><td>95.8%, 95.7%</td></tr>
<tr><td>Nova 2.5 Sonic (Amazon)</td><td>Not claimed</td><td>Yes / yes</td><td>hi-IN + en-IN (Nova 2), code-switching</td><td>1.14 s (AA, Nova 2.0)</td><td>Unverified (AWS page didn't render)</td><td>n/a</td></tr>
<tr><td>Eleven Realtime v1 (ElevenLabs)</td><td>Not documented</td><td>Yes (vendor) / unverified</td><td>Unconfirmed</td><td>0.57–0.62 s (AA)</td><td>$0.08 + tokens</td><td>Max: 98.8%, 94.1%</td></tr>
<tr><td>Sarvam Voice Agents</td><td>Pipeline (inferred)</td><td>Custom tools (Enterprise)</td><td><b>11 Indian languages, code-mixed</b></td><td>n/a</td><td>₹3.00–3.50 all-in</td><td>n/a</td></tr>
<tr><td><i>Our pipeline / Moshi (for scale)</i></td><td>No / yes</td><td>Yes / no</td><td>Yes / no</td><td>2.4 s / 0.08 s heard</td><td>~$0.001 / ~$0.012</td><td>Moshi: 4.4%, 61%</td></tr>
</tbody></table>
<p class="small muted">AA = <a href="https://artificialanalysis.ai/speech-to-speech">Artificial Analysis</a> speech-to-speech leaderboard: Big Bench Audio (spoken reasoning) and a Full-Duplex-Bench subset, on their own harness, not our clips. Vendor latencies are vendor claims.</p>
<p><b>Could they beat both of our systems?</b> On paper, yes, on almost every axis: near-pipeline reasoning (90–98%), near-duplex turn-taking
(~95%), tools and prompts, and first audio in 0.4–1.3 s against our 2.4 s. They do it the same way as the hybrid idea above:
a fast speech front with a smart text brain behind it. <b>Three caveats for an Indian product:</b></p>
<ul><li><b>Hinglish is undocumented everywhere</b> except Sarvam; Hindi is listed for Gemini Live and Nova only. Our Hinglish clips would be the real test.</li>
<li><b>Price:</b> about $0.02–0.05+/min against our pipeline's ~$0.001 in API cost. That's 20–50× for high-volume support or collections.</li>
<li><b>Control:</b> a closed model you can't fine-tune, and data leaves to the vendor (Nova has no Indian region).</li></ul>
<p><b>Cheapest next experiment:</b> run the same 57 clips through Gemini 4 Live and GPT-Live-1.1 with the same referee. Rough
estimate: ~20 min of audio each, ≈$0.50 (Gemini) and ≈$1 plus backend tokens (GPT-Live). This needs your approval first.</p></div>

<h2>8 · Where hybrids are heading</h2>
<div class="card"><p>The two architectures fail in opposite ways. The pipeline is <b>smart but turn-based</b>: it jumps into pauses
or feels slow, and needs hand-made rules for "mm-hm". Duplex is <b>socially fluent but shallow</b>: instant timing, but no
tools, no prompt, and invented facts. The obvious next step is to combine them:</p>
<ul><li><b>Duplex front, LLM back end.</b> A full-duplex model handles timing, backchannels and fillers, and hands real
questions to a text LLM with tools and a system prompt (Kyutai's MoshiRAG is one example). The hard part is the hand-off:
what the voice says while the LLM thinks, and saying the LLM's answer faithfully.</li>
<li><b>Commercial live models already do this</b> (section 7): GPT-Live-1.1 is full-duplex and delegates to a backend
model; Gemini 4 Live acknowledges the caller at once and runs tools in the background. Not tested on our clips yet.</li>
<li><b>Pipelines borrowing duplex tricks</b>: semantic end-of-turn detection instead of fixed silence (my "understanding
rules" are a hand-made version), backchannel classification (the duck-and-check fix), and streaming every stage.
This is the cheapest path today.</li></ul>
<p>In this matrix, a duplex model with an LLM-grade brain would take the latency-heavy use cases (companion, tutor, NPCs, in-car).
The pipeline keeps the cost-sensitive, scripted, high-volume ones unless duplex gets cheaper per call.</p></div>

<h2>9 · Limitations: read before quoting numbers</h2>
<div class="card"><ul>
<li><b>Moshi runs had no 3 s silence lead-in</b>, which the Moshi RL authors use in all their experiments (section 6): its turn-taking numbers are likely a lower bound.</li>
<li>One random seed per Moshi run, 57 clips, and only 6–9 interruption/backchannel moments per system: the turn-taking numbers are directional.</li>
<li>Pipeline = one config (500 ms end-of-turn, Claude Haiku 5.5, Whisper small, Kokoro). Moshi sampling temperature 0.4 (Kyutai's default is 0.8; 0.4 looked better in a one-clip test), not tuned further.</li>
<li>Blind ratings: one rater (me), 21 clips, and not fully blind because each system has a recognisable voice. No LLM judge.</li>
<li>Live sessions: 5 pipeline chats + Moshi RL chats over a ~430 ms India→EU link; Moshi base was not tested live, and the live Moshi recorder saved nothing, so live chats are notes, not data.</li>
<li>The backchannel A/B ran on a Mac with the Mac speech builds, not the GPU, so only its turn-taking numbers are compared.</li>
<li>Costs are estimates: the RunPod price varies ($0.34–0.89/h), and "20 pipeline calls per GPU" is not measured.</li>
<li>Use-case requirement scores are product judgment (mine); the hybrid row is reasoned, not measured.</li>
<li>Moshi RL (moshika-rl-seamless) outputs are CC BY-NC: fine for this non-commercial portfolio.</li></ul></div>

<h2>10 · Reproduce</h2>
<div class="card small"><code>scripts/cloud/run_all.sh v1</code> (on the GPU pod) → <code>uv run python evals/score.py runs/v1</code> →
<code>scripts/build_report.sh</code>. Config overrides: <code>--set pipeline.vad.end_of_turn_silence_ms=300</code>.</div>
</main><div id="tip"></div></div>

<script>
const D = %%DATA%%;
const NS = "http://www.w3.org/2000/svg";
const tip = document.getElementById("tip");
function el(t, a = {}, p) { const e = document.createElementNS(NS, t); for (const k in a) e.setAttribute(k, a[k]); if (p) p.appendChild(e); return e; }
function fmt(v, f) { if (v == null) return "n/a"; return f === "pct" ? Math.round(v * 100) + "%" : f === "s" ? v.toFixed(2) + " s" : v.toFixed(1); }
function showTip(ev, html) { tip.innerHTML = html; tip.style.display = "block";
  const x = Math.min(ev.clientX + 12, innerWidth - tip.offsetWidth - 8); tip.style.left = x + "px"; tip.style.top = (ev.clientY + 12) + "px"; }
function hideTip() { tip.style.display = "none"; }
function niceMax(m) { const st = m / 4, p = Math.pow(10, Math.floor(Math.log10(st))); for (const s of [1, 2, 2.5, 5, 10]) if (s * p >= st) return 4 * s * p; }

function bars(id, d) {
  const host = document.getElementById(id);
  const legend = document.createElement("div"); legend.className = "legend";
  d.series.forEach((s, i) => legend.insertAdjacentHTML("beforeend", `<span><span class="sw s${i + 1}"></span>${s.name}</span>`));
  host.appendChild(legend);
  const W = 460, H = 230, m = { l: 40, r: 6, t: 8, b: 44 };
  const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "img" }, host);
  const vals = d.series.flatMap(s => s.values).filter(v => v != null);
  const max = d.max || niceMax(Math.max(...vals) * 1.05);
  const y = v => m.t + (H - m.t - m.b) * (1 - v / max);
  const nt = d.ticks || 4;
  for (let i = 0; i <= nt; i++) { const v = max * i / nt, yy = y(v);
    el("line", { x1: m.l, x2: W - m.r, y1: yy, y2: yy, stroke: i ? "var(--grid)" : "var(--axis)", "stroke-width": 1 }, svg);
    const t = el("text", { x: m.l - 6, y: yy + 4, "text-anchor": "end" }, svg); t.textContent = d.fmt === "pct" ? Math.round(v * 100) + "%" : (d.fmt === "s" ? v.toFixed(1) : v); }
  const band = (W - m.l - m.r) / d.categories.length, n = d.series.length;
  const bw = Math.min(22, (band * 0.7 - 2 * (n - 1)) / n);
  d.categories.forEach((c, ci) => {
    const x0 = m.l + band * ci + (band - (n * bw + 2 * (n - 1))) / 2;
    const words = String(c).split(" "), lines = []; let cur = "";
    words.forEach(w => { if ((cur + " " + w).trim().length > 16) { lines.push(cur); cur = w; } else cur = (cur + " " + w).trim(); }); lines.push(cur);
    lines.forEach((ln, li) => { const t = el("text", { x: m.l + band * ci + band / 2, y: H - m.b + 16 + li * 13, "text-anchor": "middle" }, svg); t.textContent = ln; });
    d.series.forEach((s, si) => {
      const v = s.values[ci]; const x = x0 + si * (bw + 2);
      if (v == null) return;
      if (v === 0) { const z = el("text", { x: x + bw / 2, y: y(0) - 5, "text-anchor": "middle" }, svg); z.textContent = "0"; }
      const top = y(v), base = y(0), h = Math.max(0, base - top), r = Math.min(4, h);
      const p = el("path", { d: `M${x},${base}V${top + r}Q${x},${top} ${x + r},${top}H${x + bw - r}Q${x + bw},${top} ${x + bw},${top + r}V${base}Z`,
        style: `fill:var(--series-${si + 1})` }, svg);
      const hit = el("rect", { x: x - 1, y: m.t, width: bw + 2, height: H - m.t - m.b, fill: "transparent", tabindex: 0 }, svg);
      const html = `<b>${s.name}</b><br>${c}: ${fmt(v, d.fmt)}${s.labels ? " (" + s.labels[ci] + ")" : ""}`;
      hit.addEventListener("mousemove", e => showTip(e, html)); hit.addEventListener("mouseleave", hideTip);
      hit.addEventListener("focus", e => { const b = hit.getBoundingClientRect(); showTip({ clientX: b.right, clientY: b.top }, html); });
      hit.addEventListener("blur", hideTip);
    });
  });
}

function heat(id, d, markBest) {
  const host = document.getElementById(id);
  const all = d.values.flat();
  const bin = v => Math.max(0, Math.min(8, Math.round((v - 1) / 4 * 8)));
  let h = `<div class="scale">1 (weak) ${[0,1,2,3,4,5,6,7,8].map(i => `<i style="background:var(--h${i})"></i>`).join("")} 5 (strong)</div>`;
  h += `<div style="overflow-x:auto"><table class="heat"><thead><tr><th></th>${d.cols.map(c => `<th style="text-align:center">${c.replace("_", " ")}</th>`).join("")}</tr></thead><tbody>`;
  d.values.forEach((row, ri) => {
    const measured = row.slice(0, d.cols.length).map((v, ci) => (/reasoned|what-if/.test(d.cols[ci]) ? -1 : v));
    const best = markBest ? measured.indexOf(Math.max(...measured)) : -1;
    const rn = d.rows[ri], note = d.notes[rn] ? `<div class="muted small">${d.notes[rn]}</div>` : "";
    h += `<tr><td class="rowh">${rn}${note}</td>` + row.map((v, ci) => { const b = bin(v);
      return `<td class="cell${ci === best ? " best" : ""}" tabindex="0" data-tip="<b>${rn}</b><br>${d.cols[ci].replace("_", " ")}: ${(+v).toFixed(2)}" style="background:var(--h${b});color:var(--hf${b})">${(+v).toFixed(v % 1 ? (markBest ? 2 : 1) : 0)}</td>`; }).join("") + "</tr>";
  });
  host.innerHTML = h + "</tbody></table></div>";
  host.querySelectorAll("td.cell").forEach(c => { c.addEventListener("mousemove", e => showTip(e, c.dataset.tip)); c.addEventListener("mouseleave", hideTip); });
}

bars("c-turn", D.turn); bars("c-gap", D.gap); bars("c-content", D.content); bars("c-rate", D.rate);
heat("h-cap", D.capHeat, false); heat("h-fit", D.fitHeat, true);
</script></body></html>
"""

if __name__ == "__main__":
    main()
