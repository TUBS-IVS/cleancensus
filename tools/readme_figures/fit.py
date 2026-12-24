"""The two figures of the fit: all squares of a region before and after it, and its single steps for one small square."""
from __future__ import annotations

import math

import numpy as np

from cleancensus.harmonization import BLEND_STD, rake_to_margins
from tools.readme_figures import svgkit as kit

Square = tuple[int, int, float, float]  # number of the square and sum of its cells, published and harmonized


def diagonal(squares: list[Square], width: int = kit.WIDE) -> tuple[str, dict]:
    """One point per square kilometer: its number against the sum of its cells. The fit moves the points onto the diagonal.

    Both axes grow with the square root, so that small squares stay visible; the diagonal remains the line of equal numbers.
    """
    wide = width == kit.WIDE
    side, most = 572, 262
    left, top = (648, 72) if wide else (104, 188)
    right, bottom = left + side, top + side
    seconds, wait, sweep = 17, 2.4, 4.4  # one turn, start of the sweep, time it needs from the left to the right
    leave = 70  # percentage of the turn at which a point returns

    def across(value):
        return left + side * math.sqrt(value / most)

    def up(value):
        return bottom - side * math.sqrt(value / most)

    def dot(x, y):
        return f"M{kit.num(x)} {kit.num(y)}h0"

    body = [f'<path fill="{kit.PUBLISHED}" fill-opacity=".05" d="M{left} {bottom}L{right} {top}V{bottom}z"/>']
    for tick in (0, 10, 25, 50, 100, 150, 200, 250):
        x, y = kit.num(across(tick)), kit.num(up(tick))
        body.append(f'<path stroke="{kit.LINE}" d="M{x} {top}V{bottom}M{left} {y}H{right}"/>'
                    + kit.text(str(tick), across(tick), bottom + 34, kit.SMALL, kit.MUTED, anchor="middle")
                    + kit.text(str(tick), left - 14, up(tick) + 8, kit.SMALL, kit.MUTED, anchor="end"))
    body.append(f'<path stroke="{kit.MUTED}" stroke-width="2" d="M{left} {bottom}L{right} {top}"/>')
    before = [(across(square), up(cells)) for square, cells, _, _ in squares]
    body.append(f'<path class="d" stroke="{kit.PUBLISHED}" stroke-opacity=".34" d="{"".join(dot(x, y) for x, y in before)}"/>')
    for (x0, y0), (_, _, square, cells) in zip(before, squares):
        x, y = across(square), up(cells)
        body.append(f'<path class="d j" style="--f:translate({kit.num(x0 - x)}px,{kit.num(y0 - y)}px);'
                    f'animation-delay:{kit.num((x - left) / side * sweep, 2)}s" d="{dot(x, y)}"/>')
    body.append(f'<g class="s motion"><path fill="url(#light)" d="M{left - 60} {top}h60v{side}h-60z"/>'
                f'<path stroke="#fff" stroke-width="2.5" stroke-opacity=".8" d="M{left} {top}v{side}"/></g>')
    body.append(kit.text("Sum of the 100 m cells", left if wide else 32, top - 28, 25, kit.MUTED)
                + kit.text("Number of the square kilometer", (left + right) / 2, bottom + 74, 25, kit.MUTED, anchor="middle"))

    x, y = (52, 152) if wide else (32, 62)
    title = ("Dwellings with", "120 to 129 m²") if wide else ("Dwellings with 120 to 129 m²",)
    body.append(kit.lines(title, x, y, 44 if wide else 40, kit.TEXT, 500, spacing=1.2)
                + kit.text("One point per square kilometer", x, y + (104 if wide else 42), 26, kit.MUTED))
    count, same = len(squares), sum(s[0] == s[1] for s in squares)
    met = sum(abs(s[2] - s[3]) < 0.0015 for s in squares)

    def agreement(number, kind, color, y):
        who = f"All {count:,} squares" if number == count else f"{number:,} of {count:,} squares"
        return (f'<rect x="{x}" y="{y}" width="8" height="76" rx="4" fill="{color}"/>'
                + kit.text(who, x + 26, y + 33, 40, kit.TEXT, 500)
                + kit.text(f"equal the sum of their {kind} cells", x + 26, y + 70, 26, kit.MUTED))

    upper, lower = (360, 476) if wide else (bottom + 126, bottom + 230)
    body.append(agreement(same, "published", kit.PUBLISHED, upper))
    body.append(f'<g class="k">{agreement(met, "harmonized", kit.RESTORED, lower)}</g>')

    start, land, last = (100 * second / seconds for second in (wait, wait + 0.9, wait + sweep))
    away, home = f"transform:var(--f);stroke:{kit.PUBLISHED}", f"transform:none;stroke:{kit.RESTORED}"
    css = (".d{fill:none;stroke-width:8;stroke-linecap:round}"
           f"@keyframes j{{0%{{{away}}}{kit.num(start)}%{{{away};animation-timing-function:cubic-bezier(.3,1.7,.5,1)}}"
           f"{kit.num(land)}%,{leave}%{{{home};opacity:1}}{leave + 2.5}%{{{home};opacity:0}}{leave + 2.6}%{{{away};opacity:0}}"
           f"{leave + 5}%,100%{{{away};opacity:1}}}}.j{{stroke:{kit.RESTORED};animation:j {seconds}s linear infinite both}}")
    css += kit.loop("s", f"0%,{kit.num(start)}%{{transform:none;opacity:0}}{kit.num(start + 1)}%,{kit.num(last - 1)}%{{opacity:1}}"
                         f"{kit.num(last)}%,100%{{transform:translateX({side}px);opacity:0}}", f"{seconds}s linear", "opacity:0;")
    css += kit.loop("k", f"0%,{kit.num(start)}%{{opacity:.14}}{kit.num(last)}%,{leave}%{{opacity:1}}97%,100%{{opacity:.14}}",
                    f"{seconds}s linear")
    defs = ('<linearGradient id="light"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset="1" stop-color="#fff"'
            ' stop-opacity=".16"/></linearGradient>')
    description = (f"Scatter plot of the dwellings with 120 to 129 m² in {count:,} squares of 1 km around Braunschweig: number of "
                   f"the square against the sum of its 100 m cells. {same} squares equal the sum of their published cells. After "
                   f"the harmonization, {met:,} squares equal the sum of their cells.")
    return (kit.document(width, bottom + (96 if wide else 342), "Squares and the sums of their cells", description, css, body, defs),
            {"squares": count, "equal_published": same, "equal_harmonized": met,
             "squares_whose_cells_show_none": sum(s[1] == 0 for s in squares),
             "dwellings_published_squares": sum(s[0] for s in squares), "dwellings_published_cells": sum(s[1] for s in squares)})


def steps(example: dict, rounds: int = 2) -> list[np.ndarray]:
    """The table after each step: published numbers, blend with the pattern of the square, some rounds of scaling the columns
    and then the rows, and the final table, for which the scaling is repeated until all sums agree."""
    rows, columns = np.array(example["totals_adjusted"]), np.array(example["square_harmonized"])
    cells = np.array(example["cells_published"])
    weight = BLEND_STD.weights(rows, len(columns))[:, None]
    blend = weight * cells + (1 - weight) * np.outer(rows, columns / columns.sum())
    out = [cells, blend * (rows / blend.sum(axis=1))[:, None]]
    for _ in range(rounds):
        out.append(out[-1] * columns / out[-1].sum(axis=0))
        out.append(out[-1] * (rows / out[-1].sum(axis=1))[:, None])
    out.append(out[-1].copy())
    rake_to_margins(out[-1], rows, columns)
    return out


CAPTIONS = ("Published numbers", "Blended with the pattern of the square", "Columns scaled to the square", "Rows scaled to the cells",
            "Columns scaled again", "Rows scaled again", "Repeated until all sums agree")
STARTS = (0, 3, 5.8, 7.8, 9.8, 11.8, 13.8)  # second at which each step begins
TURN = 22  # seconds


def _show(states: list[str]) -> str:
    """Keyframes for one declaration per step. The last one rests until the loop returns to the first one."""
    def percent(second):
        return kit.num(100 * second / TURN, 2) + "%"

    out = f"0%{{{states[0]}}}"
    for start, old, new in zip(STARTS[1:], states, states[1:]):
        if old != new:
            out += f"{percent(start)}{{{old}}}{percent(start + 0.5)}{{{new}}}"
    return out + f"{percent(TURN - 1)}{{{states[-1]}}}100%{{{states[0]}}}"


def _lit(spans: list[tuple[float, float]]) -> str:
    """Keyframes of something that is only visible during the given spans (first and last second)."""
    frames = [frame for start, end in spans for frame in ((start - 0.1, 0), (start + 0.1, 1), (end - 0.1, 1), (end + 0.1, 0))]
    inside = "".join(f"{kit.num(100 * second / TURN, 2)}%{{opacity:{value}}}" for second, value in frames if 0 < second < TURN)
    return f"0%{{opacity:{int(spans[0][0] <= 0)}}}{inside}100%{{opacity:{int(spans[-1][1] >= TURN)}}}"


def ipf(example: dict, width: int = kit.WIDE) -> tuple[str, dict]:
    """Iterative proportional fitting of a small table: columns and rows are scaled in turn until all sums agree."""
    wide = width == kit.WIDE
    tables = steps(example)
    targets = np.r_[example["totals_adjusted"], example["square_harmonized"]]
    sums = [np.r_[t.sum(axis=1), t.sum(axis=0)] for t in tables]
    largest = [float(np.abs(s - targets).max()) for s in sums]
    timing, every = f"{TURN}s ease-in-out", range(len(tables))
    tile, high, gap = (168, 90, 12) if wide else (138, 98, 10)
    x0, y0 = (132, 160) if wide else (98, 186)
    row_x, tube = (x0 + 3 * (tile + gap) + 20, 180) if wide else (x0 + 3 * (tile + gap) + 12, 142)
    below = y0 + 3 * (high + gap)
    css, body, layers = "", [], [[] for _ in tables]  # one layer of numbers per step

    # Cells of the table. Their light follows the square root of the number.
    most = max(float(t.max()) for t in tables)
    for c, words in enumerate(("only seniors", "some seniors", "no seniors")):
        body.append(kit.text(words, x0 + c * (tile + gap) + tile / 2, y0 - 20, 25 if wide else 23, kit.MUTED, anchor="middle"))
    for r in range(3):
        y = y0 + r * (high + gap)
        body.append(kit.text(f"Cell {r + 1}", x0 - 20, y + high / 2 + 9, 25 if wide else 23, kit.MUTED, anchor="end"))
        for c in range(3):
            x, states = x0 + c * (tile + gap), []
            for i, table in enumerate(tables):
                value, color, light = float(table[r, c]), kit.PANEL, 1.0
                if value:
                    color, light = kit.RESTORED if i else kit.PUBLISHED, 0.55 + 0.45 * math.sqrt(value / most)
                    layers[i].append(kit.text(f"{value:.{1 if i else 0}f}", x + tile / 2, y + high / 2 + 12, 34, kit.BACKGROUND, 500,
                                              "middle"))
                states.append(f"fill:{color};fill-opacity:{kit.num(light, 2)}")
            css += kit.loop(f"t{r}{c}", _show(states), timing, states[-1] + ";")
            body.append(f'<rect class="t{r}{c}" x="{x}" y="{y}" width="{tile}" height="{high}" rx="14"/>')

    # Sums of the rows and columns: a tube whose mark in the middle is the number to be met.
    value_y, target_y, tube_y = (39, 39, 57) if wide else (31, 61, 75)
    places = [(row_x, y0 + r * (high + gap), tube) for r in range(3)] + [(x0 + c * (tile + gap), below, tile) for c in range(3)]
    for k, ((x, y, long), target) in enumerate(zip(places, targets)):
        bar, check = [], []
        for i in every:
            shown = f"{sums[i][k]:.1f}"
            met = shown == f"{target:.1f}"
            bar.append(f"transform:scaleX({kit.num(min(sums[i][k] / target / 2, 1), 3)});fill:{kit.GREEN if met else kit.PINK}")
            check.append(f"opacity:{int(met)}")
            layers[i].append(kit.text(shown, x, y + value_y, 30, kit.TEXT, 500))
        css += (kit.loop(f"b{k}", _show(bar), timing, f"transform-origin:{kit.num(x)}px 0;{bar[-1]};")
                + kit.loop(f"v{k}", _show(check), timing, check[-1] + ";"))
        body.append(f'<rect x="{x}" y="{y + tube_y}" width="{long}" height="14" rx="7" fill="{kit.PANEL}"/>'
                    f'<rect class="b{k}" x="{x}" y="{y + tube_y}" width="{long}" height="14" rx="7"/>'
                    f'<g fill="none" stroke-linecap="round" stroke-linejoin="round"><path stroke="{kit.TEXT}" stroke-width="3"'
                    f' d="M{x + long // 2} {y + tube_y - 5}v24"/><path class="v{k}" stroke="{kit.GREEN}" stroke-width="4"'
                    f' d="M{x + (143 if wide else 66)} {y + value_y - 9}l7 8l13 -16"/></g>'
                    + kit.text(f"of {target:.1f}", x + (64 if wide else 0), y + target_y, 25, kit.MUTED))

    # Light around the columns and the rows while they are scaled, in quick turns during the last step.
    turns = [(STARTS[-1] + 0.3 * n, STARTS[-1] + 0.3 * (n + 1)) for n in range(6)]
    for name, first, boxes in (
            ("c", 2, [(x0 + c * (tile + gap) - 5, y0 - 8, tile + 10, below + tube_y + 34 - y0) for c in range(3)]),
            ("r", 3, [(x0 - 8, y0 + r * (high + gap) - 5, row_x + tube + 20 - x0, high + 10) for r in range(3)])):
        spans = [(STARTS[i], STARTS[i] + 1.3) for i in (first, first + 2)] + turns[first - 2::2]
        css += kit.loop(name, _lit(spans), f"{TURN}s linear", "opacity:0;")
        body.append(f'<g class="{name} motion" fill="#fff" fill-opacity=".07" stroke="#fff" stroke-width="2.5" stroke-opacity=".75">'
                    + "".join(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="18"/>' for x, y, w, h in boxes) + "</g>")

    # The largest gap after every step.
    px, pitch, thick, tall = (938, 43, 31, 326) if wide else (24, 101, 66, 210)
    base = below + tube_y + 14 + (0 if wide else 372)
    body.append(kit.text("Largest gap after each step", px, y0 - 20 if wide else base - tall - 62, 25, kit.MUTED))
    for i, value in enumerate(largest):
        x, rise = px + i * pitch, max(value / largest[0] * tall, 4)
        states = [f"opacity:{1 if i <= k else 0.12}" for k in every]
        css += kit.loop(f"g{i}", _show(states), timing) if i else ""
        body.append(f'<g class="g{i}"><rect x="{x}" y="{kit.num(base - rise)}" width="{thick}" height="{kit.num(rise)}"'
                    f' rx="{kit.num(min(5, rise / 2))}" fill="{kit.PINK if value >= 0.05 else kit.GREEN}"/>'
                    + kit.text(f"{value:.1f}", x + thick / 2, base - rise - 12, kit.SMALL, kit.TEXT, 500, "middle") + "</g>")

    # The numbers of a step appear as soon as those of the step before are gone.
    edge = 44 if wide else 24
    for i, (content, words) in enumerate(zip(layers, CAPTIONS, strict=True)):
        final = i == every[-1]
        content.append(kit.text(words, edge, 68 if wide else 62, 38 if wide else 36, kit.TEXT, 500))
        spans = [(STARTS[i] + 0.35, TURN - 0.9 if final else STARTS[i + 1] + 0.1)]
        if not i:  # already there when the loop begins
            spans = [(-1, STARTS[1] + 0.1), (TURN - 0.5, TURN + 1)]
        css += kit.loop(f"f{i}", _lit(spans), f"{TURN}s linear", "" if final else "opacity:0;")
        body.append(f'<g class="f{i}{"" if final else " motion"}">{"".join(content)}</g>')
    place = (width - edge, 68, kit.SMALL, kit.MUTED, 400, "end") if wide else (edge, 102, kit.SMALL, kit.MUTED)
    body.append(kit.text("Households of three cells in one square kilometer", *place))
    description = ("Table with three cells and three types of households. The published numbers miss the sums by up to "
                   f"{largest[0]:.1f} households. After the blend and each scaling of the columns or rows, the largest gap is "
                   f"{', '.join(f'{v:.1f}' for v in largest[1:])}.")
    return (kit.document(width, base + 44, "Iterative proportional fitting", description, css, body),
            {"largest_gap_after_each_step": [round(v, 2) for v in largest], "result": np.round(tables[-1], 1).tolist()})
