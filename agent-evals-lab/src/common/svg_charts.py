"""Small, dependency-free SVG charts for the reports (they render on GitHub, in markdown and in the dashboard).

Colours come from the dataviz skill's reference palette: categorical slots in fixed order, with a light and a
dark step for each, picked by the viewer's colour scheme. Slots 1-3 are validated as a set in both modes.
Every marker has a native hover tooltip (<title>), so the exact numbers are one hover away.
"""

from html import escape

SERIES = [("#257de0", "#338ced"), ("#f47230", "#e76624"), ("#00b894", "#00a888")]  # blue, orange, aqua
STYLE = """
<style>
  .viz { --surface:#ffffff; --ink:#191919; --ink2:#666666; --grid:#e7e7e7; --axis:#c2c2c2; %(light)s
         font-family: system-ui, -apple-system, "Segoe UI", sans-serif; }
  @media (prefers-color-scheme: dark) {
    .viz { --surface:#191919; --ink:#efefef; --ink2:#9c9c9c; --grid:#303030; --axis:#474747; %(dark)s }
  }
  .viz text { fill: var(--ink2); font-size: 12px; }
  .viz .title { fill: var(--ink); font-size: 13px; font-weight: 600; }
  .viz .value { fill: var(--ink); font-size: 12px; font-variant-numeric: tabular-nums; }
  .viz .tick { font-variant-numeric: tabular-nums; }
  .viz .hit { fill: transparent; }
</style>"""


def _f(x: float) -> str:
    return f"{x:.1f}"


def line_panels(panels: list[dict], series: list[str], x_points: list[tuple[str, float]],
                extra_point: str | None = None, width: int = 760, height: int = 330,
                desc: str = "", x_label: str = "share of store calls that fail",
                band_note: str = "Shaded band: 95% range for the true rate") -> str:
    """Side-by-side panels sharing one x axis; each panel has its OWN y scale (never two scales on one plot).

    panels: [{"title": str, "y_max": float, "y_ticks": [float], "fmt": callable,
              "data": {series_name: {x_label: (value, low, high, tooltip)}}}]
    x_points: [(label, position)] on a numeric scale, joined by lines.
    extra_point: a label shown after a gap and not joined by the line (e.g. "full outage").
    """
    light = " ".join(f"--s{i}:{c[0]};" for i, c in enumerate(SERIES))
    dark = " ".join(f"--s{i}:{c[1]};" for i, c in enumerate(SERIES))
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" class="viz" viewBox="0 0 {width} {height}" '
           f'width="{width}" height="{height}" role="img" aria-label="{escape(desc)}">',
           STYLE % {"light": light, "dark": dark},
           f'<rect width="{width}" height="{height}" fill="var(--surface)"/>']
    # legend: one row, top left (identity never by colour alone: names sit beside the swatches)
    lx = 16
    for i, name in enumerate(series):
        out.append(f'<rect x="{lx}" y="14" width="12" height="12" rx="3" fill="var(--s{i})"/>')
        out.append(f'<text x="{lx + 18}" y="24" class="value">{escape(name)}</text>')
        lx += 30 + 8 * len(name)
    out.append(f'<text x="{lx + 8}" y="24">{escape(band_note)}</text>')

    gap, top, bottom, left_pad = 36, 64, 44, 44
    pw = (width - 16 - gap * (len(panels) - 1) - 16) / len(panels)
    x_max = max(p for _, p in x_points)
    for k, panel in enumerate(panels):
        x0 = 16 + k * (pw + gap) + left_pad
        x1 = 16 + k * (pw + gap) + pw - 8
        line_end = x1 - (86 if extra_point else 0)
        y0, y1 = height - bottom, top

        def X(p):
            return x0 + (line_end - x0) * p / x_max

        def Y(v):
            return y0 - (y0 - y1) * v / panel["y_max"]

        out.append(f'<text x="{x0 - left_pad + 4}" y="{top - 16}" class="title">{escape(panel["title"])}</text>')
        for t in panel["y_ticks"]:
            out.append(f'<line x1="{_f(x0)}" x2="{_f(x1)}" y1="{_f(Y(t))}" y2="{_f(Y(t))}" '
                       f'stroke="{"var(--axis)" if t == 0 else "var(--grid)"}" stroke-width="1"/>')
            out.append(f'<text x="{_f(x0 - 8)}" y="{_f(Y(t) + 4)}" text-anchor="end" class="tick">'
                       f'{panel["fmt"](t)}</text>')
        last = -1e9
        for label, p in x_points:   # skip a tick label that would collide with the previous one (dots still show)
            if X(p) - last < 22:
                continue
            last = X(p)
            out.append(f'<text x="{_f(X(p))}" y="{y0 + 18}" text-anchor="middle" class="tick">{escape(label)}</text>')
        if extra_point:
            out.append(f'<text x="{_f(x1 - 26)}" y="{y0 + 18}" text-anchor="middle">{escape(extra_point)}</text>')
        out.append(f'<text x="{_f((x0 + line_end) / 2)}" y="{y0 + 36}" text-anchor="middle">'
                   f'{escape(x_label)}</text>')

        for i, name in enumerate(series):
            d = panel["data"].get(name, {})
            pts = [(X(p), d[lab]) for lab, p in x_points if lab in d]
            if len(pts) > 1:  # uncertainty band, then the line
                band = [f"{_f(x)},{_f(Y(v[2]))}" for x, v in pts] + [f"{_f(x)},{_f(Y(v[1]))}" for x, v in reversed(pts)]
                out.append(f'<polygon points="{" ".join(band)}" fill="var(--s{i})" fill-opacity="0.13"/>')
                out.append(f'<polyline points="{" ".join(f"{_f(x)},{_f(Y(v[0]))}" for x, v in pts)}" fill="none" '
                           f'stroke="var(--s{i})" stroke-width="2" stroke-linejoin="round"/>')
            if extra_point and extra_point in d:
                v = d[extra_point]
                xo = x1 - 26 + (i - (len(series) - 1) / 2) * 12
                out.append(f'<line x1="{_f(xo)}" x2="{_f(xo)}" y1="{_f(Y(v[1]))}" y2="{_f(Y(v[2]))}" '
                           f'stroke="var(--s{i})" stroke-width="2" stroke-opacity="0.45" stroke-linecap="round"/>')
                pts.append((xo, v))
            for x, v in pts:  # markers with a surface ring, and a bigger invisible hit target for the tooltip
                out.append(f'<g><title>{escape(v[3])}</title>'
                           f'<circle cx="{_f(x)}" cy="{_f(Y(v[0]))}" r="12" class="hit"/>'
                           f'<circle cx="{_f(x)}" cy="{_f(Y(v[0]))}" r="4.5" fill="var(--s{i})" '
                           f'stroke="var(--surface)" stroke-width="2"/></g>')
    out.append("</svg>")
    return "\n".join(out)


def dot_panels(panels: list[dict], rows: list[str], width: int = 980, row_h: int = 40, desc: str = "") -> str:
    """Small multiples for comparing a few groups: one row per group, one panel per metric, each panel with its
    OWN x scale (never two scales on one plot). A dot is the measured value, a whisker its 95% range.

    panels: [{"title": str, "x_max": float, "x_ticks": [float], "fmt": callable,
              "data": {row: (value, low|None, high|None, label, tooltip)},
              "alt": {row: (value, tooltip)}}]   # optional hollow ring joined to the dot (e.g. "no caching")
    Rows are coloured in the fixed series order and also named on the left, so colour is never the only cue.
    """
    light = " ".join(f"--s{i}:{c[0]};" for i, c in enumerate(SERIES))
    dark = " ".join(f"--s{i}:{c[1]};" for i, c in enumerate(SERIES))
    top, bottom, name_w, gap = 62, 40, 120, 30
    height = top + row_h * len(rows) + bottom
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" class="viz" viewBox="0 0 {width} {height}" '
           f'width="{width}" height="{height}" role="img" aria-label="{escape(desc)}">',
           STYLE % {"light": light, "dark": dark},
           f'<rect width="{width}" height="{height}" fill="var(--surface)"/>',
           '<text x="16" y="22">Dot: measured value. Whisker: 95% range for the true rate. '
           'Hover a dot for the counts.</text>']
    for i, name in enumerate(rows):
        y = top + row_h * i + row_h / 2
        out.append(f'<rect x="16" y="{_f(y - 6)}" width="12" height="12" rx="3" fill="var(--s{i})"/>')
        out.append(f'<text x="34" y="{_f(y + 4)}" class="value">{escape(name)}</text>')
    pw = (width - 16 - name_w - gap * (len(panels) - 1) - 16) / len(panels)
    y0, y1 = top, top + row_h * len(rows)
    for k, p in enumerate(panels):
        x0 = 16 + name_w + k * (pw + gap)
        x1 = x0 + pw - 44            # room on the right for the value label

        def X(v):
            return x0 + (x1 - x0) * v / p["x_max"]

        out.append(f'<text x="{_f(x0)}" y="{top - 14}" class="title">{escape(p["title"])}</text>')
        for t in p["x_ticks"]:
            out.append(f'<line x1="{_f(X(t))}" x2="{_f(X(t))}" y1="{y0}" y2="{y1}" '
                       f'stroke="{"var(--axis)" if t == 0 else "var(--grid)"}" stroke-width="1"/>')
            out.append(f'<text x="{_f(X(t))}" y="{y1 + 16}" text-anchor="middle" class="tick">{p["fmt"](t)}</text>')
        if p.get("note"):
            out.append(f'<text x="{_f(x0)}" y="{y1 + 32}">{escape(p["note"])}</text>')
        for i, name in enumerate(rows):
            if name not in p["data"]:
                continue
            v, lo, hi, label, tip = p["data"][name]
            y = top + row_h * i + row_h / 2
            if lo is not None:
                out.append(f'<line x1="{_f(X(lo))}" x2="{_f(X(hi))}" y1="{_f(y)}" y2="{_f(y)}" stroke="var(--s{i})" '
                           f'stroke-width="2" stroke-opacity="0.45" stroke-linecap="round"/>')
            right = X(hi if hi is not None else v)
            alt = p.get("alt", {}).get(name)
            if alt:
                out.append(f'<line x1="{_f(X(v))}" x2="{_f(X(alt[0]))}" y1="{_f(y)}" y2="{_f(y)}" '
                           f'stroke="var(--s{i})" stroke-width="2" stroke-opacity="0.45"/>')
                out.append(f'<g><title>{escape(alt[1])}</title><circle cx="{_f(X(alt[0]))}" cy="{_f(y)}" r="12" '
                           f'class="hit"/><circle cx="{_f(X(alt[0]))}" cy="{_f(y)}" r="4.5" fill="var(--surface)" '
                           f'stroke="var(--s{i})" stroke-width="2"/></g>')
                right = max(right, X(alt[0]))
            out.append(f'<g><title>{escape(tip)}</title><circle cx="{_f(X(v))}" cy="{_f(y)}" r="12" class="hit"/>'
                       f'<circle cx="{_f(X(v))}" cy="{_f(y)}" r="5" fill="var(--s{i})" stroke="var(--surface)" '
                       f'stroke-width="2"/></g>')
            out.append(f'<text x="{_f(right + 8)}" y="{_f(y + 4)}" class="value">{escape(label)}</text>')
    out.append("</svg>")
    return "\n".join(out)
