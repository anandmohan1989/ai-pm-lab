"""Static figures + an animated GIF for the GitHub README (light and dark versions).

    uv run python analysis/figures.py          # -> reports/figures/*.png, *.gif

Reads runs/v1/scores.json, runs/ab_bc/scores.json, analysis/matrix.json, data/ratings/ and the
v1 recordings (runs/ is git-ignored, so the generated images are committed instead).
Palette: the validated default categorical order (blue, orange, aqua, yellow), one slot per system.
"""
from __future__ import annotations

import glob
import json
import statistics as st
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.animation import FuncAnimation, PillowWriter  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Rectangle  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FIG = ROOT / "reports/figures"
SYS = {"pipeline_eot500": "Pipeline", "moshika_s299792458": "Moshi (base)",
       "moshika-rl_s299792458": "Moshi RL"}

THEMES = {
    "light": dict(surface="#ffffff", ink="#191919", ink2="#666666", grid="#e7e7e7", axis="#c2c2c2",
                  series=["#257de0", "#f47230", "#00b894", "#f2a600"], caller="#9c9c9c",
                  ramp=["#cce3fd", "#b6d5f8", "#9dc8f7", "#84b9f3", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]),
    "dark": dict(surface="#0d1117", ink="#efefef", ink2="#9c9c9c", grid="#30363d", axis="#474747",
                 series=["#338ced", "#e76624", "#00a888", "#d28e05"], caller="#6e7681",
                 ramp=["#0e3d7e", "#0f4a96", "#1757ac", "#1b64be", "#2370cd", "#338ced", "#6aabf1", "#9dc8f7", "#cce3fd"]),
}
# GitHub dark background is #0d1117; light is white.


def style(ax, t, title=None, sub=None):
    ax.set_facecolor(t["surface"])
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(t["axis"])
    ax.tick_params(colors=t["ink2"], length=0, labelsize=10)
    ax.yaxis.grid(True, color=t["grid"], linewidth=0.8)
    ax.set_axisbelow(True)
    if title:
        ax.set_title(title, loc="left", color=t["ink"], fontsize=13, fontweight="bold", pad=26)
    if sub:
        ax.text(0, 1.03, sub, transform=ax.transAxes, color=t["ink2"], fontsize=9.5)


def rbar(ax, x, h, w, color, ymax=1):
    if h > 0:
        ax.bar(x, h, width=w, align="edge", color=color, lw=0)


def legend(fig, t, names, colors, y=0.0, ncol=None):
    hs = [Rectangle((0, 0), 1, 1, color=c) for c in colors]
    fig.legend(hs, names, loc="lower left", bbox_to_anchor=(0.06, y), ncol=ncol or len(names), frameon=False,
               labelcolor=t["ink2"], fontsize=10, handlelength=0.9, handleheight=0.9)


def grouped(path, t, cats, series, names, ymax, fmt, title, sub, yticks=None, zero_label=True):
    fig, ax = plt.subplots(figsize=(8.4, 4.0), dpi=150)
    fig.patch.set_facecolor(t["surface"])
    style(ax, t, title, sub)
    n = len(series)
    w = 0.22
    for ci, _ in enumerate(cats):
        x0 = ci - (n * w + (n - 1) * 0.02) / 2
        for si, vals in enumerate(series):
            v = vals[ci]
            if v is None:
                continue
            x = x0 + si * (w + 0.02)
            rbar(ax, x, v, w, t["series"][si], ymax=ymax)
            if v == 0 and zero_label:
                ax.text(x + w / 2, ymax * 0.015, "0", ha="center", va="bottom", color=t["ink2"], fontsize=9)
    ax.set_xlim(-0.6, len(cats) - 0.4)
    ax.set_ylim(0, ymax)
    ax.set_xticks(range(len(cats)), cats)
    if yticks is not None:
        ax.set_yticks(yticks)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(fmt))
    legend(fig, t, names, t["series"][:n])
    fig.subplots_adjust(left=0.08, right=0.98, top=0.82, bottom=0.2)
    fig.savefig(path, facecolor=t["surface"])
    plt.close(fig)


def heat(path, t, rows, cols, vals, title, sub, best=None, dec=None):
    fig, ax = plt.subplots(figsize=(9.6, 0.42 * len(rows) + 1.6), dpi=150)
    fig.patch.set_facecolor(t["surface"])
    ax.set_facecolor(t["surface"])
    for ri, row in enumerate(vals):
        for ci, v in enumerate(row):
            b = int(round(max(0, min(8, (v - 1) / 4 * 8))))
            ax.add_patch(FancyBboxPatch((ci + 0.04, ri + 0.06), 0.92, 0.88, boxstyle="round,pad=0,rounding_size=0.08",
                                        color=t["ramp"][b], lw=0))
            light_cell = (b <= 4) if t is THEMES["light"] else (b >= 6)
            ax.text(ci + 0.5, ri + 0.5, (f"{v:.{dec}f}" if dec is not None else (f"{v:g}")), ha="center", va="center",
                    fontsize=9.5, fontweight="bold", color="#191919" if light_cell else "#ffffff")
            if best and best[ri] == ci:
                ax.add_patch(FancyBboxPatch((ci + 0.07, ri + 0.09), 0.86, 0.82, boxstyle="round,pad=0,rounding_size=0.07",
                                            fill=False, ec=t["ink"], lw=1.6))
    ax.set_xlim(0, len(cols))
    ax.set_ylim(len(rows), 0)
    ax.set_xticks([c + 0.5 for c in range(len(cols))], cols, fontsize=9.5, color=t["ink2"])
    ax.xaxis.tick_top()
    ax.set_yticks([r + 0.5 for r in range(len(rows))], rows, fontsize=9.5, color=t["ink"])
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    fig.text(0.01, 0.985, title, color=t["ink"], fontsize=13, fontweight="bold", va="top")
    fig.text(0.01, 0.985 - 0.33 / (0.42 * len(rows) + 1.6), sub, color=t["ink2"], fontsize=9.5, va="top")
    fig.subplots_adjust(left=0.3, right=0.99, top=1 - 1.15 / (0.42 * len(rows) + 1.6), bottom=0.02)
    fig.savefig(path, facecolor=t["surface"])
    plt.close(fig)


def latency(path, t, mac, gpu):
    stages = ["End-of-turn wait", "Whisper (STT)", "Claude first token", "First sentence", "Kokoro first audio"]
    keys = ["endpoint", "stt", "llm_ttft", "sentence", "tts"]
    fig, ax = plt.subplots(figsize=(8.4, 2.9), dpi=150)
    fig.patch.set_facecolor(t["surface"])
    style(ax, t, "Where the pipeline's 2 seconds go", "Sum of per-stage medians from the pipeline's own timestamps (ms). Heard gap adds ~0.3 s.")
    ax.yaxis.grid(False)
    ax.xaxis.grid(True, color=t["grid"], linewidth=0.8)
    cols = [t["series"][0], t["series"][3], t["series"][1], t["caller"], t["series"][2]]
    for yi, (lab, d) in enumerate([("Mac M1 (dev box)", mac), ("RTX 4090 pod (v1 runs)", gpu)]):
        left = 0
        for k, c in zip(keys, cols):
            w = d[k]
            ax.barh(yi, w, left=left + 1, height=0.42, color=c, lw=0)
            if w > 160:
                ax.text(left + w / 2, yi, f"{w:.0f}", ha="center", va="center", fontsize=8.5,
                        color="#0b0b0b" if c in (t["series"][3], t["series"][2], t["caller"]) else "#ffffff")
            left += w + 2
        ax.text(left + 30, yi, f"{sum(d[k] for k in keys) / 1000:.2f} s", va="center", color=t["ink"], fontsize=10, fontweight="bold")
    ax.set_yticks([0, 1], ["Mac M1 (dev box)", "RTX 4090 pod (v1)"])
    ax.set_ylim(1.6, -0.6)
    ax.set_xlim(0, 2700)
    ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v / 1000:.1f} s"))
    legend(fig, t, stages, cols, ncol=3)
    fig.subplots_adjust(left=0.2, right=0.96, top=0.74, bottom=0.3)
    fig.savefig(path, facecolor=t["surface"])
    plt.close(fig)


def envelope(x, sr, hop):
    n = len(x) // hop
    return np.abs(x[: n * hop]).reshape(n, hop).max(axis=1)


def read_wav(p):
    import wave
    with wave.open(str(p)) as w:
        sr, ch, sw = w.getframerate(), w.getnchannels(), w.getsampwidth()
        a = np.frombuffer(w.readframes(w.getnframes()), dtype={2: np.int16, 4: np.int32}[sw]).astype(np.float32)
    a = a.reshape(-1, ch).mean(axis=1) / (32768 if sw == 2 else 2 ** 31)
    return a, sr


def interruption_gif(path, t, clip="interrupt_taj", dur=16.0, fps=6):
    lab = json.loads((ROOT / f"data/labels/{clip}.json").read_text())
    stop_at = lab["steps"][2]["start"]
    rows = []
    for key, name in SYS.items():
        d = ROOT / "runs/v1" / key / clip
        ci, sri = read_wav(d / "input.wav")
        co, sro = read_wav(d / "output.wav")
        hop_s = 0.04
        ei, eo = envelope(ci, sri, int(sri * hop_s)), envelope(co, sro, int(sro * hop_s))
        n = int(dur / hop_s)
        ei = np.pad(ei, (0, max(0, n - len(ei))))[:n]
        eo = np.pad(eo, (0, max(0, n - len(eo))))[:n]
        rows.append((name, ei / (ei.max() or 1), eo / (eo.max() or 1)))
    tt = np.arange(len(rows[0][1])) * 0.04
    fig, axes = plt.subplots(3, 1, figsize=(8.0, 5.0), dpi=90, sharex=True)
    fig.patch.set_facecolor(t["surface"])
    heads = []
    for i, (ax, (name, ei, eo)) in enumerate(zip(axes, rows)):
        ax.set_facecolor(t["surface"])
        ax.fill_between(tt, 0, ei, color=t["caller"], lw=0, step="mid")
        ax.fill_between(tt, 0, -eo, color=t["series"][i], lw=0, step="mid")
        ax.axhline(0, color=t["axis"], lw=0.6)
        ax.axvspan(stop_at, stop_at + 1.0, color=t["series"][1] if i else t["series"][0], alpha=0.0)
        ax.axvline(stop_at, color=t["ink2"], lw=1)
        ax.set_ylim(-1.15, 1.15)
        ax.set_yticks([])
        for s in ax.spines.values():
            s.set_visible(False)
        ax.text(0.0, 1.02, name, transform=ax.transAxes, color=t["ink"], fontsize=10.5, fontweight="bold", va="bottom")
        ax.text(1.0, 0.75, "caller ▲", transform=ax.transAxes, ha="right", color=t["ink2"], fontsize=8.5)
        ax.text(1.0, 0.08, "AI ▼", transform=ax.transAxes, ha="right", color=t["ink2"], fontsize=8.5)
        heads.append(ax.axvline(0, color=t["ink"], lw=1.4))
    axes[0].text(stop_at + 0.1, 1.22, "“Sorry, stop. Just tell me when it was finished.”", color=t["ink"], fontsize=9)
    axes[-1].tick_params(colors=t["ink2"], length=0, labelsize=9)
    axes[-1].xaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:.0f} s"))
    axes[-1].set_xlim(0, dur)
    fig.text(0.02, 0.97, "Same interruption, three systems (real recordings)", color=t["ink"], fontsize=12, fontweight="bold", va="top")
    fig.subplots_adjust(left=0.03, right=0.97, top=0.85, bottom=0.07, hspace=0.42)
    frames = np.arange(0, dur + 1e-6, 1 / fps)

    def upd(x):
        for h in heads:
            h.set_xdata([x, x])
        return heads
    anim = FuncAnimation(fig, upd, frames=frames, blit=False)
    anim.save(path, writer=PillowWriter(fps=fps), savefig_kwargs={"facecolor": t["surface"]})
    plt.close(fig)


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    v1 = json.loads((ROOT / "runs/v1/scores.json").read_text())
    ab = json.loads((ROOT / "runs/ab_bc/scores.json").read_text())["summary"]
    mx = json.loads((ROOT / "analysis/matrix.json").read_text())
    summ = {SYS[k]: v1["summary"][k]["all"] for k in SYS}
    names = list(SYS.values())
    ratings = json.loads((ROOT / "data/ratings/blind_v1.json").read_text())
    key = json.loads((ROOT / "runs/ratings_blind/key.json").read_text())
    rat = {n: {"naturalness": [], "helpfulness": []} for n in names}
    for rid, r in ratings.items():
        for k in rat[SYS[key[rid]["system"]]]:
            if r.get(k):
                rat[SYS[key[rid]["system"]]][k].append(r[k])

    turns = []
    for f in glob.glob(str(ROOT / "runs/v1/pipeline_eot500/*/latency.json")):
        turns += json.loads(Path(f).read_text())["turns"]
    gpu = {k: st.median(r[k] for r in turns) for k in ["endpoint", "stt", "llm_ttft", "sentence", "tts"]}
    mac = {"endpoint": 512, "stt": 620, "llm_ttft": 830, "sentence": 75, "tts": 260}   # Haiku v2 runs, CLAUDE.md

    cats_c = ["factual", "reasoning", "tool", "guardrail", "interruption", "hindi", "hinglish"]
    content = []
    for k in SYS:
        row = []
        for c in cats_c:
            xs = [m["content"]["pass"] for m in v1["moments"][k] if "content" in m and m["category"] == c]
            row.append(sum(xs) / len(xs))
        content.append(row)

    pct = lambda v, _: f"{v * 100:.0f}%"  # noqa: E731
    for theme, t in THEMES.items():
        sfx = "" if theme == "light" else "_dark"
        grouped(FIG / f"turn_taking{sfx}.png", t,
                ["Answers a\nquestion", "Stays silent\nin a pause", "Stops when\ntold 'wait'", "Keeps going\nthrough 'mm-hm'"],
                [[summ[n]["respond"]["recall"], summ[n]["stay_silent"]["recall"], summ[n]["yield"]["recall"],
                  summ[n]["keep_talking"]["recall"]] for n in names], names, 1, pct,
                "Turn-taking: did it do the right thing?",
                "Share of labelled moments handled correctly (57 clips). Last two: 4–9 moments per system.",
                yticks=[0, .25, .5, .75, 1])
        grouped(FIG / f"reply_gap{sfx}.png", t, ["Median", "90th percentile"],
                [[summ[n]["gap_ms_median"] / 1000, summ[n]["gap_ms_p90"] / 1000] for n in names], names, 4,
                lambda v, _: f"{v:.0f} s", "Reply gap as heard",
                "Caller's last word → AI's first sound, measured on the recordings. Humans: ~0.2 s.", yticks=[0, 1, 2, 3, 4])
        grouped(FIG / f"content{sfx}.png", t, ["Facts", "Reasoning", "Tools", "Persona\nrules", "Interrupts", "Hindi", "Hinglish"],
                content, names, 1, pct, "Correct answers by question type",
                "46 answer keys. Moshi knows facts; it fails reasoning, tools, personas and Hindi.", yticks=[0, .25, .5, .75, 1])
        grouped(FIG / f"ratings{sfx}.png", t, ["Naturalness", "Helpfulness"],
                [[np.mean(rat[n]["naturalness"]), np.mean(rat[n]["helpfulness"])] for n in names], names, 5,
                lambda v, _: f"{v:.0f}", "Blind ratings (1–5)", "21 shuffled, unlabelled clips, one rater.",
                yticks=[0, 1, 2, 3, 4, 5])
        a, b = ab["pipeline_stop"]["all"], ab["pipeline_duck_and_check"]["all"]
        grouped(FIG / f"backchannel_ab{sfx}.png", t, ["Keeps going\nthrough 'mm-hm'", "Stops when\ntold 'wait'"],
                [[a["keep_talking"]["recall"], a["yield"]["recall"]], [b["keep_talking"]["recall"], b["yield"]["recall"]]],
                ["v1: stop on any sound", "fix: duck, transcribe, decide"], 1, pct,
                "Pipeline backchannel fix: A/B", "16 interruption + backchannel clips, same machine, only the rule changed.",
                yticks=[0, .25, .5, .75, 1])
        latency(FIG / f"latency{sfx}.png", t, mac, gpu)
        caps = mx["capabilities"]
        cap_rows = [r for r in caps]
        heat(FIG / f"capabilities{sfx}.png", t, cap_rows, [c.replace("_", " ") for c in mx["capability_rules"]],
             [[caps[r][c] for c in mx["capability_rules"]] for r in cap_rows],
             "Capability scores (1–5)", "Measured, except the hybrid row (reasoned).")
        cols = list(caps) + ["Duplex + LLM\n(what-if)"]
        short = {"Pipeline + backchannel fix": "Pipeline\n+ fix", "Hybrid (reasoned)": "Hybrid\n(reasoned)", "Moshi (base)": "Moshi\n(base)"}
        vals = [[u["fits"][c] for c in caps] + [u["measured"]["whatif_fit"]] for u in mx["use_cases"]]
        best = [max(range(len(caps)), key=lambda i: (-1 if "reasoned" in list(caps)[i] else row[i])) for row in vals]
        heat(FIG / f"fit_heatmap{sfx}.png", t, [u["name"] for u in mx["use_cases"]], [short.get(c, c) for c in cols], vals,
             "Fit per use case (1–5)", "Weighted by each use case's needs. Outlined = best measured system.", best=best, dec=2)
        interruption_gif(FIG / f"interruption{sfx}.gif", t)
        print("figures done:", theme)


if __name__ == "__main__":
    main()
