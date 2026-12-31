"""The household step: an example of two cells that the solver computes, and why the step ends after three quarters of the way."""
from __future__ import annotations

from tools.readme_figures import svgkit as kit
from tools.readme_figures.germany import _house
from tools.readme_figures.svgkit import box, document, end, lock, loop, num, path, point, text

# Two invented cells in the same municipality and square. Published households of one to four persons, residents, and the full
# solution of cleancensus.ab90 with the rule of the release, which tests/test_readme_figures.py computes again.
CELLS = (("Cell A", 29, (0, 3, 4, 5), (2.0, 3.831, 3.169, 3.0)), ("Cell B", 30, (6, 6, 0, 0), (4.0, 5.169, .831, 2.0)))
STRENGTH = 0.75
SECONDS = 11.0


def _strip(values, x: float, y: float, size: float, color: str, name: str) -> tuple[str, str]:
    """A number that counts from the first to the last value; the last one stays without motion. Returns clip path and text."""
    line = size * 1.5
    rows = "".join(end(v, x, y - (len(values) - 1 - k) * line, size, color) for k, v in enumerate(values))
    return (f'<clipPath id="{name}"><rect x="{num(x - 120)}" y="{num(y - size)}" width="124" height="{num(size * 1.3)}"/></clipPath>',
            f'<g clip-path="url(#{name})"><g class="count">{rows}</g></g>')


def household_mix(width: int = kit.WIDE) -> tuple[str, dict]:
    """Every published number holds its estimate like a spring while the households of two cells adjust to the residents."""
    wide = width == kit.WIDE
    percent = lambda second: num(100 * second / SECONDS, 2) + "%"
    start, stop, leave = 1.6, 5.0, 10.0
    frames = 12
    move = "cubic-bezier(.4,.05,.3,1)"
    title = "How the household sizes give way"
    body = [text(title, 36, 55, 36 if wide else 34, kit.TEXT, 500),
            kit.lines(("Illustration  /  Two 100 m cells in the same municipality and 1 km square",) if wide else ("Illustration  /  Two 100 m cells in the same", "municipality and 1 km square"), 36, 98, 25, kit.MUTED)]
    defs = '<filter id="soft" x="-100%" y="-100%" width="300%" height="300%"><feGaussianBlur stdDeviation="7"/></filter>'
    css = loop("count", "0%," + percent(start) + "{transform:translateY(var(--up));animation-timing-function:steps(" + str(frames) + ",end)}" + percent(stop) + "," + percent(leave)
               + "{transform:none}" + percent(leave + .01) + ",100%{transform:translateY(var(--up))}", f"{num(SECONDS)}s linear")
    w = (width - 100) / 2 if wide else width - 72
    high = 452
    facts = []
    for c, (name, residents, published, full) in enumerate(CELLS):
        x0, y0 = (36 + c * (w + 28), 132) if wide else (36, 166 + c * (high + 24))
        final = [p + STRENGTH * (f - p) for p, f in zip(published, full)]
        need = [sum((k + 1) * v for k, v in enumerate(row)) for row in (published, final, full)]
        facts.append({"residents": residents, "published": list(published), "solution": list(full), "estimate": [round(v, 4) for v in final], "needed": [round(v, 2) for v in need],
                      "short": [round(max(0, v - residents), 2) for v in need]})
        body += [box(x0, y0, w, high, kit.PANEL, 18), text(name, x0 + 24, y0 + 46, 31, kit.TEXT, 500), lock(x0 + 190, y0 + 38, kit.GREEN), text(f"{residents} residents  /  {sum(published)} households", x0 + 212, y0 + 46, 24, kit.GREEN, 500)]
        axis, pitch = x0 + 118, 50.5
        for k, (p, v, f) in enumerate(zip(published, final, full)):
            y = y0 + 100 + k * 66
            peg, knob, way = (axis + pitch * q for q in (p, v, f))
            body.append(_house(x0 + 58, y + 2, kit.TEXT, k + 1, .92))
            body.append(f'<path stroke="{kit.LINE}" stroke-width="3" stroke-linecap="round" d="M{num(axis)} {y}h{num(7 * pitch)}"/>' + "".join(point(axis + pitch * q, y, 2.6, "#4a5a90") for q in range(8)))
            body.append(f'<circle cx="{num(way)}" cy="{y}" r="8" fill="none" stroke="{kit.RESTORED}" stroke-width="2" stroke-opacity=".55" stroke-dasharray="3 4"/>')
            length, side = abs(knob - peg), 1 if knob > peg else -1
            coils = max(3, round(length / 9))
            zig = f"M{num(peg)} {y}" + "".join(f"L{num(peg + side * length * (i + .5) / coils)} {y + (9 if i % 2 else -9)}" for i in range(coils)) + f"L{num(knob)} {y}"
            css += loop(f"s{c}{k}", f"0%,{percent(start)}{{transform:scaleX(.02);animation-timing-function:{move}}}{percent(stop)},{percent(leave)}{{transform:none}}{percent(leave + .5)},100%{{transform:scaleX(.02)}}",
                        f"{num(SECONDS)}s linear", f"transform-origin:{num(peg)}px 0;")
            css += loop(f"k{c}{k}", f"0%,{percent(start)}{{transform:translateX({num(peg - knob)}px);animation-timing-function:{move}}}{percent(stop)},{percent(leave)}{{transform:none}}{percent(leave + .5)},100%{{transform:translateX({num(peg - knob)}px)}}",
                        f"{num(SECONDS)}s linear")
            body.append(path(zig, kit.PUBLISHED, 2.6, f'class="s{c}{k}" vector-effect="non-scaling-stroke" stroke-opacity=".85"'))
            dash = "" if p else ' stroke-dasharray="5 4.4"'  # a dash in the table counts as 0
            body.append(f'<circle cx="{num(peg)}" cy="{y}" r="12" fill="{kit.PANEL}" stroke="{kit.PUBLISHED}" stroke-width="4"{dash}/>' + (point(peg, y, 3.4, kit.PUBLISHED) if p else ""))
            body.append(f'<g class="k{c}{k}"><circle cx="{num(knob)}" cy="{y}" r="15" fill="{kit.RESTORED}" fill-opacity=".45" filter="url(#soft)"/>{point(knob, y, 10.5, kit.RESTORED)}</g>')
            clip, number = _strip([f"{p + (v - p) * i / frames:.1f}" for i in range(frames + 1)], x0 + w - 24, y + 9, 27, kit.RESTORED, f"v{c}{k}")
            defs += clip
            body.append(f'<g style="--up:{num(frames * 27 * 1.5)}px">{number}</g>')
        line = y0 + 352
        body.append(path(f"M{num(x0 + 24)} {line}H{num(x0 + w - 24)}", kit.LINE, 2))
        for j, (words, first, last) in enumerate((("Residents needed", need[0], need[1]), ("Short by", max(0, need[0] - residents), max(0, need[1] - residents)))):
            y = line + 42 + j * 40
            body.append(text(words, x0 + 24, y, 25, kit.MUTED))
            values = [f"{first + (last - first) * i / frames:.1f}" for i in range(frames + 1)]
            clip, number = _strip(values, x0 + w - 24, y, 29, (kit.RESTORED if last else kit.GREEN) if j else kit.TEXT, f"n{c}{j}")
            defs += clip
            body.append(f'<g style="--up:{num(frames * 29 * 1.5)}px">{number}</g>')
    y = 132 + high + 24 if wide else 166 + 2 * (high + 24)
    tall = 146 if wide else 246
    body.append(box(0, y, width, tall, kit.PANEL, 0))
    # Legend and the way that the step goes.
    a, b = (36, 690) if wide else (36, 36)
    body += [f'<circle cx="{a + 12}" cy="{y + 42}" r="11" fill="{kit.PANEL}" stroke="{kit.PUBLISHED}" stroke-width="4"/>', text("Published number, a dash counts as 0", a + 36, y + 50, 25, kit.TEXT),
             point(a + 12, y + 98, 10.5, kit.RESTORED), text("Estimate", a + 36, y + 106, 25, kit.TEXT),
             f'<circle cx="{a + 192}" cy="{y + 98}" r="8" fill="none" stroke="{kit.RESTORED}" stroke-width="2" stroke-dasharray="3 4"/>', text("Full solution", a + 212, y + 106, 25, kit.TEXT)]
    top, run = (y + 88, 554) if wide else (y + 196, width - 72)
    css += loop("way", f"0%,{percent(start)}{{transform:scaleX(0);animation-timing-function:{move}}}{percent(stop)},{percent(leave)}{{transform:none}}{percent(leave + .5)},100%{{transform:scaleX(0)}}", f"{num(SECONDS)}s linear", f"transform-origin:{b}px 0;")
    body += [text("The step ends after three quarters of the way", b, top - 28, 26, kit.TEXT, 500), box(b, top, run, 14, kit.LINE, 7), box(b, top, run * STRENGTH, 14, kit.RESTORED, 7, 'class="way"'),
             "".join(path(f"M{num(b + run * q)} {top - 6}v26", kit.MUTED if q != STRENGTH else kit.TEXT, 3) for q in (.25, .5, .75))]
    description = (f"Two cells exchange household sizes. Cell A has {facts[0]['residents']} residents, but its published households need {facts[0]['needed'][0]:.0f}. Every published number holds its estimate near itself. "
                   f"The solver would lower the shortfall from {facts[0]['short'][0]:.0f} to {facts[0]['short'][2]:.1f}. The step goes three quarters of the way and leaves {facts[0]['short'][1]:.1f}. Residents and households per cell stay, and so does the number of households of each size.")
    return document(width, y + tall, title, description, css, body, defs), {"cells": facts, "strength": STRENGTH}


def strength(data: dict, width: int = kit.WIDE) -> tuple[str, dict]:
    """A line runs over the whole way and returns to the point where both curves are still good."""
    data = data["strength"]
    wide = width == kit.WIDE
    curve, limit = data["curve"], data["limit"]
    ways = [c[0] for c in curve]
    chosen = curve[ways.index(STRENGTH)]
    title = "Why three quarters of the way?"
    body = [text(title, 36, 55, 36 if wide else 34, kit.TEXT, 500),
            kit.lines((f"Germany without the Braunschweig region  /  {data['cells']:,} cells",) if wide else ("Germany without the Braunschweig region", f"{data['cells']:,} cells"), 36, 98, 25, kit.MUTED)]
    percent = lambda second: num(100 * second / SECONDS, 2) + "%"
    out, back, rest = 1.0, 6.2, 7.6  # seconds: the line starts, turns at the full way, arrives at the chosen point
    w, tall, css = (width - 100) / 2 if wide else width - 72, 398, ""
    plots = (("How well the sizes explain the mean age", "Share of the differences between cells, higher is better", 1, (.31, .34), kit.GREEN, curve[0][1], "Start"),
             ("Missing residents that are left", "Beyond the census noise, lower is better", 2, (0, 1), kit.RESTORED, limit, f"Limit {limit:.0%}"))
    for i, (head, note, column, (low, high), color, level, words) in enumerate(plots):
        x0, y0 = (36 + i * (w + 28), 132) if wide else (36, 166 + i * (tall + 24))
        body += [box(x0, y0, w, tall, kit.PANEL, 18), text(head, x0 + 24, y0 + 44, 27, kit.TEXT, 500), text(note, x0 + 24, y0 + 78, 22 if wide else 23, kit.MUTED)]
        left, right, top, floor = x0 + 84, x0 + w - 34, y0 + 118, y0 + tall - 72
        px = lambda q: left + (right - left) * q
        py = lambda v: floor - (floor - top) * (v - low) / (high - low)
        for v in ((.31, .32, .33, .34) if i == 0 else (0, .25, .5, .75, 1)):
            body.append(f'<path stroke="{kit.LINE}" stroke-width="1.5" d="M{num(left)} {num(py(v))}H{num(right)}"/>' + end(f"{v:.0%}", left - 12, py(v) + 8, 22, kit.MUTED, 400))
        for q, label in ((0, "0"), (.25, ""), (.5, "½"), (.75, "¾"), (1, "full")):
            if label:
                body.append(text(label, px(q), floor + 34, 24, kit.TEXT if q == STRENGTH else kit.MUTED, 500 if q == STRENGTH else 400, "middle"))
        # Where the step may end: above the start, or below the limit.
        points = [(px(c[0]), py(c[column])) for c in curve]
        good = [(x, y) for (x, y), c in zip(points, curve) if (c[column] >= level if i == 0 else c[column] <= level)]
        if i:  # exact crossing of the limit
            k = next(k for k, c in enumerate(curve) if c[column] <= level)
            (xa, ya), (xb, yb) = points[k - 1], points[k]
            good.insert(0, (xa + (xb - xa) * (py(level) - ya) / (yb - ya), py(level)))
        area = "M" + "L".join(f"{num(x)} {num(y)}" for x, y in good) + f"L{num(good[-1][0])} {num(py(level))}L{num(good[0][0])} {num(py(level))}z"
        body.append(f'<path d="{area}" fill="{color}" fill-opacity=".16"/>')
        body.append(f'<path stroke="{kit.TEXT}" stroke-width="2" stroke-dasharray="6 6" stroke-opacity=".6" d="M{num(left)} {num(py(level))}H{num(right)}"/>')
        body.append(text(words, px(.02) if i else px(.98), py(level) + (-12 if i else 28), 22, kit.TEXT, 400, "start" if i else "end"))
        body.append(path("M" + "L".join(f"{num(x)} {num(y)}" for x, y in points), color, 5))
        # The running point: along the curve to the full way and back.
        at = dict(zip(ways, points))
        x1, y1 = at[STRENGTH]
        shift = lambda q: f"translate({num(at[q][0] - x1)}px,{num(at[q][1] - y1)}px)"
        steps = f"0%,{percent(out)}{{transform:{shift(0)}}}" + "".join(f"{percent(out + (back - out - .5) * q)}{{transform:{shift(q)}}}" for q in ways[1:])
        steps += f"{percent(back)}{{transform:{shift(1)}}}" + "".join(f"{percent(back + (rest - back) * (1 - q) / (1 - STRENGTH))}{{transform:{shift(q)}}}" for q in (.9, .8)) + f"{percent(rest)},97%{{transform:none}}100%{{transform:{shift(0)}}}"
        css += loop(f"p{i}", steps, f"{num(SECONDS)}s linear")
        css += loop(f"v{i}", f"0%,{percent(out)}{{transform:translateX({num(px(0) - x1)}px)}}{percent(back - .5)},{percent(back)}{{transform:translateX({num(px(1) - x1)}px)}}{percent(rest)},97%{{transform:none}}100%{{transform:translateX({num(px(0) - x1)}px)}}",
                    f"{num(SECONDS)}s linear")
        body.append(f'<path class="v{i}" stroke="{kit.TEXT}" stroke-width="2.5" stroke-opacity=".75" d="M{num(x1)} {num(top - 6)}V{num(floor)}"/>')
        body.append(f'<g class="p{i}"><circle cx="{num(x1)}" cy="{num(y1)}" r="18" fill="{color}" fill-opacity=".35"/>{point(x1, y1, 10, "#fff")}</g>')
        shown = f"{chosen[column]:.1%}" if i == 0 else f"{chosen[column]:.0%}"
        tw = kit.text_width(shown, 34, 500)
        bx, by = (x1 - tw - 44, y1 + 26) if i == 0 else (x1 - tw / 2 - 14, y1 - 78)
        body.append(f'<g class="done">{box(bx, by, tw + 28, 48, kit.BACKGROUND, 10)}{text(shown, bx + 14, by + 36, 34, color, 500)}</g>')
    css += loop("done", f"0%,{percent(rest - .2)}{{opacity:0}}{percent(rest + .3)},96%{{opacity:1}}100%{{opacity:0}}", f"{num(SECONDS)}s linear")
    y = 132 + tall + 26 if wide else 166 + 2 * (tall + 24) + 4
    best = max(curve, key=lambda c: c[1])
    notes = ((f"Half the way: the sizes fit the ages best ({best[1]:.1%}).", kit.MUTED), (f"The full way: the fit falls back to {curve[-1][1]:.1%}, almost the start.", kit.MUTED))
    for k, (words, color) in enumerate(notes):
        body.append(text(words, 36 + (k * (w + 28) if wide else 0), y + 22 + (0 if wide else k * 38), 24, color))
    description = (f"Two curves over the share of the way that the household step goes. The household sizes explain {curve[0][1]:.1%} of the differences in the mean age at the start, {best[1]:.1%} at half the way, "
                   f"{chosen[1]:.1%} at three quarters and {curve[-1][1]:.1%} at the full way. Of the missing residents beyond the census noise, {chosen[2]:.0%} are left at three quarters. The limit is {limit:.0%}.")
    return document(width, y + (54 if wide else 92), title, description, css, body), {"chosen": STRENGTH, "cells": data["cells"], "limit": limit, "curve": curve}
