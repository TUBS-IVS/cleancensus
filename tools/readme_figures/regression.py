"""The two figures of the regression: how it estimates the numbers of one cell, and what it changes in Germany.

Their tables come from ``extract_regression.py``.
"""
from __future__ import annotations

import math

from tools.readme_figures import svgkit as kit

SLOW, QUICK = (4.6, 2.4, 1.5), 0.5  # seconds of the first turns, which can be followed in detail, and of the others
LEAD, REST = 1.6, 5.4  # seconds before the first and after the last turn
SPACE = 2.4  # gap between two groups of numbers, in numbers


def _polar(cx: float, cy: float, radius: float, degrees: float) -> tuple[float, float]:
    """Point on a circle; 0 degrees is on the right, angles run clockwise."""
    angle = math.radians(degrees)
    return cx + radius * math.cos(angle), cy + radius * math.sin(angle)


def _at(point: tuple[float, float]) -> str:
    return f"{kit.num(point[0])} {kit.num(point[1])}"


def arc_text(content: str, cx: float, cy: float, radius: float, degrees: float, size: float, fill: str) -> str:
    """Text along a circle, centered at an angle. In the lower half it runs the other way round, so that it stays readable."""
    glyphs, cmap, em = kit._face(400)
    below = math.sin(math.radians(degrees)) > 0.2
    turn = -1 if below else 1
    radius += size * 0.7 if below else 0
    at, out = -kit.text_width(content, size) / 2, []
    for char in content:
        wide = glyphs[cmap[ord(char)]].width * size / em
        if char != " ":
            angle = degrees + turn * math.degrees((at + wide / 2) / radius)
            out.append(f'<use href="#g400_{kit.num(size)}_{ord(char)}" transform="translate({_at(_polar(cx, cy, radius, angle))})'
                       f' rotate({kit.num(angle + 90 * turn)}) translate({kit.num(-wide / 2)})"/>')
        at += wide
    return f'<g fill="{fill}">{"".join(out)}</g>'


def turns(count: int) -> tuple[list[tuple[float, float]], float]:
    """First and last second of each turn, and the length of the loop."""
    out, now = [], LEAD
    for i in range(count):
        out.append((now, now + (SLOW[i] if i < len(SLOW) else QUICK)))
        now = out[-1][1]
    return out, round(now + REST, 1)


def regression(cell: dict, width: int = kit.WIDE) -> tuple[str, dict]:
    """All census numbers of one cell in a circle. For each target, light runs from the numbers that count to the center and
    from there to its row. At the end all of them shine at once, which is also the picture without motion."""
    wide = width == kit.WIDE
    targets, groups, deviations = cell["targets"], cell["groups"], cell["deviations"]
    spans, seconds = turns(len(targets))
    done, end_of_loop = spans[-1][1], seconds - 0.7
    height = 820 if wide else 1546
    cx, cy, base, core = (372, 442, 244, 110) if wide else (360, 440, 236, 108)
    left, top, step = (792, 134, 30.8) if wide else (52, 886, 29.4)
    exit_at, opening = (0, 32) if wide else (90, 32)
    pitch, angles, places = (360 - opening) / (len(deviations) + SPACE * (len(groups) - 1)), [], []
    now = exit_at + opening / 2 + pitch / 2
    for name, count in groups:
        angles += [now + i * pitch for i in range(count)]
        places.append((name, now + (count - 1) * pitch / 2))
        now += (count + SPACE) * pitch

    def percent(second: float) -> str:
        return kit.num(100 * second / seconds, 2) + "%"

    def lit(name: str, start: float, end: float, extra: str = "") -> str:
        """Visible between two moments."""
        return kit.loop(name, f"0%,{percent(start)}{{opacity:0}}{percent(start + 0.12)},{percent(end - 0.08)}{{opacity:1}}"
                              f"{percent(end + 0.04)},100%{{opacity:0}}", timing, extra)

    def rays(layers: dict[float, list[int]]) -> str:
        """Curved lines from the numbers to the center, one path per stroke width."""
        out = ""
        for stroke, numbers in layers.items():
            way = "".join(f"M{_at(_polar(cx, cy, base - 6, angles[i]))}Q{_at(_polar(cx, cy, core + 54, angles[i] + 2))}"
                          f" {_at(_polar(cx, cy, core - 4, angles[i] + 36))}" for i in numbers)
            if way:
                out += (f'<path stroke-width="{kit.num(stroke * 3.2)}" stroke-opacity=".17" d="{way}"/>'
                        f'<path class="w" stroke-width="{stroke}" stroke-opacity="{kit.num(min(1, 0.3 + stroke / 6), 2)}" d="{way}"/>')
        return out

    def center(big: str, small: str, color: str = kit.TEXT) -> str:
        return (kit.text(big, cx, cy + 14, 84, color, 500, "middle") + kit.text(small, cx, cy + 54, 26, kit.MUTED, anchor="middle"))

    timing = f"{kit.num(seconds)}s linear"
    css = ("@keyframes w{to{stroke-dashoffset:-44}}.w{stroke-dasharray:15 7;animation:w .8s linear infinite}"
           "@keyframes o{to{stroke-dashoffset:-60}}.o{stroke-dasharray:22 8;animation:o .6s linear infinite}")
    body = [f'<circle cx="{cx}" cy="{cy}" r="{base + 90}" fill="url(#glow)"/>']
    faint = "".join(f"M{_at(_polar(cx, cy, base - 6, a))}Q{_at(_polar(cx, cy, core + 54, a + 2))} {_at(_polar(cx, cy, core - 4, a + 36))}"
                    for a in angles)
    body.append(f'<path fill="none" stroke="{kit.VIOLET}" stroke-width="1.5" stroke-opacity=".14" d="{faint}"/>')

    # Rays: one bundle per target, and all of them together at the end.
    weight = [0.0] * len(angles)
    for t, target in enumerate(targets):
        strongest, layers = max(abs(c) for _, c in target["rays"]), {1.5: [], 2.6: [], 4.5: []}
        for i, c in target["rays"]:
            share = abs(c) / strongest
            weight[i] += share
            layers[4.5 if share > 0.5 else 2.6 if share > 0.2 else 1.5].append(i)
        css += lit(f"b{t}", *spans[t], "opacity:0;")
        body.append(f'<g class="b{t} motion" fill="none" stroke="url(#ray)" stroke-linecap="round">{rays(layers)}</g>')
    layers = {1.5: [], 2.6: [], 4.5: [], 6.5: []}
    for i, w in enumerate(weight):
        if w:
            layers[6.5 if w > 2.4 else 4.5 if w > 1 else 2.6 if w > 0.4 else 1.5].append(i)
    css += kit.loop("e", f"0%,{percent(done)}{{opacity:0}}{percent(done + 0.5)},{percent(end_of_loop)}{{opacity:1}}"
                         f"{percent(seconds - 0.1)},100%{{opacity:0}}", timing)
    body.append(f'<g class="e" fill="none" stroke="url(#ray)" stroke-linecap="round">{rays(layers)}</g>'
                f'<circle cx="{cx}" cy="{cy}" r="{core}" fill="{kit.PANEL}" stroke="{kit.VIOLET}" stroke-width="2.5"/>')

    # Numbers of the cell: how far each one lies above (outward) or below (inward) what the surroundings suggest.
    bars = dots = ""
    for angle, z in zip(angles, deviations):
        long, start = 58 * max(-1.0, min(1.0, z / 3.5)), _polar(cx, cy, base, angle)
        bars += f"M{_at(start)}L{_at(_polar(cx, cy, base + long, angle))}" if abs(long) > 2 else ""
        dots += f"M{_at(start)}h0"
    body.append(f'<g fill="none" stroke="{kit.PUBLISHED}" stroke-linecap="round"><path stroke-width="5.5" d="{bars}"/>'
                f'<path stroke-width="4" stroke-opacity=".55" d="{dots}"/></g>')
    body += [arc_text(name, cx, cy, base + 72, angle, kit.SMALL, kit.MUTED) for name, angle in places]

    # Rows: the blue dot is the published number, the violet one shows how far the estimate moves away from it.
    number_x, right = left + 196, width - (44 if wide else 52)
    middle, unit = (left + 292, 24.0) if wide else (left + 372, 36.0)
    rows = [top + t * step + 12 * ((t >= 9) + (t >= 14)) for t in range(len(targets))]
    body.append(f'<path stroke="{kit.LINE}" stroke-width="2" d="M{kit.num(middle)} {kit.num(rows[0] - 26)}V{kit.num(rows[-1] + 10)}"/>'
                + kit.text("published", number_x, top - 46, kit.SMALL, kit.PUBLISHED, anchor="end")
                + kit.text("estimate", right, top - 46, kit.SMALL, kit.VIOLET, anchor="end"))
    for t, (target, row, (start, end)) in enumerate(zip(targets, rows, spans)):
        value, line = f"{target['estimate']:.1f}", kit.num(row - 8)
        reach = unit * (target["estimate"] - target["published"])
        arrive = start + min(0.15, (end - start) / 4) + (0.4 * (end - start) if t < len(SLOW) else 0)
        fade = f"{percent(end_of_loop)}{{opacity:1;transform:none}}{percent(seconds - 0.1)},100%{{opacity:0;transform:none}}"
        css += (f"@keyframes r{t}{{0%,{percent(arrive)}{{opacity:0;transform:translateX({kit.num(-reach)}px)}}{percent(arrive + 0.35)},{fade}}}"
                f".r{t}{{animation:r{t} {kit.num(seconds)}s cubic-bezier(.3,1.6,.5,1) infinite both}}")
        css += kit.loop(f"n{t}", f"0%,{percent(arrive + 0.05)}{{opacity:0}}{percent(arrive + 0.35)},{percent(end_of_loop)}{{opacity:1}}"
                                 f"{percent(seconds - 0.1)},100%{{opacity:0}}", timing)
        body.append(kit.text(target["label"], left, row, kit.SMALL, kit.MUTED)
                    + kit.text(str(target["published"]), number_x, row, kit.SMALL, kit.PUBLISHED, anchor="end")
                    + f'<path class="n{t}" stroke="{kit.VIOLET}" stroke-width="5" stroke-opacity=".55" d="M{kit.num(middle)} {line}h{kit.num(reach)}"/>'
                    f'<circle cx="{kit.num(middle)}" cy="{line}" r="5.5" fill="{kit.PUBLISHED}"/>'
                    f'<circle class="r{t}" cx="{kit.num(middle + reach)}" cy="{line}" r="8.5" fill="{kit.VIOLET}"/>'
                    f'<g class="n{t}">{kit.text(value, right, row, kit.SMALL, kit.TEXT, 500, "end")}</g>')

        # The target in the center and the ray to its row.
        if wide:
            bend = cx + base + 66
            way = f"M{cx + core + 2} {cy}H{bend}C{bend + 70} {cy} {left - 92} {line} {left - 16} {line}"
        else:
            bend = cy + base + 62
            way = f"M{cx} {cy + core + 2}V{bend}C{cx} {bend + 46} 24 {bend + 10} 24 {bend + 76}V{kit.num(row - 20)}q0 12 14 12"
        shown = (kit.text(value, cx, cy + 32, 76, kit.TEXT, 500, "middle")
                 + kit.text(f"published {target['published']}", cx, cy + 70, kit.SMALL, kit.PUBLISHED, anchor="middle"))
        if t < len(SLOW):  # first the published number, then the estimate
            css += lit(f"p{t}", start - 1, arrive, "opacity:0;")
            css += kit.loop(f"q{t}", f"0%,{percent(arrive)}{{opacity:0}}{percent(arrive + 0.15)},100%{{opacity:1}}", timing)
            shown = (f'<g class="p{t}">{kit.text(str(target["published"]), cx, cy + 32, 76, kit.PUBLISHED, 500, "middle")}</g>'
                     f'<g class="q{t}">{shown}</g>')
        css += lit(f"c{t}", start, end, "opacity:0;")
        body.append(f'<g class="c{t} motion"><g fill="none" stroke-linecap="round"><path stroke="{kit.VIOLET}" stroke-width="12"'
                    f' stroke-opacity=".2" d="{way}"/><path class="o" stroke="#cfc8ff" stroke-width="3.5" d="{way}"/></g>'
                    + kit.text(target["label"], cx, cy - 44, 27, kit.TEXT, 500, "middle") + shown + "</g>")

    css += kit.loop("a", f"0%{{opacity:0}}{percent(0.3)},{percent(LEAD - 0.1)}{{opacity:1}}{percent(LEAD)},100%{{opacity:0}}", timing, "opacity:0;")
    body.append(f'<g class="a motion">{center(str(len(deviations)), "numbers", kit.PUBLISHED)}</g>'
                f'<g class="e">{center(str(len(targets)), "new estimates")}</g>'
                + kit.text(f"One cell with {cell['residents']} residents", 44, 66, 36, kit.TEXT, 500))
    defs = (f'<radialGradient id="glow"><stop offset="0" stop-color="{kit.VIOLET}" stop-opacity=".34"/>'
            f'<stop offset=".45" stop-color="{kit.VIOLET}" stop-opacity=".13"/><stop offset="1" stop-color="{kit.VIOLET}" stop-opacity="0"/>'
            f'</radialGradient><radialGradient id="ray" gradientUnits="userSpaceOnUse" cx="{cx}" cy="{cy}" r="{base}">'
            f'<stop offset=".45" stop-color="#e3deff"/><stop offset=".8" stop-color="{kit.VIOLET}"/>'
            f'<stop offset="1" stop-color="{kit.PUBLISHED}"/></radialGradient>')
    description = (f"Circle with the {len(deviations)} census numbers of a cell with {cell['residents']} residents, grouped by "
                   + ", ".join(name.lower() for name, _ in groups) + f". Lines run from them to the center and on to {len(targets)} "
                   "estimates. Published number and estimate: "
                   + "; ".join(f"{t['label'].lower()} {t['published']} and {t['estimate']:.1f}" for t in targets) + ".")
    return (kit.document(width, height, "Regression for one cell", description, css, body, defs),
            {"residents": cell["residents"], "numbers": len(deviations), "numbers_not_published": cell["not_published"],
             "estimates": {t["label"]: [t["published"], t["estimate"]] for t in targets}})


WAIT, WAVE, FLIGHT, LOOP = 3.0, 4.0, 1.2, 19.0  # seconds: first rest, wave from the edges to the center, one flight, loop
LEAVE = LOOP - WAVE - 1.4  # second at which the first light returns


def moves(result: dict) -> tuple[list[int], list[tuple[int, int, int, int]]]:
    """Lights that keep their class, per class, and all others with class and place in the stack, before and after.

    The lights that stay lie at the bottom. The others leave from the top of their stack and land on the new one in the order
    of their arrival: first the ones that are farthest from the center.
    """
    stay = [0] * result["classes"]
    for a, b, n in result["moves"]:
        stay[a] += n if a == b else 0
    left, flying = stay.copy(), []
    for a, b in sorted((a, b) for a, b, n in result["moves"] if a != b for _ in range(n)):
        flying.append([a, left[a], b, 0])
        left[a] += 1
    center, landed = (result["classes"] - 1) / 2, stay.copy()
    for light in sorted(flying, key=lambda one: (-abs(one[0] - center), -one[1])):
        light[3] = landed[light[2]]
        landed[light[2]] += 1
    return stay, [tuple(light) for light in flying]


def mean_age(result: dict, width: int = kit.WIDE) -> tuple[str, dict]:
    """Residents of Germany by the error of the mean age in their cell. The regression draws the lights to the center."""
    wide = width == kit.WIDE
    classes, reach = result["classes"], result["classes"] * result["class_years"] / 2
    height, across, base, crest = (830, 3, 696, 300) if wide else (1250, 2, 1118, 520)
    x0, step = (60, 29.0) if wide else (30, 16.5)
    pitch, half = step / across, classes * step / 2
    center = x0 + half
    stay, flying = moves(result)
    before, after = result["mean_error"]
    lights_before, lights_after = stay.copy(), stay.copy()
    for a, _, b, _ in flying:
        lights_before[a] += 1
        lights_after[b] += 1

    def spot(column: int, rank: int) -> tuple[float, float]:
        return x0 + column * step + (rank % across + 0.5) * pitch, base - (rank // across + 0.5) * pitch

    def arrival(x: float) -> float:
        """Seconds that the wave needs from the edge to a place."""
        return WAVE * (1 - abs(x - center) / half)

    def percent(second: float) -> str:
        return kit.num(100 * second / LOOP, 2) + "%"

    top = base - max(lights_after) / across * pitch
    body = [f'<ellipse class="g" cx="{kit.num(center)}" cy="{kit.num((top + base) / 2 + 30)}" rx="{kit.num(half * 0.72)}"'
            f' ry="{kit.num((base - top) * 0.86)}" fill="url(#glow)"/>',
            f'<circle class="q motion" cx="{kit.num(center)}" cy="{kit.num(top + 120)}" r="46" fill="none" stroke="#cfc8ff"'
            ' stroke-width="3" vector-effect="non-scaling-stroke"/>']
    # The wave, from the left and mirrored from the right.
    front = (f'<g class="h motion"><path fill="url(#front)" d="M{x0 - 110} {crest}h110V{base}h-110z"/>'
             f'<path fill="url(#line)" d="M{x0 - 2.5} {crest}h2.5V{base}h-2.5z"/></g>')
    body.append(f'{front}<g transform="matrix(-1 0 0 1 {kit.num(2 * center)} 0)">{front}</g>')

    # Lights: the ones that stay in one path per column, the others one by one.
    for column, count in enumerate(stay):
        if count:
            dots = "".join(f"M{_at(spot(column, rank))}h0" for rank in range(count))
            body.append(f'<path class="d v" style="animation-delay:{kit.num(arrival(spot(column, 0)[0]) + 0.3, 2)}s" d="{dots}"/>')
    for a, rank, b, landed in flying:
        (xa, ya), (xb, yb) = spot(a, rank), spot(b, landed)
        peak = min(ya, yb) - 46 - 0.25 * abs(xa - xb)
        body.append(f'<path class="d f" style="--a:translate({kit.num(xa - xb)}px,{kit.num(ya - yb)}px);'
                    f'--b:translate({kit.num((xa - xb) * 0.45)}px,{kit.num(peak - yb)}px);'
                    f'animation-delay:{kit.num(arrival(xa), 2)}s" d="M{_at((xb, yb))}h0"/>')

    # Outline of the first distribution, and the axis.
    edge = f"M{kit.num(x0)} {base}" + "".join(
        f"V{kit.num(base - math.ceil(count / across) * pitch - 3)}h{kit.num(step)}" for count in lights_before) + f"V{base}"
    body.append(f'<path class="o" fill="none" stroke="{kit.PINK}" stroke-width="2.5" stroke-linejoin="round" d="{edge}"/>'
                f'<path fill="none" stroke="{kit.LINE}" stroke-width="2" d="M{x0 - 10} {base + 8}H{kit.num(center + half + 10)}'
                + "".join(f"M{kit.num(center + years / reach * half)} {base + 8}v12" for years in (-10, -5, 0, 5, 10)) + '"/>')
    for years, words in ((-5, "5 years"), (0, "exact"), (5, "5 years")):
        body.append(kit.text(words, center + years / reach * half, base + 48, kit.SMALL, kit.TEXT if not years else kit.MUTED, anchor="middle"))
    body.append(kit.text("10+ years too young", x0 - 10, base + 92, kit.SMALL, kit.MUTED)
                + kit.text("10+ years too old", center + half + 10, base + 92, kit.SMALL, kit.MUTED, anchor="end"))

    # Mean error: the second number counts down from the first one while the wave runs.
    frames = 20
    shown = [f"{before + (after - before) * k / frames:.2f}" for k in range(frames + 1)]
    size, line = (58, 80) if wide else (54, 76)
    y, left, right = (232, 60, 900) if wide else (232, 36, 386)

    def block(x: float, color: str, number: str, value: str, label: str) -> str:
        unit = x + 26 + kit.text_width(value, size, 500) + 18
        return (f'<rect x="{x}" y="{y - size + 6}" width="8" height="{size + 38}" rx="4" fill="{color}"/>{number}'
                + kit.text("years", unit, y, 30, kit.TEXT) + kit.text(label, x + 26, y + 40, 26, kit.MUTED))

    strip = "".join(kit.text(value, right + 26, y - (frames - k) * line, size, kit.TEXT, 500) for k, value in enumerate(shown))
    body.append(block(left, kit.PINK, kit.text(shown[0], left + 26, y, size, kit.TEXT, 500), shown[0], "without regression")
                + '<g class="k">' + block(right, kit.VIOLET, f'<g clip-path="url(#count)"><g class="c">{strip}</g></g>', shown[-1],
                                          "with regression") + "</g>")
    body.append(kit.text("Error of the mean age", 44 if wide else 36, 70, 38, kit.TEXT, 500)
                + f'<circle cx="{56 if wide else 48}" cy="{107}" r="{kit.num(pitch * 0.42)}" fill="{kit.MUTED}"/>'
                + kit.text(f"{result['residents_per_light']:,} residents", 74 if wide else 66, 116, 26, kit.MUTED))

    dot = kit.num(pitch * 0.84)
    away = f"transform:var(--a);stroke:{kit.PINK};stroke-width:{dot}"
    home = f"transform:none;stroke:{kit.VIOLET};stroke-width:{dot}"
    timing = f"{kit.num(LOOP)}s linear"
    done = WAIT + WAVE + FLIGHT
    css = f".d{{fill:none;stroke:{kit.VIOLET};stroke-width:{dot};stroke-linecap:round}}"
    css += kit.loop("f", f"0%{{{away};opacity:1}}{percent(WAIT)}{{{away};animation-timing-function:cubic-bezier(.3,.1,.5,1)}}"
                         f"{percent(WAIT + FLIGHT / 2)}{{transform:var(--b);stroke:#fff;stroke-width:{kit.num(pitch * 1.25)};"
                         "animation-timing-function:cubic-bezier(.5,0,.8,.6)}"
                         f"{percent(WAIT + FLIGHT)}{{{home}}}{percent(LEAVE)}{{{home};opacity:1}}{percent(LEAVE + 0.5)}{{{home};opacity:0}}"
                         f"{percent(LEAVE + 0.51)}{{{away};opacity:0}}{percent(LEAVE + 1)},100%{{{away};opacity:1}}", timing)
    css += kit.loop("v", f"0%,{percent(WAIT)}{{stroke:{kit.PINK}}}{percent(WAIT + 0.5)},{percent(LEAVE)}{{stroke:{kit.VIOLET}}}"
                         f"{percent(LEAVE + 1)},100%{{stroke:{kit.PINK}}}", timing)
    css += kit.loop("h", f"0%,{percent(WAIT)}{{transform:none;opacity:0}}{percent(WAIT + 0.2)},{percent(WAIT + WAVE - 0.4)}{{opacity:1}}"
                         f"{percent(WAIT + WAVE)},100%{{transform:translateX({kit.num(half)}px);opacity:0}}", timing, "opacity:0;")
    css += kit.loop("o", f"0%,{percent(WAIT)}{{opacity:0}}{percent(WAIT + 1)},{percent(LEAVE + 1)}{{opacity:1}}"
                         f"{percent(LEAVE + 2)},100%{{opacity:0}}", timing)
    css += kit.loop("k", f"0%,{percent(WAIT)}{{opacity:0}}{percent(WAIT + 0.6)},{percent(LEAVE + 1)}{{opacity:1}}"
                         f"{percent(LEAVE + 2)},100%{{opacity:0}}", timing)
    css += kit.loop("c", f"0%,{percent(WAIT + FLIGHT)}{{transform:translateY({frames * line}px);animation-timing-function:steps({frames},end)}}"
                         f"{percent(done)},100%{{transform:none}}", timing)
    css += kit.loop("g", f"0%,{percent(WAIT)}{{opacity:.25}}{percent(done - 0.6)}{{opacity:.6}}{percent(done)}{{opacity:1}}"
                         f"{percent(done + 1.5)},{percent(LEAVE)}{{opacity:.75}}{percent(LEAVE + 2)},100%{{opacity:.25}}", timing, "opacity:.75;")
    css += kit.loop("q", f"0%,{percent(done - 0.7)}{{transform:scale(.2);opacity:0}}{percent(done - 0.6)}{{opacity:.9}}"
                         f"{percent(done + 0.9)},100%{{transform:scale({13 if wide else 8});opacity:0}}", timing,
                    f"opacity:0;transform-origin:{kit.num(center)}px {kit.num(top + 120)}px;")
    defs = (f'<radialGradient id="glow"><stop offset="0" stop-color="{kit.VIOLET}" stop-opacity=".5"/>'
            f'<stop offset="1" stop-color="{kit.VIOLET}" stop-opacity="0"/></radialGradient>'
            '<radialGradient id="front" cx="1" cy="1" r="1"><stop offset="0" stop-color="#fff" stop-opacity=".24"/>'
            '<stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient><linearGradient id="line" x2="0" y2="1">'
            '<stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".85"/></linearGradient>'
            f'<clipPath id="count"><rect x="{right + 20}" y="{y - size + 4}" width="180" height="{size + 6}"/></clipPath>')
    count = sum(stay) + len(flying)
    description = (f"Distribution of the residents of Germany by the error of the calculated mean age of their cell, drawn as {count} "
                   f"lights for {result['residents_per_light']:,} residents each. With the regression, the lights move from both sides "
                   f"toward the exact value, and the mean error decreases from {before:.2f} to {after:.2f} years.")
    return (kit.document(width, height, "Error of the mean age", description, css, body, defs),
            {"lights": count, **{key: result[key] for key in ("cells", "residents", "residents_per_light", "residents_closer",
                                                              "districts", "districts_improved")},
             "mean_error_without": before, "mean_error_with": after})
