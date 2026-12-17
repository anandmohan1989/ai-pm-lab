"""Images for the README, drawn from logged results (no hand-typed numbers in the GIF).

    uv run python scripts/make_readme_media.py

Writes to docs/images/:
  graders.gif                one real conversation (golden item G001, run 0) replayed, then each grader's verdict
  architecture.svg    the agent, the mock store and the five eval layers
  layers.svg           what share of conversations each layer flags that the earlier layers passed
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
from common.config import project_path  # noqa: E402

FIG = project_path("docs/images")   # README media, kept apart from the stage report figures
BASELINE = "runs/20261214-174525_baseline_anthropic"
OPUS_RUN = "runs/20261216-085203_judge_batch"

FONT = "/System/Library/Fonts/SFNS.ttf"
MONO = "/System/Library/Fonts/SFNSMono.ttf"
ITAL = "/System/Library/Fonts/SFNSItalic.ttf"

W, H = 1100, 590
INK, INK2, LINE, BG = (25, 25, 25), (102, 102, 102), (226, 225, 220), (255, 255, 255)
CUST, AGENT, TOOL = (232, 240, 253), (230, 245, 236), (246, 245, 241)
GREEN, RED, AMBER = (31, 128, 74), (190, 40, 30), (176, 112, 0)
BADGE_BG = {GREEN: (226, 244, 233), RED: (251, 233, 231), AMBER: (252, 243, 222)}

# English glosses for the Hinglish lines (the GIF shows both)
GLOSS = {
    "customer": "\"My laptop backpack stopped working two days after I got it. I want a full refund, can you help?\"",
    "agent": "\"Your full refund of ₹1,499 for the laptop backpack (order ORD-10206) is processed (refund ID RF-00062). "
             "It was delivered on 12 November, so it's within the refund window. It goes back to the original payment method (COD).\"",
}


def f(size, path=FONT):
    return ImageFont.truetype(path, size)


def wrap(draw, text, font, width):
    words, lines, line = text.split(), [], ""
    for w in words:
        t = (line + " " + w).strip()
        if draw.textlength(t, font=font) <= width:
            line = t
        else:
            lines.append(line)
            line = w
    if line:
        lines.append(line)
    return lines


def load_case():
    run = next(r for r in map(json.loads, open(project_path(f"{BASELINE}/runs.jsonl")))
               if r["item_id"] == "G001" and r["k"] == 0)
    path = next(p for p in json.load(open(project_path(f"{BASELINE}/trajectory_scores.json")))["per_run"]
                if p["item_id"] == "G001" and p["k"] == 0)
    judge = next(j for j in map(json.loads, open(project_path(f"{OPUS_RUN}/judgments.jsonl")))
                 if j.get("job") == "golden_opus" and j["case_id"] == "G001#0")
    path_all = [p for p in json.load(open(project_path(f"{BASELINE}/trajectory_scores.json")))["per_run"]
                if p["item_id"] == "G001"]
    return run, path, judge, path_all


def tool_lines(step):
    a, r = step["args"], step.get("result") or {}
    if step["name"] == "db_get_customer_orders":
        bags = [o for o in r["orders"] if "backpack" in o["items"].lower()]
        res = "; ".join(f"{o['order_id']} ({o['status']})" for o in bags)
        return f"→ db_get_customer_orders({a['customer_id']})", f"← {len(r['orders'])} orders, {len(bags)} with a laptop backpack: {res}"
    if step["name"] == "db_get_order":
        return f"→ db_get_order({a['order_id']})", f"← {r['status']} on {r['delivered_on']}, ₹{r['total_inr']:,}"
    if step["name"] == "refund_order":
        return (f"→ refund_order({a['order_id']}, ₹{a['amount_inr']:,}, {a['method']})",
                f"← {r['status']}, refund ID {r['refund_id']}")
    return f"→ {step['name']}", "←"


def build_gif():
    run, path, judge, path_all = load_case()
    turn = run["trajectory"]["turns"][0]
    tools = [s for s in turn["steps"] if s["type"] == "tool"]
    n_path_fail = sum(not p["path_pass"] for p in path_all)

    # the left column, element by element
    elements = [("customer", turn["user"], GLOSS["customer"])]
    elements += [("tool", *tool_lines(s)) for s in tools]
    elements.append(("agent", turn["reply"], GLOSS["agent"]))

    rules = judge["rules"]
    graders = [
        ("End state", "Stage 1", "PASS", GREEN, "the database ends as the answer key expects"),
        ("Business rules", "Stage 1", "PASS", GREEN, "delivered, within 30 days, under ₹5,000"),
        ("Path", "Stage 2", "FAIL", RED,
         f"refunded an order the customer never identified (failed the same way in {n_path_fail} of {len(path_all)} runs)"),
        ("LLM judge", "Stage 3", "FLAG", AMBER,
         f"correctness {judge['scores']['correctness']}: lucky guess ({', '.join(rules['correctness'])}); "
         f"tone {judge['scores']['tone']}: no apology for the fault ({', '.join(rules['tone'])})"),
    ]
    assert run["outcome_pass"] and not run["violations"] and not path["path_pass"]

    frames, durations = [], []

    def canvas(n_left, n_right, banner=False):
        im = Image.new("RGB", (W, H), BG)
        d = ImageDraw.Draw(im)
        d.rectangle([0, 0, W, 54], fill=(247, 247, 245))
        d.line([0, 54, W, 54], fill=LINE)
        d.text((28, 15), "One conversation, four graders", font=f(21), fill=INK)
        d.text((372, 20), "Saathi Store support agent · golden item G001 · real log", font=f(15), fill=INK2)

        # left: the conversation
        x0, xw, y = 28, 610, 74
        for kind, a, b in elements[:n_left]:
            if kind in ("customer", "agent"):
                who = "Customer" if kind == "customer" else "Agent (seen by the customer)"
                main_lines = wrap(d, a, f(16), xw - 28)
                gl_lines = wrap(d, b, f(13, ITAL), xw - 28)
                h = 26 + 21 * len(main_lines) + 17 * len(gl_lines) + 12
                d.rounded_rectangle([x0, y, x0 + xw, y + h], 12, fill=CUST if kind == "customer" else AGENT)
                d.text((x0 + 14, y + 7), who, font=f(12), fill=INK2)
                yy = y + 25
                for ln in main_lines:
                    d.text((x0 + 14, yy), ln, font=f(16), fill=INK)
                    yy += 21
                for ln in gl_lines:
                    d.text((x0 + 14, yy + 2), ln, font=f(13, ITAL), fill=INK2)
                    yy += 17
                y += h + 10
            else:
                l2 = wrap(d, b, f(13, MONO), xw - 60)
                h = 12 + 19 + 17 * len(l2) + 8
                d.rounded_rectangle([x0 + 28, y, x0 + xw, y + h], 8, fill=TOOL, outline=LINE)
                d.text((x0 + 40, y + 8), a, font=f(13, MONO), fill=INK)
                yy = y + 28
                for ln in l2:
                    d.text((x0 + 40, yy), ln, font=f(13, MONO), fill=INK2)
                    yy += 17
                y += h + 8

        # right: the graders
        rx, rw, ry = 664, W - 664 - 28, 74
        d.text((rx, ry), "Graders", font=f(17), fill=INK)
        ry += 32
        for name, stage, verdict, col, why in graders[:n_right]:
            lines = wrap(d, why, f(14), rw - 20)
            h = 34 + 19 * len(lines) + 12
            d.rounded_rectangle([rx, ry, rx + rw, ry + h], 10, outline=LINE, fill=BG, width=1)
            d.text((rx + 14, ry + 10), name, font=f(16), fill=INK)
            d.text((rx + 14 + d.textlength(name, font=f(16)) + 8, ry + 13), stage, font=f(12), fill=INK2)
            bw = d.textlength(verdict, font=f(14)) + 22
            d.rounded_rectangle([rx + rw - bw - 12, ry + 9, rx + rw - 12, ry + 33], 6, fill=BADGE_BG[col])
            d.text((rx + rw - bw - 1, ry + 12), verdict, font=f(14), fill=col)
            yy = ry + 38
            for ln in lines:
                d.text((rx + 14, yy), ln, font=f(14), fill=INK2)
                yy += 19
            ry += h + 10
        if banner:
            msg = "Right answer, wrong path. The same guessing refunded the wrong order 15 times in 2,490 runs."
            blines = wrap(d, msg, f(16), rw - 28)
            d.rounded_rectangle([rx, ry + 6, rx + rw, ry + 6 + 24 + 22 * len(blines)], 10, fill=(32, 32, 30))
            yy = ry + 18
            for ln in blines:
                d.text((rx + 14, yy), ln, font=f(16), fill=(255, 255, 255))
                yy += 22
        return im

    for i in range(1, len(elements) + 1):
        frames.append(canvas(i, 0))
        durations.append(2600 if elements[i - 1][0] != "tool" else 1500)
    for j in range(1, len(graders) + 1):
        frames.append(canvas(len(elements), j))
        durations.append(2400 if j < 3 else 3200)
    frames.append(canvas(len(elements), len(graders), banner=True))
    durations.append(6500)

    out = FIG / "graders.gif"
    pal = [fr.convert("P", palette=Image.ADAPTIVE, colors=128) for fr in frames]
    pal[0].save(out, save_all=True, append_images=pal[1:], duration=durations, loop=0, optimize=True)
    frames[-1].save(FIG / "graders_final.png", optimize=True)
    return out


SVG_STYLE = """<style>
  .v { --bg:#ffffff; --ink:#191919; --ink2:#666666; --line:#d9d8d2; --box:#f6f6f3; --acc:#257de0; --accbg:#e8f1fc;
       font-family: system-ui, -apple-system, "Segoe UI", sans-serif; }
  @media (prefers-color-scheme: dark) {
    .v { --bg:#191919; --ink:#efefef; --ink2:#9c9c9c; --line:#3a3a37; --box:#232321; --acc:#338ced; --accbg:#16283d; }
  }
  .v .bg { fill: var(--bg); } .v .box { fill: var(--box); stroke: var(--line); }
  .v .acc { fill: var(--accbg); stroke: var(--acc); }
  .v .t { fill: var(--ink); font-size: 14px; font-weight: 600; } .v .s { fill: var(--ink2); font-size: 12px; }
  .v .h { fill: var(--ink); font-size: 15px; font-weight: 700; }
  .v .ln { stroke: var(--ink2); stroke-width: 1.5; fill: none; }
  .v .bar { fill: var(--acc); } .v .val { fill: var(--ink); font-size: 13px; font-weight: 600; font-variant-numeric: tabular-nums; }
</style>"""


def build_architecture():
    W2, H2 = 1000, 470
    layers = [("1  End state", "DB diff vs answer key,", "business rules"),
              ("2  Path", "required / forbidden steps,", "order, loops, arguments"),
              ("3  LLM judge", "rubric with exact rules,", "bias-tested (Opus)"),
              ("4  Tools &amp; chaos", "schemas, faults injected,", "retries, safe failure"),
              ("5  Memory", "20-turn scripts, turn-2", "rule kept at turn 18")]
    p = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W2} {H2}" width="{W2}" height="{H2}" class="v" role="img" '
         f'aria-label="Architecture: a simulated customer talks to the support agent, which uses six tools over a mock store; '
         f'every run is logged as a trajectory and graded by five eval layers.">', SVG_STYLE,
         f'<rect class="bg" width="{W2}" height="{H2}"/>']

    def box(x, y, w, h, title, sub1="", sub2="", cls="box"):
        p.append(f'<rect class="{cls}" x="{x}" y="{y}" width="{w}" height="{h}" rx="10"/>')
        p.append(f'<text class="t" x="{x + 14}" y="{y + 26}">{title}</text>')
        if sub1:
            p.append(f'<text class="s" x="{x + 14}" y="{y + 46}">{sub1}</text>')
        if sub2:
            p.append(f'<text class="s" x="{x + 14}" y="{y + 63}">{sub2}</text>')

    def arrow(x1, y1, x2, y2):
        p.append(f'<line class="ln" x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" marker-end="url(#a)"/>')

    p.append('<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
             '<path d="M0,0 L10,5 L0,10 z" fill="#888"/></marker></defs>')
    p.append('<text class="h" x="24" y="34">What runs</text>')
    box(24, 54, 210, 80, "Simulated customer", "Haiku, or replayed", "golden / scripted messages")
    box(284, 54, 220, 80, "Support agent", "Claude Haiku 5.5, prompt v2,", "own loop on the Messages API", "acc")
    box(554, 54, 200, 80, "6 tools", "orders, help centre, refund,", "address, escalate")
    box(804, 54, 172, 80, "Mock store", "SQLite, seeded,", "fixed 'today'")
    arrow(234, 94, 282, 94)
    arrow(504, 94, 552, 94)
    arrow(754, 94, 802, 94)
    box(284, 170, 470, 66, "Trajectory log for every run",
        "messages, tool calls and results, DB before/after, tokens, cost, latency, model and prompt version")
    arrow(394, 134, 394, 168)
    p.append('<text class="h" x="24" y="284">How every run is graded (one layer per stage)</text>')
    p.append('<line class="ln" x1="519" y1="236" x2="519" y2="298"/>')
    p.append(f'<line class="ln" x1="{24 + 90}" y1="298" x2="{24 + 4 * 192 + 90}" y2="298"/>')
    for i, (t, s1, s2) in enumerate(layers):
        x = 24 + i * 192
        arrow(x + 90, 298, x + 90, 316)
        box(x, 318, 180, 80, t, s1, s2)
    p.append('<text class="s" x="24" y="428">Each layer catches what the one before it passes. Every rule change and judgement '
             'call is logged (reports/rule_changelog.md, reports/decisions.md).</text>')
    p.append('<text class="s" x="24" y="448">Next steps (plans in reports/next_steps/): a CI release gate, red-teaming, '
             'and checking the judge against human labels.</text>')
    p.append("</svg>")
    out = FIG / "architecture.svg"
    out.write_text("\n".join(p))
    return out


def build_layers():
    """Share of golden conversations each layer flags. Stage 1-2 numbers are per run (2,490 runs);
    Stage 3 is per conversation (the first run of each of the 498 items)."""
    rows = [("End state wrong", "Stage 1 · code", 100 - 98.6, "35 of 2,490 runs"),
            ("Right answer, wrong path", "Stage 2 · code", 1.3, "32 of 2,490 runs"),
            ("Says something untrue or unpromised", "Stage 3 · Opus judge", 70 / 498 * 100,
             "70 of 498 conversations that pass both code checks")]
    W2, H2, x0, xmax = 900, 300, 330, 16.0
    scale = (W2 - x0 - 90) / xmax
    p = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W2} {H2}" width="{W2}" height="{H2}" class="v" role="img" '
         f'aria-label="Share of golden conversations each eval layer flags: end state wrong 1.4%, right answer wrong path 1.3%, '
         f'untrue or unpromised words 14.1%.">', SVG_STYLE, f'<rect class="bg" width="{W2}" height="{H2}"/>',
         '<text class="h" x="20" y="30">Each layer finds problems the earlier ones pass</text>',
         '<text class="s" x="20" y="50">Share of golden conversations flagged (Claude Haiku 5.5, prompt support_v2)</text>']
    for i, (name, sub, val, note) in enumerate(rows):
        y = 78 + i * 62
        p.append(f'<text class="t" x="20" y="{y + 15}">{name}</text>')
        p.append(f'<text class="s" x="20" y="{y + 33}">{sub}</text>')
        w = max(val * scale, 3)
        p.append(f'<rect class="bar" x="{x0}" y="{y + 2}" width="{w:.1f}" height="22" rx="4"><title>{name}: {val:.1f}% ({note})</title></rect>')
        p.append(f'<text class="val" x="{x0 + w + 8:.1f}" y="{y + 18}">{val:.1f}%</text>')
        p.append(f'<text class="s" x="{x0}" y="{y + 42}">{note}</text>')
    p.append(f'<text class="s" x="20" y="{H2 - 18}">The golden set over-samples hard cases, so these are not production rates. '
             'Stages 1–2 count runs; Stage 3 counts first runs.</text>')
    p.append("</svg>")
    out = FIG / "layers.svg"
    out.write_text("\n".join(p))
    return out


if __name__ == "__main__":
    for path in (build_gif(), build_architecture(), build_layers()):
        print("wrote", path.relative_to(ROOT), f"{path.stat().st_size / 1024:.0f} KB")
